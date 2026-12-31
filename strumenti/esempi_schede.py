"""Gli esempi svolti delle schede di metodo su laser, misure in acqua, riva, immagini dopo il vento e specie.

Rifa' i conti del sito su pochi casi, scelti con una regola e non a mano, e si ferma se non tornano con i file pubblicati:
- laser: nel passaggio con piu' misure, il tratto con almeno otto echi piu' vicino al punto SM05 di ARPA, in mezzo agli atolli;
- misure: lo stesso punto, a luglio, il mese piu' salato;
- riva: il taglio di mezzo di Punta d'Alga nell'ultima estate, e il punto della costa esterna che avanza di piu';
- vento: il punto SM05 nel giorno limpido e in quello piu' torbido;
- specie: la specie sommersa piu' osservata e il quadrato piu' ricco.

    python esempi_schede.py            tutti
    python esempi_schede.py laser      uno solo

Servono i dati scaricati da scarica_icesat.py, scarica_riva.py, scarica_costa.py e scarica_biodiversita.py; "vento" legge dalla rete.
Scrive dati/metodi/laser.json, misure.json, riva.json, vento.json e specie.json.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
SM05 = (12.46417, 37.87194)
A_METRI = Transformer.from_crs(4326, 32633, always_xy=True)


def leggi(nome):
    return json.loads((DATI / nome).read_text(encoding="utf-8"))


def tondi(valori, n=2):
    return [None if v != v else round(float(v), n) for v in valori]


def laser():
    import prepara_profondita as p

    tutto, sx = leggi("profondita/profili.json"), A_METRI.transform(*SM05)
    tabella = pd.read_csv(DATI / "profondita" / "profondita_laser.csv")
    data = tabella.data.value_counts().idxmax()
    laguna = p.confini()[0]["laguna"].buffer(-p.RIVA)
    file = [f for f in p.LAVORO.glob(f"ATL24_{data.replace('-', '')}*[0-9].npz")]
    letti = [q for q in (p.leggi(f, laguna) for f in file) if q is not None and len(q) > 200]
    q = max(letti, key=len)
    suoi = p.tratti(q, float(q.superficie[q.classe == p.SUPERFICIE_PH].median()))
    ricchi = suoi[suoi.fotoni >= 8]
    vicino = ricchi.loc[np.hypot(ricchi.x - sx[0], ricchi.y - sx[1]).idxmin()]
    qui = q[(q.fascio == vicino.fascio) & (q.y // p.TRATTO == vicino.tratto)]
    echi = qui[qui.classe == p.FONDO_PH].sort_values("quota")
    presi = echi[(echi.fiducia >= p.FIDUCIA) & (echi.qualita == 0)]
    profondita = tutto["livello"] - float(presi.quota.median())
    a = tabella[(tabella.data == data) & (tabella.fotoni == len(presi))]
    assert (np.abs(a.profondita_m - round(profondita, 2)) < 0.011).any(), "il tratto non torna con la tabella"
    attorno = q[(q.fascio == vicino.fascio) & (np.abs(q.y - vicino.y) < 400)]
    fondo = attorno[attorno.classe == p.FONDO_PH]
    buoni = (fondo.fiducia >= p.FIDUCIA) & (fondo.qualita == 0)
    superficie = attorno[attorno.classe == p.SUPERFICIE_PH].iloc[:: max(1, len(attorno) // 900)]

    # I due falsi fondi: a che profondita' stanno gli echi con il codice di qualita' diverso da zero.
    falsi, veri = [], []
    for f in sorted(p.LAVORO.glob("ATL24_*[0-9].npz")):
        z = p.leggi(f, laguna)
        if z is None:
            continue
        b = z[(z.classe == p.FONDO_PH) & (z.fiducia >= p.FIDUCIA)]
        d = b.superficie - b.quota
        falsi.append(d[b.qualita != 0].to_numpy())
        veri.append(d[b.qualita == 0].to_numpy())
    falsi, veri = np.concatenate(falsi), np.concatenate(veri)
    scala = np.arange(0, 3.01, 0.05)

    # Le misure ripetute, dalla tabella pubblicata: due date diverse entro 15 metri.
    x, y = A_METRI.transform(tabella.lon, tabella.lat)
    t = pd.DataFrame({"x": x, "y": y, "quota": tabella.quota_fondo_m, "data": tabella.data})
    scarti = p.ripetizioni(t)
    livelli = tabella.groupby("data").livello_acqua_m.first()
    return {
        "data": data,
        "ora": tabella.ora_utc[tabella.data == data].iloc[0],
        "fascio": p.FASCI[int(vicino.fascio)],
        "metri_da_sm05": round(float(np.hypot(vicino.x - sx[0], vicino.y - sx[1]))),
        "echi": [
            [round(float(r.quota), 2), round(float(r.fiducia), 2), int(r.qualita)] for r in echi.itertuples()
        ],
        "presi": len(presi),
        "mediana": round(float(presi.quota.median()), 2),
        "superficie": round(float(q.superficie[q.classe == p.SUPERFICIE_PH].median()), 2),
        "livello": tutto["livello"],
        "profondita": round(profondita, 2),
        "striscia": {
            "da": 0,
            "superficie": [tondi(superficie.y - vicino.y, 0), tondi(superficie.quota)],
            "fondo": [tondi(fondo.y[buoni] - vicino.y, 0), tondi(fondo.quota[buoni])],
            "tolti": [tondi(fondo.y[~buoni] - vicino.y, 0), tondi(fondo.quota[~buoni])],
        },
        "falsi": {
            "quanti": int(len(falsi)),
            "buoni": int(len(veri)),
            "passo": 0.05,
            "conta": np.histogram(falsi, scala)[0].tolist(),
            "conta_buoni": np.histogram(veri, scala)[0].tolist(),
        },
        "ripetute": {
            "coppie": len(scarti),
            "conta": np.histogram(np.abs(scarti) * 100, np.arange(0, 61, 4))[0].tolist(),
        },
        "livelli": {"basso": round(float(livelli.min()), 2), "alto": round(float(livelli.max()), 2)},
    }


def misure():
    a = leggi("acqua/acqua.json")
    p = next(q for q in a["punti"] if q["codice"] == "SM05")
    mese = int(np.argmax(p["sale"]))
    mare = 37.8
    passaggi = [v for q, v in p["satellite"] if int(q[5:7]) == mese + 1]
    date = [q for q, v in p["satellite"] if int(q[5:7]) == mese + 1]
    vecchia = a["prima"]["punti"][p["prima"]]
    tabella = pd.read_csv(DATI / "acqua" / "arpa_2024.csv")
    coppie = [(v, w) for v, w in zip(vecchia["sale"], p["sale"]) if v is not None]
    return {
        "mese": mese,
        "sale": p["sale"][mese],
        "mare": mare,
        "evaporata": round(100 * (1 - mare / p["sale"][mese]), 1),
        "sonda": p["temperatura"][mese],
        "passaggi": [[d, v] for d, v in zip(date, passaggi)],
        "media": round(float(np.mean(passaggi)), 1),
        "scarto": round(float(np.mean(passaggi)) - p["temperatura"][mese], 1),
        "ph": [round(float(tabella.ph.min()), 2), round(float(tabella.ph.max()), 2)],
        "ossigeno": [
            round(float(v), 1)
            for v in np.percentile(tabella.ossigeno_perc[tabella.ossigeno_perc > 50], [0, 50, 100])
        ],
        "sale_medio": round(float(tabella.salinita_psu.mean()), 2),
        "prima_e_ora": [round(float(np.mean([c[k] for c in coppie])), 1) for k in (0, 1)],
        "scarto_dal_2005": round(float(np.mean([b - c for c, b in coppie])), 1),
    }


def riva():
    import prepara_riva as r

    raccolta = r.estati("punta")
    anno = max(a for _, a in raccolta)
    e, prima = raccolta["sentinel", anno], raccolta["landsat", 1984]
    k = 3  # il taglio di mezzo
    quota = r.TAGLI[k]

    def lungo(estate):
        ovest, _, est, nord = r.GRIGLIE["punta"]
        x = np.arange(ovest + 5, est, r.CELLA)
        riga = (nord - quota) / r.CELLA - 0.5
        a, peso = int(riga), riga % 1
        v = estate["bande"][3][a] * (1 - peso) + estate["bande"][3][a + 1] * peso
        dentro = (x > r.FRA[0]) & (x < r.FRA[1])
        return x[dentro], v[dentro]

    ora_, allora = r.attraversa(e["bande"][3], r.SOGLIA["sentinel"]), r.attraversa(
        prima["bande"][3], r.SOGLIA["landsat"]
    )
    x, v = lungo(e)
    i = int(np.searchsorted(x, ora_[k, 0]))
    punta = leggi("riva/riva.json")
    spostati = allora[:, 0] - ora_[:, 0]
    pubblicato = next(q[3] for q in punta["estati"] if q[0] == anno)
    assert abs(round(float(np.nanmedian(spostati))) - pubblicato) <= 1, (np.nanmedian(spostati), pubblicato)
    x0, v0 = lungo(prima)

    # La riva esterna: il punto che avanza di piu', con i profili gia' estratti da prepara_costa.py.
    import prepara_costa as c

    costa = pd.read_csv(DATI / "riva" / "costa_esterna.csv")
    meglio = costa[costa.stato == "avanza"].sort_values("spostamento_m").iloc[-1]
    t = int(meglio.taglio)
    z = np.load(c.LAVORO / "profili.npz")
    nomi = z["nomi"]
    p = z["profili"][:, t]

    def estate(a):
        sue = p[[("_landsat_" in n) and n.startswith(str(a)) for n in nomi]]
        return np.nanmedian(sue, 0)

    ultima = int(max(n[:4] for n in nomi if "_landsat_" in n))
    m = estate(ultima)
    riva_ora, riva_allora = c.riva(m), c.riva(estate(1984))
    dura = np.lib.stride_tricks.sliding_window_view(m > c.TERRA, c.LUNGO).all(1)
    inizio = int(dura.argmax())
    cresta = m[inizio]
    for valore in m[inizio : inizio + c.CRESTA]:
        if valore < 0.9 * cresta:
            break
        cresta = max(cresta, valore)
    serie = [meglio[f"m_{a}"] for a in range(1984, ultima + 1)]
    return {
        "punta": {
            "anno": anno,
            "immagini": e["immagini"],
            "nord": int(quota),
            "soglia": r.SOGLIA["sentinel"],
            "soglia_landsat": r.SOGLIA["landsat"],
            "x": tondi(x - x[0], 0),
            "v": tondi(v, 3),
            "x0": tondi(x0 - x[0], 0),
            "v0": tondi(v0, 3),
            "fra": [[round(float(x[j] - x[0])), round(float(v[j]), 3)] for j in (i - 1, i)],
            "riva": round(float(ora_[k, 0] - x[0]), 1),
            "riva_1984": round(float(allora[k, 0] - x[0]), 1),
            "tagli": tondi(spostati, 0),
            "spostamento": pubblicato,
        },
        "costa": {
            "taglio": t,
            "luogo": meglio.luogo,
            "anno": ultima,
            "s": tondi(c.S, 1),
            "v": tondi(m, 4),
            "v0": tondi(estate(1984), 4),
            "mare": c.MARE,
            "cresta": round(float(cresta), 3),
            "livello": round(float(c.MARE + 0.5 * (cresta - c.MARE)), 3),
            "riva": round(float(riva_ora), 1),
            "riva_1984": round(float(riva_allora), 1),
            "serie": tondi(serie, 0),
            "spostamento": int(meglio.spostamento_m),
            "prime": tondi(serie[:5], 0),
            "ultime": tondi(serie[-5:], 0),
            "velocita": [
                round(float(meglio[n]), 1) for n in ("velocita_m_anno", "velocita_bassa", "velocita_alta")
            ],
            "foto": [round(float(meglio[f"foto_{a}_m"])) for a in (1999, 2005, 2019)],
        },
        "stati": costa.stato.value_counts().to_dict(),
    }


def vento():
    import prepara_burrasche as b
    import rasterio as rio
    from rasterio.windows import Window

    x, y = A_METRI.transform(*SM05)
    base, esito = "https://earth-search.aws.element84.com/v1/collections", {}
    scelti = {g["id"]: g for g in b.giorni()}
    for nome in ("limpida", "maestrale"):
        g = scelti[nome]
        scena = json.loads(b.chiedi(f"{base}/{g['collezione']}/items/{g['scena']}"))
        p, valori = scena["properties"], {}
        for banda in ("red", "green", "blue", "swir16"):
            voce = scena["assets"][banda]
            with rio.open("/vsicurl/" + voce["href"]) as d:
                riga, colonna = d.index(x, y)
                lato = 15 if d.res[0] == 10 else 8
                # Per il riflesso serve la media attorno; per i colori il pixel.
                raggio = lato * 2 if banda == "swir16" else 1
                v = d.read(
                    1, window=Window(colonna - raggio, riga - raggio, 2 * raggio + 1, 2 * raggio + 1)
                ).astype(float)
            salto = voce.get("raster:bands", [{}])[0].get("offset", 0) if "c1" in scena["collection"] else 0
            if (
                "c1" not in scena["collection"]
                and p["s2:processing_baseline"] >= "04.00"
                and not p["earthsearch:boa_offset_applied"]
            ):
                salto = -0.1
            v = np.where(v > 0, v * 1e-4 + salto, np.nan)
            valori[banda] = float(np.nanmedian(v)) if banda == "swir16" else float(v[1, 1])
        riflesso = valori["swir16"]
        colori = {
            k: np.clip((valori[k] - riflesso) / b.BANDE[k], 0, 1) ** b.GAMMA for k in ("red", "green", "blue")
        }
        esito[nome] = {
            "giorno": g["giorno"],
            "vento": float(g["vento_ms"]),
            "da": g["da"],
            "riflettanza": {k: round(v, 4) for k, v in valori.items()},
            "senza_riflesso": {k: round(valori[k] - riflesso, 4) for k in ("red", "green", "blue")},
            "colore": {k: round(255 * float(v)) for k, v in colori.items()},
        }
    esito["bianco"], esito["gamma"] = b.BANDE, b.GAMMA
    esito["giorni"] = [{k: g[k] for k in ("id", "voce", "giorno", "vento_ms", "da")} for g in b.giorni()]
    return esito


def specie():
    import geopandas as gpd
    import prepara_specie as s

    d = pd.read_csv(s.LAVORO / "gbif.csv.gz")
    libere = d[d.license.str.contains("zero|/by/", na=False)]
    con_nome = libere[libere.species.notna()].copy()
    con_nome["gruppo"] = con_nome.apply(s.gruppo, axis=1)
    acqua = con_nome[con_nome.gruppo.notna() & ~con_nome.species.isin(s.DUBBIE)]
    registro = json.loads(s.REGISTRO.read_text(encoding="utf-8"))
    marine = acqua.species.map(registro).notna()
    buone = acqua[marine | acqua.gruppo.isin(["Uccelli acquatici", "Piante sommerse"])]
    elenco = leggi("specie.json")
    assert buone.species.nunique() == len(elenco) and len(buone) == sum(
        v["n"] for v in elenco
    ), "le specie non tornano"
    precise = buone[~(buone.coordinateUncertaintyInMeters > 1000)]
    celle = gpd.read_file(DATI / "specie_celle.geojson").drop(columns="geometry")
    ricca = celle.loc[celle.sommerse.idxmax()]
    visti = celle[celle.osservazioni > 0]
    tutte = visti.sommerse + visti.uccelli
    sommersa = next(v for v in elenco if v["gruppo"] != "Uccelli acquatici")
    gruppi = pd.DataFrame(elenco).groupby("gruppo").agg(specie=("latino", "size"), osservazioni=("n", "sum"))
    mesi = lambda chi: np.sum(
        [v["mesi"] for v in elenco if v["mesi"] and (v["gruppo"] == "Uccelli acquatici") == chi], 0
    ).tolist()
    anni = buone.year.dropna().astype(int)
    return {
        "passi": [
            ["Osservazioni con coordinate nel riquadro", len(d), int(d.species.nunique())],
            ["Con licenza CC0 o CC BY", len(libere), int(libere.species.nunique())],
            ["Riconosciute fino alla specie", len(con_nome), int(con_nome.species.nunique())],
            ["Dei gruppi che vivono in acqua", len(acqua), int(acqua.species.nunique())],
            [
                "Marine o salmastre secondo WoRMS, uccelli acquatici, piante sommerse",
                len(buone),
                int(buone.species.nunique()),
            ],
            [
                "Con posizione precisa a meno di un chilometro, per i quadrati",
                len(precise),
                int(precise.species.nunique()),
            ],
        ],
        "sommersa": {k: sommersa[k] for k in ("nome", "latino", "gruppo", "n", "ultimo", "worms")},
        "ricca": {k: int(ricca[k]) for k in ("sommerse", "uccelli", "osservazioni", "ultimo")},
        "seconda": int(celle.sommerse.nlargest(2).iloc[1]),
        "non_commerciali": round(
            100 * float(d.license[~d.index.isin(libere.index)].str.contains("nc", na=False).mean())
        ),
        "quadrati": len(celle),
        "vuoti": int((celle.osservazioni == 0).sum()),
        "senza_sommerse": int((celle.sommerse == 0).sum()),
        "sforzo": [visti.osservazioni.astype(int).tolist(), tutte.astype(int).tolist()],
        "correlazione": round(float(np.corrcoef(visti.osservazioni.rank(), tutte.rank())[0, 1]), 2),
        "primi_dieci": round(100 * float(celle.osservazioni.nlargest(10).sum() / celle.osservazioni.sum())),
        "gruppi": [
            [g, int(r.specie), int(r.osservazioni)]
            for g, r in gruppi.sort_values("specie", ascending=False).iterrows()
        ],
        "mesi": {"uccelli": mesi(True), "sommerse": mesi(False)},
        "dal_2010": round(100 * float((anni >= 2010).mean())),
        "una_volta": int(sum(v["n"] == 1 for v in elenco)),
    }


def main():
    tutti = {"laser": laser, "misure": misure, "riva": riva, "vento": vento, "specie": specie}
    for nome in sys.argv[1:] or tutti:
        contenuto = tutti[nome]()
        testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
        (DATI / "metodi" / f"{nome}.json").write_text(testo, encoding="utf-8", newline="\n")
        print(nome, testo[:1500], flush=True)


if __name__ == "__main__":
    if "vento" in sys.argv[1:] or len(sys.argv) == 1:
        from scarica_landsat import esegui

        esegui(main)
    else:
        main()
