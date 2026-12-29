"""L'acqua dopo il vento forte: immagini di Sentinel-2 a colori reali, una per vento, e un giorno limpido per confronto.

I giorni sono scritti in burrasche.csv, con il nome esatto dell'immagine nell'archivio pubblico Earth Search. Tutte hanno la
stessa scala di colori, quindi si confrontano a occhio: una differenza fra due immagini e' una differenza nell'acqua. Non e'
una misura di torbidita'.

Si disegna solo l'acqua, con una scala pensata per lei: con quella che serve per la terra la laguna sembra scura anche quando il
fondo si vede. Di ogni punto si toglie la luce riflessa dalla superficie, letta nella B11 (1.610 nm) e mediata li' attorno: dove
l'acqua e' increspata ce n'e' di piu' che al riparo. Ai bordi l'immagine sfuma, per non lasciare un gradino sullo sfondo.

Sentinel-2 e' diviso in tessere: la laguna sta tutta nella 33STB, ma poco sopra la Bocca Nord comincia la 33STC. Si prendono
tutte e due, dello stesso passaggio, e si mescolano nella striscia in comune.

Il giorno limpido e' quello in cui il fondo si legge meglio fra i 112 giorni sereni di quell'orbita dal 2019 al 2026.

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
from affine import Affine
from PIL import Image
from scipy.ndimage import binary_opening, distance_transform_edt, gaussian_filter

from scarica_landsat import esegui  # imposta GDAL per leggere dalla rete
import rasterio as rio
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds

import raster_web
from prepara_temperatura import confini, confini_fuori

QUI = Path(__file__).resolve().parent
USCITA = QUI.parent / "dati" / "burrasche"
AREA = (269900, 4183480, 281060, 4204540)  # UTM 33N: ovest, sud, est, nord. Quella delle mappe di temperatura
CUCITURA = (4197000, 4199600)  # nord: sotto vale la tessera 33STB, sopra la 33STC, in mezzo si mescolano
PASSO = 10
FORMA = (AREA[3] - AREA[1]) // PASSO, (AREA[2] - AREA[0]) // PASSO
BANDE = {"red": 0.080, "green": 0.095, "blue": 0.095}  # riflettanza che diventa bianco
GAMMA = 0.62
SFUMA = 60  # pixel
ATTORNO = 15  # pixel: raggio della media con cui si legge il riflesso
VENTI = "tramontana grecale levante scirocco ostro libeccio ponente maestrale".split()


def giorni():
    with open(QUI / "burrasche.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def chiedi(indirizzo):
    richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "static-map-builder/1.0"})
    return urllib.request.urlopen(richiesta, timeout=60).read()


def tessera(scena, banda):
    """La riflettanza di una tessera sulla nostra griglia; dove la tessera non arriva non c'e' niente."""
    voce, p = scena["assets"][banda], scena["properties"]
    with rio.open("/vsicurl/" + voce["href"]) as d:
        ovest, sud, est, nord = AREA
        alto, basso = min(nord, d.bounds.top), max(sud, d.bounds.bottom)
        righe = slice(round((nord - alto) / PASSO), round((nord - basso) / PASSO))
        v = np.zeros(FORMA, "f4")
        v[righe] = d.read(
            1,
            window=from_bounds(ovest, basso, est, alto, d.transform),
            out_shape=(righe.stop - righe.start, FORMA[1]),
            resampling=Resampling.nearest,
        )
    # Dal 2022 i valori hanno un salto di 1.000: la collezione normale lo ha gia' tolto, la Collection 1 lo dichiara.
    salto = voce.get("raster:bands", [{}])[0].get("offset", 0) if "c1" in scena["collection"] else 0
    if (
        "c1" not in scena["collection"]
        and p["s2:processing_baseline"] >= "04.00"
        and not p["earthsearch:boa_offset_applied"]
    ):
        salto = -0.1
    return np.where(v > 0, v * 1e-4 + salto, np.nan)


def riflettanza(scene, banda):
    """Le due tessere, unite."""
    sotto, sopra = (tessera(s, banda) for s in scene)
    y = AREA[3] - PASSO * (np.arange(FORMA[0]) + 0.5)
    peso = np.clip((y - CUCITURA[0]) / (CUCITURA[1] - CUCITURA[0]), 0, 1)[:, None]
    unite = (1 - peso) * sotto + peso * sopra
    return np.where(np.isfinite(unite), unite, np.where(np.isfinite(sotto), sotto, sopra))


def acqua():
    """La laguna e il mare, con il bordo appena sfumato."""
    forme, mare = confini()
    tutta = forme["laguna"].buffer(5).union(confini_fuori(mare)[1].buffer(5))
    griglia = Affine(PASSO, 0, AREA[0], 0, -PASSO, AREA[3])
    return gaussian_filter(geometry_mask([tutta], FORMA, griglia, invert=True).astype("f4"), 0.7)


def immagine(g, bagnata):
    """Colori reali, uguali per tutti i giorni; trasparente sulla terra, dove il satellite non e' passato e lungo i bordi."""
    base = "https://earth-search.aws.element84.com/v1/collections"
    nomi = g["scena"], g["scena"].replace("33STB", "33STC")
    scene = [json.loads(chiedi(f"{base}/{g['collezione']}/items/{nome}")) for nome in nomi]
    assert len({s["properties"]["s2:datatake_id"] for s in scene}) == 1, f"{g['id']}: due passaggi diversi"
    infrarosso = riflettanza(scene, "swir16")
    buono = np.isfinite(infrarosso) & (bagnata > 0.99) & (infrarosso < 0.1)  # niente terra, niente nuvole
    peso = gaussian_filter(buono.astype("f4"), ATTORNO)
    riflesso = gaussian_filter(np.where(buono, infrarosso, 0).astype("f4"), ATTORNO) / np.maximum(peso, 1e-4)
    colori = np.stack([(riflettanza(scene, b) - riflesso) / bianco for b, bianco in BANDE.items()], -1)
    # Un punto senza dato in mezzo all'acqua non e' il bordo dell'immagine: contano solo i vuoti larghi.
    vista = ~binary_opening(~np.isfinite(colori).all(-1), iterations=3)
    t = np.clip(distance_transform_edt(np.pad(vista, 1))[1:-1, 1:-1] / SFUMA, 0, 1)
    pieni = np.clip(np.nan_to_num(colori), 0, 1) ** GAMMA
    rgba = np.dstack([pieni, vista * bagnata * t * t * (3 - 2 * t)])
    f = USCITA / f"{g['id']}.webp"
    Image.fromarray((rgba * 255).round().astype("u1")).save(f, quality=80, method=6)
    return f"{g['id']}: {scene[0]['properties']['datetime'][:16]} UTC, vista {vista.mean():.0%}, {f.stat().st_size / 1e3:.0f} kB"


def vento(g):
    """La media piu' alta di sei ore nei tre giorni prima, da dove, e quante ore prima del passaggio."""
    quando = pd.Timestamp(g["giorno"]) + pd.Timedelta(hours=10)
    righe = []
    for anno in {quando.year, (quando - pd.Timedelta(days=3)).year}:
        testo = chiedi(f"https://noaa-global-hourly-pds.s3.amazonaws.com/{anno}/16429099999.csv")
        righe.append(
            pd.read_csv(io.BytesIO(testo), usecols=["DATE", "WND"], parse_dates=["DATE"], low_memory=False)
        )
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
            bagnata = acqua()
            print("\n".join(gruppo.map(lambda g: immagine(g, bagnata), giorni())))


if __name__ == "__main__":
    esegui(main)
