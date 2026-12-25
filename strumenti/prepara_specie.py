"""Le specie d'acqua: elenco, mesi di osservazione e quante ne risultano in ogni quadrato di 500 metri della laguna.

Che cosa conta come specie d'acqua:
- gli uccelli delle famiglie che Wetlands International considera acquatiche nel censimento mondiale;
- pesci, invertebrati, alghe, piante sommerse e microrganismi che il registro WoRMS indica come marini o salmastri.
Le piante delle rive e gli animali di terra restano fuori.

Solo osservazioni con licenza CC0 o CC BY, cosi' tutto il materiale resta riutilizzabile. Le posizioni esatte non si
pubblicano mai: nel sito arrivano soltanto elenchi e conteggi.
"""

import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box

from prepara_temperatura import confini

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
LAVORO = QUI / "_lavoro"
MEMORIA = LAVORO / "nomi.json"
REGISTRO = LAVORO / "worms.json"
CELLA = 500
# Protocollo del censimento mondiale degli uccelli acquatici (IWC), Wetlands International.
FAMIGLIE_ACQUATICHE = set(
    """Gaviidae Podicipedidae Pelecanidae Phalacrocoracidae Anhingidae Ardeidae Scopidae Ciconiidae Balaenicipitidae
    Threskiornithidae Phoenicopteridae Anhimidae Anatidae Gruidae Aramidae Rallidae Heliornithidae Eurypygidae Jacanidae
    Rostratulidae Dromadidae Haematopodidae Ibidorhynchidae Recurvirostridae Burhinidae Glareolidae Charadriidae
    Scolopacidae Pedionomidae Thinocoridae Laridae Sternidae Rynchopidae""".split()
)
PIANTE_SOMMERSE = {"Posidoniaceae", "Cymodoceaceae", "Zosteraceae", "Ruppiaceae"}
# Nomi che GBIF stessa segnala come ambigui e che qui non hanno senso: una medusa dell'oceano Indiano.
DUBBIE = {"Olindias malayensis"}


def chiedi(indirizzo):
    richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "static-map-builder/1.0"})
    risposta = urllib.request.urlopen(richiesta, timeout=25).read()
    return json.loads(risposta) if risposta else None


def gruppo(riga):
    """Il gruppo di una specie d'acqua, oppure niente se e' di terra o se in acqua ci sta solo con le radici."""
    if riga["class"] == "Aves":
        return "Uccelli acquatici" if riga.family in FAMIGLIE_ACQUATICHE else None
    if riga.kingdom == "Plantae":
        if riga.family in PIANTE_SOMMERSE:
            return "Piante sommerse"
        return "Alghe" if riga.phylum in ("Chlorophyta", "Rhodophyta") else None
    if riga.kingdom == "Animalia":
        if riga["class"] in ("Mammalia", "Squamata", "Reptilia", "Amphibia", "Insecta"):
            return None
        gruppi = {
            "Chordata": "Pesci",
            "Mollusca": "Molluschi",
            "Arthropoda": "Crostacei",
            "Cnidaria": "Meduse e spugne",
            "Porifera": "Meduse e spugne",
        }
        return gruppi.get(riga.phylum, "Altri invertebrati")
    return "Alghe" if riga.phylum == "Ochrophyta" else "Microrganismi"


def ambienti(nomi):
    """Per ogni nome, il numero nel registro WoRMS se la specie e' marina o salmastra."""
    noti = json.loads(REGISTRO.read_text(encoding="utf-8")) if REGISTRO.exists() else {}
    mancano = [n for n in nomi if n not in noti]

    def cerca(blocco):
        voci = [("scientificnames[]", n) for n in blocco] + [("like", "false"), ("marine_only", "false")]
        indirizzo = "https://www.marinespecies.org/rest/AphiaRecordsByMatchNames?" + urllib.parse.urlencode(
            voci
        )
        return dict(zip(blocco, chiedi(indirizzo) or [[]] * len(blocco)))

    with ThreadPoolExecutor(4) as insieme:
        for trovati in insieme.map(cerca, [mancano[i : i + 25] for i in range(0, len(mancano), 25)]):
            for nome, schede in trovati.items():
                scheda = next(
                    (s for s in schede if s.get("status") == "accepted"), schede[0] if schede else {}
                )
                acqua = scheda.get("isMarine") or scheda.get("isBrackish")
                noti[nome] = (scheda.get("valid_AphiaID") or scheda.get("AphiaID")) if acqua else None
    REGISTRO.write_text(json.dumps(noti, ensure_ascii=False), encoding="utf-8")
    return noti


def nomi_italiani(specie):
    """Dove GBIF ha nomi dialettali, stranieri o con errori vale nomi_italiani.csv; un nome vuoto lascia quello latino."""
    noti = json.loads(MEMORIA.read_text(encoding="utf-8")) if MEMORIA.exists() else {}
    corretti = dict(pd.read_csv(QUI / "nomi_italiani.csv", keep_default_na=False).itertuples(index=False))

    def cerca(chiave):
        if str(int(chiave)) in noti:
            return noti[str(int(chiave))]
        try:
            voci = chiedi(f"https://api.gbif.org/v1/species/{int(chiave)}/vernacularNames?limit=200")[
                "results"
            ]
        except OSError:
            return ""
        voci = [v["vernacularName"] for v in voci if v.get("language") == "ita"]
        if not voci:
            return ""
        scelto = min(set(voci), key=lambda v: (-voci.count(v), len(v), v)).strip()
        return scelto[:1].upper() + scelto[1:].lower().replace("d'italia", "d'Italia")

    with ThreadPoolExecutor(12) as insieme:
        trovati = list(insieme.map(cerca, specie.chiave))
    memoria = {str(int(k)): v for k, v in zip(specie.chiave, trovati) if v}
    MEMORIA.write_text(json.dumps(memoria, ensure_ascii=False), encoding="utf-8")
    return [corretti.get(latino, nome) for latino, nome in zip(specie.species, trovati)]


def salva_fonti(osservazioni):
    def fonte(chiave):
        try:
            r = chiedi(f"https://api.gbif.org/v1/dataset/{chiave}")
        except OSError:
            return "", f"https://www.gbif.org/dataset/{chiave}", ""
        doi = f"https://doi.org/{r['doi']}" if r.get("doi") else f"https://www.gbif.org/dataset/{chiave}"
        return r.get("title", ""), doi, r.get("citation", {}).get("text", "")

    def licenze(valori):
        return " e ".join(sorted({"CC0" if "zero" in v else "CC BY 4.0" for v in valori}))

    raccolte = osservazioni.groupby("datasetKey").agg(
        osservazioni=("key", "size"), licenza=("license", licenze)
    )
    raccolte = raccolte.reset_index().sort_values("osservazioni", ascending=False)
    with ThreadPoolExecutor(12) as insieme:
        raccolte[["raccolta", "collegamento", "citazione"]] = list(insieme.map(fonte, raccolte.datasetKey))
    colonne = ["raccolta", "osservazioni", "licenza", "collegamento", "citazione"]
    raccolte[colonne].to_csv(DATI / "fonti_specie.csv", index=False, encoding="utf-8")
    print("raccolte citate", len(raccolte), "| senza titolo", int((raccolte.raccolta == "").sum()))


def salva_specie(osservazioni, registro):
    specie = osservazioni.groupby("species").agg(
        chiave=("speciesKey", "first"),
        gruppo=("gruppo", "first"),
        n=("key", "size"),
        ultimo=("year", "max"),
        iucn=("iucnRedListCategory", "first"),
    )
    specie = specie.reset_index()
    specie["nome"] = nomi_italiani(specie)
    specie = specie.sort_values(["n", "species"], ascending=[False, True])
    conto = osservazioni.dropna(subset="month").groupby(["species", "month"]).size()
    crediti = DATI / "foto" / "crediti.json"
    foto = json.loads(crediti.read_text(encoding="utf-8")) if crediti.exists() else {}
    elenco = []
    for r in specie.itertuples():
        mesi = [int(conto.get((r.species, m), 0)) for m in range(1, 13)]
        elenco.append(
            {
                "nome": r.nome,
                "latino": r.species,
                "gruppo": r.gruppo,
                "n": int(r.n),
                "ultimo": int(r.ultimo) if r.ultimo == r.ultimo else None,
                "iucn": r.iucn if isinstance(r.iucn, str) and r.iucn != "NE" else "",
                "gbif": int(r.chiave),
                "worms": registro.get(r.species),
                "mesi": mesi if any(mesi) else None,
                "foto": foto.get(r.species),
            }
        )
    testo = json.dumps(elenco, ensure_ascii=False, separators=(",", ":"))
    (DATI / "specie.json").write_text(testo, encoding="utf-8")
    colonne = {"nome": "nome_italiano", "latino": "nome_scientifico", "gruppo": "gruppo", "n": "osservazioni"}
    colonne |= {
        "ultimo": "ultimo_anno",
        "iucn": "lista_rossa_iucn",
        "gbif": "chiave_gbif",
        "worms": "aphia_id",
    }
    tabella = pd.DataFrame(elenco)[list(colonne)].rename(columns=colonne)
    tabella = tabella.astype({"ultimo_anno": "Int64", "aphia_id": "Int64"})
    tabella.to_csv(DATI / "specie.csv", index=False, encoding="utf-8")
    print("specie", len(elenco), "| con nome italiano", sum(bool(s["nome"]) for s in elenco), end=" | ")
    print("con foto", sum(bool(s["foto"]) for s in elenco), "|", specie.gruppo.value_counts().to_dict())


def salva_celle(osservazioni):
    """Tutti i quadrati che toccano la laguna o le saline, anche quelli senza osservazioni, ritagliati sull'acqua."""
    punti = gpd.points_from_xy(osservazioni.decimalLongitude, osservazioni.decimalLatitude)
    g = gpd.GeoDataFrame(osservazioni, geometry=punti, crs=4326).to_crs(32633)
    g = g[~(g.coordinateUncertaintyInMeters > 1000)]
    g = g.assign(
        i=np.floor(g.geometry.x / CELLA).astype(int),
        j=np.floor(g.geometry.y / CELLA).astype(int),
        uccello=g.gruppo == "Uccelli acquatici",
    )
    acqua = confini()[0]["laguna"].union(
        gpd.read_file(DATI / "saline.geojson").to_crs(32633).geometry.buffer(8).union_all().buffer(-8)
    )
    x0, y0, x1, y1 = (int(v // CELLA) for v in acqua.bounds)
    righe = []
    for i in range(x0, x1 + 1):
        for j in range(y0, y1 + 1):
            forma = box(i * CELLA, j * CELLA, (i + 1) * CELLA, (j + 1) * CELLA).intersection(acqua)
            if forma.area < 0.04 * CELLA**2:
                continue
            q = g[(g.i == i) & (g.j == j)]
            anno = q.year.max()
            righe.append(
                {
                    "sommerse": int(q[~q.uccello].species.nunique()),
                    "uccelli": int(q[q.uccello].species.nunique()),
                    "osservazioni": len(q),
                    "ultimo": int(anno) if anno == anno else None,
                    "geometry": forma.simplify(3),
                }
            )
    celle = gpd.GeoDataFrame(righe, crs=32633).to_crs(4326)
    celle.geometry = celle.geometry.set_precision(1e-6)
    (DATI / "specie_celle.geojson").unlink(missing_ok=True)
    celle.to_file(DATI / "specie_celle.geojson", driver="GeoJSON")
    print(
        f"quadrati {len(celle)}, senza osservazioni {int((celle.osservazioni == 0).sum())},",
        f"con specie sommerse {int((celle.sommerse > 0).sum())}, con uccelli {int((celle.uccelli > 0).sum())}",
    )


def main():
    d = pd.read_csv(LAVORO / "gbif.csv.gz")
    libere = d[d.license.str.contains("zero|/by/", na=False) & d.species.notna()].copy()
    libere["gruppo"] = libere.apply(gruppo, axis=1)
    acqua = libere[libere.gruppo.notna() & ~libere.species.isin(DUBBIE)]
    registro = ambienti(sorted(acqua.species.unique()))
    marine = acqua.species.map(registro).notna()
    acqua = acqua[marine | (acqua.gruppo == "Uccelli acquatici") | (acqua.gruppo == "Piante sommerse")]
    uccelli = (acqua.gruppo == "Uccelli acquatici").mean()
    print(
        f"osservazioni libere {len(libere)} su {len(d)}, di specie d'acqua {len(acqua)}, uccelli {uccelli:.0%}"
    )
    salva_fonti(acqua)
    salva_specie(acqua, registro)
    salva_celle(acqua)


if __name__ == "__main__":
    main()
