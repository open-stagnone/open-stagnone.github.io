"""Profondita' di tutta la laguna dal colore dell'acqua: Sentinel-2 tarato sul laser di ICESat-2.

Metodo:
1. di ogni giorno limpido si toglie la luce riflessa dalla superficie: e' quella che resta nell'infrarosso a 1.600 nm, che
   l'acqua assorbe del tutto. I giorni in cui la superficie brilla troppo si scartano;
2. per ogni punto e per ogni banda si prende la mediana dei giorni rimasti, poi la mediana dei nove punti attorno;
3. la profondita' e' una somma pesata dei logaritmi di blu, verde, rosso, red edge (B05, 705 nm) e infrarosso vicino. I pesi
   li decide il laser, con una regressione robusta in cui ogni fascia di profondita' conta allo stesso modo;
4. l'errore si misura dove la taratura non ha guardato: si escludono a turno zone di 2 chilometri, poi un bacino intero.

Il rapporto fra blu e verde, che si usa in mare, qui non basta: in laguna blu e verde dicono piu' il tipo di fondo che la
profondita'. La luce del red edge (B05, 705 nm) invece si spegne per piu' di meta' a ogni metro d'acqua.

Prima servono scarica_sentinel_laguna.py e prepara_profondita.py. Scrive:
    dati/geotiff/profondita_laguna.tif     la mappa, in metri sotto il livello tipico dell'acqua, e la sua incertezza
    dati/profondita/bacini.csv             superficie, profondita' media e volume di ogni settore
    dati/profondita/mappa.json             errori, bacini e stime lungo le tracce del laser, per la sezione Analisi

    python prepara_batimetria.py                  tutto
    python prepara_batimetria.py --incertezza     ricalcola solo la seconda banda, senza le immagini
"""

import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio as rio
from affine import Affine
from rasterio.features import geometry_mask
from scipy.ndimage import binary_dilation, median_filter, zoom

from prepara_temperatura import UTM, confini
from scarica_sentinel_laguna import AREA, LAVORO

DATI = Path(__file__).resolve().parents[1] / "dati"
CELLA = 10  # metri
FORMA = ((AREA[3] - AREA[1]) // CELLA, (AREA[2] - AREA[0]) // CELLA)
GRIGLIA = Affine(CELLA, 0, AREA[0], 0, -CELLA, AREA[3])
BANDE = ("blue", "green", "red", "rededge1", "nir")
COPERTA = (0, 1, 3, 8, 9, 10)  # classi di scena: senza dato, difettosa, ombra, nubi, cirri
VISTA = 0.9  # quota della laguna che si deve vedere
RIFLESSO, VICINO = 200, 300  # riflettanza per 10.000 a 1.600 e 840 nm: oltre, la superficie brilla
RESTO = 10  # si aggiunge prima del logaritmo, perche' l'acqua scura resti sopra lo zero
RIVA = 20  # metri: piu' vicino, un punto da 20 metri mescola acqua e terra
FASCE = (0.75, 1, 1.5, 2)  # metri: ogni fascia pesa uguale nella taratura
ZONA = 2000  # metri
CLASSI = (0, 0.5, 1, 1.5, 2, 9)  # metri, per la tabella dei bacini
DUBBIO = "Incertezza, metri: 95 stime su 100 sbagliano meno di cosi'"
NOMI = {
    "laguna": "Tutta la laguna",
    "bocca_nord": "Bocca Nord",
    "nord": "Nord",
    "centro": "Centro",
    "soglia": "Soglia sud",
    "sud": "Bacino sud",
}


def maschera(forma):
    return geometry_mask([forma], FORMA, GRIGLIA, invert=True)


def a_dieci_metri(valori):
    if valori.shape == FORMA:
        return valori.astype("f4")
    quanto = (FORMA[0] / valori.shape[0], FORMA[1] / valori.shape[1])
    return zoom(valori.astype("f4"), quanto, order=1, grid_mode=True, mode="nearest")


def leggi(file, acqua):
    """Un giorno sui soli punti della laguna: le bande senza il riflesso e dove l'acqua si vede. Vuoto se brilla."""
    d = np.load(file)
    coperta = binary_dilation(np.isin(d["scl"], COPERTA), iterations=2)
    visibile = ~np.repeat(np.repeat(coperta, 2, 0), 2, 1)
    for banda in BANDE:
        if d[banda].shape == FORMA:
            visibile &= d[banda] > -32768
    visibile = visibile[acqua]
    riflesso = np.median(a_dieci_metri(d["swir16"])[acqua][visibile]) if visibile.any() else np.inf
    valori = np.stack([a_dieci_metri(np.maximum(d[b], -1000))[acqua] for b in BANDE])
    if visibile.mean() < VISTA or riflesso > RIFLESSO or np.median(valori[-1][visibile]) > VICINO:
        return None
    return np.where(visibile, valori - riflesso, np.nan).astype("f4")


def colori(file, acqua):
    """Per ogni punto della laguna i logaritmi delle cinque bande, dalla mediana dei giorni limpidi."""
    with ThreadPoolExecutor(6) as gruppo:
        giorni = {
            f.stem: v for f, v in zip(file, gruppo.map(lambda f: leggi(f, acqua), file)) if v is not None
        }
    pila = np.stack(list(giorni.values()))
    colonne = []
    for k in range(len(BANDE)):
        griglia = np.full(FORMA, np.nan, "f4")
        griglia[acqua] = np.nanmedian(pila[:, k], axis=0)
        griglia[~acqua] = np.nanmedian(griglia)
        colonne.append(np.log(np.maximum(median_filter(griglia, 3)[acqua] + RESTO, 5)))
    return np.stack(colonne, axis=1), list(giorni)


def tara(x, y, giri=30):
    """Regressione robusta: ogni fascia di profondita' ha lo stesso peso, i punti lontani dalla retta contano meno."""
    fascia = np.digitize(y, FASCE)
    pesi = 1 / np.bincount(fascia, minlength=len(FASCE) + 1)[fascia]
    a, w = np.column_stack([np.ones(len(x)), x]), pesi
    for _ in range(giri):
        c = np.linalg.solve((a * w[:, None]).T @ a, (a * w[:, None]).T @ y)
        scarto = np.abs(y - a @ c)
        w = pesi / np.maximum(scarto / (1.5 * 1.4826 * np.median(scarto)), 1)
    return c


def calcola(c, x):
    return c[0] + x @ c[1:]


def alla_cieca(x, y, gruppi):
    """La stima di ogni gruppo fatta con una taratura che non l'ha mai visto."""
    esito = np.empty(len(y))
    for g in np.unique(gruppi):
        suo = gruppi == g
        esito[suo] = calcola(tara(x[~suo], y[~suo]), x[suo])
    return esito


def errori(stima, vera):
    e = stima - vera
    return {
        "medio_cm": round(float(np.abs(e).mean()) * 100),
        "p90_cm": round(float(np.percentile(np.abs(e), 90)) * 100),
        "r": round(float(np.corrcoef(stima, vera)[0, 1]), 2),
    }


def incertezza(stima, vera, dove):
    """Di quanto puo' sbagliare la mappa in ogni punto: l'errore che 95 stime alla cieca su 100 non superano, fra quelle con una
    profondita' simile. Cresce con la profondita', e non scende mai."""
    inizio = max(0.25, float(np.floor(np.percentile(stima, 2) * 4) / 4))
    fine = max(inizio + 0.25, float(np.percentile(stima, 99.5)))
    gradini = np.arange(inizio, fine, 0.25)
    vicine = [np.argsort(np.abs(stima - g))[: min(300, len(stima) // 6)] for g in gradini]
    curva = np.maximum.accumulate([np.percentile(np.abs(stima - vera)[v], 95) for v in vicine])
    return np.where(np.isfinite(dove), np.interp(np.nan_to_num(dove), gradini, curva), np.nan)


def bacini(mappa, forme):
    """Superficie, profondita' e volume di ogni settore, e quanta parte sta in ogni classe di profondita'.

    Qui contano anche i primi metri dalla riva, che la mappa non mostra: senza, il volume verrebbe troppo alto.
    """
    righe = []
    for nome, testo in NOMI.items():
        v = mappa[maschera(forme[nome]) & np.isfinite(mappa)]
        quote = np.histogram(v, CLASSI)[0] / len(v)
        km2 = forme[nome].area / 1e6
        righe.append(
            {
                "id": nome,
                "nome": testo,
                "km2": round(km2, 1),
                "media": round(float(v.mean()), 3),
                "volume": round(float(v.mean()) * km2, 1),  # milioni di metri cubi
                "quote": [round(float(q) * 100) for q in quote],
            }
        )
    return righe


def scrivi_mappa(mappa, dubbio, giorni):
    """Il GeoTIFF, ritagliato attorno ai punti che hanno un valore: profondita' e incertezza."""
    righe, colonne = (np.flatnonzero(np.isfinite(mappa).any(k)) for k in (1, 0))
    alto, lato = righe[0], colonne[0]
    taglio = np.s_[alto : righe[-1] + 1, lato : colonne[-1] + 1]
    salva(mappa[taglio], dubbio[taglio], GRIGLIA * Affine.translation(lato, alto), len(giorni))


def salva(mappa, dubbio, griglia, giorni):
    bande = ((mappa, "Profondita', metri sotto il livello tipico dell'acqua"), (dubbio, DUBBIO))
    profilo = dict(
        driver="GTiff",
        height=mappa.shape[0],
        width=mappa.shape[1],
        count=2,
        dtype="float32",
        crs=f"EPSG:{UTM}",
        transform=griglia,
        nodata=-9999,
        compress="deflate",
        predictor=3,
    )
    with rio.open(DATI / "geotiff" / "profondita_laguna.tif", "w", **profilo) as d:
        for k, (valori, testo) in enumerate(bande, 1):
            d.write(np.where(np.isfinite(valori), valori, -9999).astype("f4"), k)
            d.set_band_description(k, testo)
        d.update_tags(passaggi=giorni)


def solo_incertezza():
    """La seconda banda dalle stime gia' pubblicate: la profondita' resta quella che e'."""
    contenuto = json.loads((DATI / "profondita" / "mappa.json").read_text(encoding="utf-8"))
    vera = pd.read_csv(DATI / "profondita" / "profondita_laser.csv").profondita_m.to_numpy()
    stima = np.array(contenuto["stime"], float)
    ci_sono = np.isfinite(stima)
    with rio.open(DATI / "geotiff" / "profondita_laguna.tif") as d:
        mappa, griglia = d.read(1, masked=True).astype(float).filled(np.nan), d.transform
    salva(mappa, incertezza(stima[ci_sono], vera[ci_sono], mappa), griglia, contenuto["giorni"])


def main():
    forme = confini()[0]
    acqua = maschera(forme["laguna"])
    file = sorted(LAVORO.glob("*.npz"))
    x, giorni = colori(file, acqua)

    laser = pd.read_csv(DATI / "profondita" / "profondita_laser.csv")
    punti = gpd.GeoSeries(gpd.points_from_xy(laser.lon, laser.lat), crs=4326).to_crs(UTM)
    colonna = ((punti.x - AREA[0]) // CELLA).astype(int).to_numpy()
    riga = ((AREA[3] - punti.y) // CELLA).astype(int).to_numpy()
    posto = np.full(FORMA, -1)
    posto[acqua] = np.arange(len(x))
    quale = posto[riga, colonna]
    dentro = quale >= 0
    y, xl = laser.profondita_m.to_numpy()[dentro], x[quale[dentro]]

    lato = ZONA // CELLA
    zona = (riga // lato * 1000 + colonna // lato)[dentro]
    bacino = np.full(FORMA, "", "U10")
    for nome in list(NOMI)[1:]:
        bacino[maschera(forme[nome])] = nome
    stima = alla_cieca(xl, y, zona)
    altrove = alla_cieca(xl, y, bacino[riga, colonna][dentro])

    # Due mappe da meta' dei giorni ciascuna: quanto si somigliano dice quanto conta la scelta delle immagini.
    meta = [colori([f for f in file if f.stem in giorni[k::2]], acqua)[0] for k in (0, 1)]
    a, b = (calcola(tara(m[quale[dentro]], y), m) for m in meta)

    mappa = np.full(FORMA, np.nan)
    mappa[acqua] = np.maximum(calcola(tara(xl, y), x), 0.05)
    tabella = bacini(mappa, forme)
    mappa[~maschera(forme["laguna"].buffer(-RIVA))] = np.nan
    scrivi_mappa(mappa, incertezza(stima, y, mappa), giorni)

    limiti = ["0-0,5", "0,5-1", "1-1,5", "1,5-2", "oltre 2"]
    with open(DATI / "profondita" / "bacini.csv", "w", encoding="utf-8", newline="") as f:
        scrittore = csv.writer(f, lineterminator="\n")
        intestazioni = ["settore", "superficie_km2", "profondita_media_m", "volume_milioni_m3"]
        scrittore.writerow(
            intestazioni + [f"quota_{v.replace(' ', '_').replace(',', '.')}_m" for v in limiti]
        )
        scrittore.writerows(
            [r["nome"], r["km2"], f"{r['media']:.2f}", r["volume"], *r["quote"]] for r in tabella
        )

    stime = np.full(len(laser), None, object)
    stime[dentro] = [round(float(v), 2) for v in stima]
    fasce = []
    for da, a_ in zip((0, *FASCE), (*FASCE, 9)):
        k = (y >= da) & (y < a_)
        e = (stima - y)[k]
        fasce.append(
            [da, a_, round(float(np.abs(e).mean()) * 100), round(float(e.mean()) * 100), int(k.sum())]
        )
    contenuto = {
        "giorni": len(giorni),
        "primo": giorni[0],
        "ultimo": giorni[-1],
        "errore": {**errori(stima, y), "zone": len(np.unique(zona)), "tratti": len(y)},
        "bacino_escluso": errori(altrove, y),
        "fasce": fasce,
        "meta_cm": round(float(np.median(np.abs(a - b))) * 100),
        "bacini": tabella,
        "stime": stime.tolist(),
    }
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    (DATI / "profondita" / "mappa.json").write_text(testo, encoding="utf-8")

    print({k: v for k, v in contenuto.items() if k not in ("stime", "bacini")})
    print("pesi:", dict(zip(("fisso", *BANDE), tara(xl, y).round(2))))
    print(pd.DataFrame(tabella).to_string(index=False))


if __name__ == "__main__":
    solo_incertezza() if "--incertezza" in sys.argv else main()
