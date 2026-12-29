"""La laguna dopo una burrasca: immagini di Sentinel-2 a colori reali, una per vento, e un giorno limpido per confronto.

I giorni sono scritti in burrasche.csv, con il nome esatto dell'immagine nell'archivio pubblico Earth Search. Tutte hanno la
stessa scala di colori, quindi si confrontano a occhio: una differenza fra due immagini e' una differenza nell'acqua. Non e'
una misura di torbidita'. Ai bordi l'immagine sfuma, per non lasciare un gradino sullo sfondo.

Il vento e' quello misurato all'aeroporto di Birgi (NOAA, Integrated Surface Database): la media piu' alta di sei ore nei tre
giorni prima del passaggio, e da dove soffiava in quelle ore.

    python prepara_burrasche.py            rifa' le immagini in dati/burrasche
    python prepara_burrasche.py vento      ricalcola il vento e lo confronta con quello scritto in burrasche.csv
"""

import csv
import io
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from scipy.ndimage import distance_transform_edt

from scarica_landsat import esegui  # imposta GDAL per leggere dalla rete
import rasterio as rio
from rasterio.windows import from_bounds

import raster_web

QUI = Path(__file__).resolve().parent
USCITA = QUI.parent / "dati" / "burrasche"
AREA = (273400, 4187600, 280000, 4199200)  # UTM 33N: ovest, sud, est, nord
PASSO = 10
BANDE = {"red": 0.15, "green": 0.16, "blue": 0.15}  # riflettanza che diventa bianco
GAMMA = 0.72
SFUMA = 40  # pixel
VENTI = "tramontana grecale levante scirocco ostro libeccio ponente maestrale".split()


def giorni():
    with open(QUI / "burrasche.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def chiedi(indirizzo):
    richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "static-map-builder/1.0"})
    return urllib.request.urlopen(richiesta, timeout=60).read()


def riflettanza(scena, banda):
    voce, p = scena["assets"][banda], scena["properties"]
    with rio.open("/vsicurl/" + voce["href"]) as d:
        v = d.read(1, window=from_bounds(*AREA, d.transform)).astype("f4")
    # Dal 2022 i valori hanno un salto di 1.000: la collezione normale lo ha gia' tolto, la Collection 1 lo dichiara.
    salto = voce.get("raster:bands", [{}])[0].get("offset", 0) if "c1" in scena["collection"] else 0
    if "c1" not in scena["collection"] and p["s2:processing_baseline"] >= "04.00" and not p["earthsearch:boa_offset_applied"]:
        salto = -0.1
    return np.where(v > 0, v * 1e-4 + salto, np.nan)


def immagine(g):
    """Colori reali, uguali per tutti i giorni; trasparente dove il satellite non e' passato e lungo i bordi."""
    base = "https://earth-search.aws.element84.com/v1/collections"
    scena = json.loads(chiedi(f"{base}/{g['collezione']}/items/{g['scena']}"))
    colori = np.stack([riflettanza(scena, b) / bianco for b, bianco in BANDE.items()], -1)
    vista = np.isfinite(colori).all(-1)
    t = np.clip(distance_transform_edt(np.pad(vista, 1))[1:-1, 1:-1] / SFUMA, 0, 1)
    pieni = np.clip(np.nan_to_num(colori), 0, 1) ** GAMMA
    rgba = np.dstack([pieni, vista * t * t * (3 - 2 * t)])
    f = USCITA / f"{g['id']}.webp"
    Image.fromarray((rgba * 255).round().astype("u1")).save(f, quality=84, method=6)
    return f"{g['id']}: {scena['properties']['datetime'][:16]} UTC, vista {vista.mean():.0%}, {f.stat().st_size / 1e3:.0f} kB"


def vento(g):
    """La media piu' alta di sei ore nei tre giorni prima, da dove, e quante ore prima del passaggio."""
    quando = pd.Timestamp(g["giorno"]) + pd.Timedelta(hours=10)
    righe = []
    for anno in {quando.year, (quando - pd.Timedelta(days=3)).year}:
        testo = chiedi(f"https://noaa-global-hourly-pds.s3.amazonaws.com/{anno}/16429099999.csv")
        righe.append(pd.read_csv(io.BytesIO(testo), usecols=["DATE", "WND"], parse_dates=["DATE"], low_memory=False))
    d = pd.concat(righe).set_index("DATE").sort_index()
    w = d.WND.str.split(",", expand=True)
    forza, da = pd.to_numeric(w[3]) / 10, np.deg2rad(pd.to_numeric(w[0]).replace(999, np.nan))
    v = pd.DataFrame({"ms": forza.where(forza < 90), "u": forza * np.sin(da), "v": forza * np.cos(da)})
    v = v.resample("1h").mean().loc[quando - pd.Timedelta(hours=71) : quando]
    sei = v.ms.rolling(6).mean()
    ore = v.loc[sei.idxmax() - pd.Timedelta(hours=5) : sei.idxmax()]
    gradi = np.degrees(np.arctan2(ore.u.mean(), ore.v.mean())) % 360
    return sei.max(), VENTI[int((gradi + 22.5) // 45) % 8], (quando - sei.idxmax()) // pd.Timedelta(hours=1)


def angoli():
    return raster_web.angoli(AREA[0], AREA[3], AREA[2] - AREA[0], AREA[3] - AREA[1])


def main():
    USCITA.mkdir(exist_ok=True)
    with ThreadPoolExecutor(6) as gruppo:
        if sys.argv[1:] == ["vento"]:
            for g, (forza, da, prima) in zip(giorni(), gruppo.map(vento, giorni())):
                scritto = f"scritto {g['vento_ms']} {g['da']}"
                print(f"{g['giorno']} {g['id']}: {forza:.1f} m/s da {da}, {prima} ore prima; {scritto}")
        else:
            print("\n".join(gruppo.map(immagine, giorni())))


if __name__ == "__main__":
    esegui(main)
