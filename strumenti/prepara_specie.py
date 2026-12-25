"""Elenco delle specie, mesi di osservazione e ricchezza per celle di 500 m.

Solo osservazioni con licenza CC0 o CC BY, cosi' tutto il materiale resta riutilizzabile. Le posizioni esatte non si
pubblicano mai: nel sito arrivano soltanto elenchi e conteggi.
"""

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
LAVORO = QUI / "_lavoro"
MEMORIA = LAVORO / "nomi.json"
CELLA = 500
CLASSI = {
    "Aves": "Uccelli",
    "Mammalia": "Mammiferi",
    "Reptilia": "Rettili",
    "Squamata": "Rettili",
    "Testudines": "Rettili",
    "Amphibia": "Anfibi",
    "Actinopterygii": "Pesci",
    "Elasmobranchii": "Pesci",
    "Insecta": "Insetti",
    "Ascidiacea": "Altri invertebrati",
}
PIANTE_MARINE = ("Posidoniaceae", "Cymodoceaceae", "Zosteraceae", "Ruppiaceae")


def chiedi(indirizzo):
    richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "static-map-builder/1.0"})
    return json.loads(urllib.request.urlopen(richiesta, timeout=15).read())


def gruppo(riga):
    if riga["class"] in CLASSI:
        return CLASSI[riga["class"]]
    if riga.kingdom == "Plantae":
        if str(riga.family) in PIANTE_MARINE:
            return "Piante marine"
        return "Alghe" if riga.phylum in ("Chlorophyta", "Rhodophyta") else "Piante"
    if riga.kingdom == "Animalia":
        return "Pesci" if riga.phylum == "Chordata" else "Altri invertebrati"
    return {"Chromista": "Alghe", "Fungi": "Funghi e licheni"}.get(riga.kingdom, "Microrganismi")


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


def salva_specie(osservazioni):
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
                "mesi": mesi if any(mesi) else None,
                "foto": foto.get(r.species),
            }
        )
    testo = json.dumps(elenco, ensure_ascii=False, separators=(",", ":"))
    (DATI / "specie.json").write_text(testo, encoding="utf-8")
    colonne = {"nome": "nome_italiano", "latino": "nome_scientifico", "gruppo": "gruppo", "n": "osservazioni"}
    colonne |= {"ultimo": "ultimo_anno", "iucn": "lista_rossa_iucn", "gbif": "chiave_gbif"}
    tabella = pd.DataFrame(elenco)[list(colonne)].rename(columns=colonne).astype({"ultimo_anno": "Int64"})
    tabella.to_csv(DATI / "specie.csv", index=False, encoding="utf-8")
    print("specie", len(elenco), "| con nome italiano", sum(bool(s["nome"]) for s in elenco), end=" | ")
    print("con foto", sum(bool(s["foto"]) for s in elenco), "|", specie.gruppo.value_counts().to_dict())


def salva_celle(osservazioni):
    punti = gpd.points_from_xy(osservazioni.decimalLongitude, osservazioni.decimalLatitude)
    g = gpd.GeoDataFrame(osservazioni, geometry=punti, crs=4326).to_crs(32633)
    g = g[~(g.coordinateUncertaintyInMeters > 1000)]
    g = g.assign(
        i=np.floor(g.geometry.x / CELLA).astype(int),
        j=np.floor(g.geometry.y / CELLA).astype(int),
        uccello=(g.gruppo == "Uccelli").astype(int),
    )
    conta = g.groupby(["i", "j"]).agg(
        specie=("species", "nunique"), osservazioni=("key", "size"), uccelli=("uccello", "sum")
    )
    conta = conta.reset_index()
    quadrati = [box(i * CELLA, j * CELLA, (i + 1) * CELLA, (j + 1) * CELLA) for i, j in zip(conta.i, conta.j)]
    celle = gpd.GeoDataFrame(conta[["specie", "osservazioni", "uccelli"]], geometry=quadrati, crs=32633)
    celle = celle.to_crs(4326)
    celle.geometry = celle.geometry.set_precision(1e-6)
    celle.to_file(DATI / "specie_celle.geojson", driver="GeoJSON")
    print("celle", len(celle))


def main():
    d = pd.read_csv(LAVORO / "gbif.csv.gz")
    libere = d[d.license.str.contains("zero|/by/", na=False) & d.species.notna()].copy()
    libere["gruppo"] = libere.apply(gruppo, axis=1)
    uccelli = (libere.gruppo == "Uccelli").mean()
    print(f"osservazioni libere {len(libere)} su {len(d)}, di cui uccelli {uccelli:.0%}")
    salva_fonti(libere)
    salva_specie(libere)
    salva_celle(libere)


if __name__ == "__main__":
    main()
