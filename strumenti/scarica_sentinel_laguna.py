"""Le bande di Sentinel-2 sulla laguna, un ritaglio per ogni giorno limpido (dati Copernicus, archivio pubblico Earth Search).

Servono a prepara_batimetria.py. Una sola tessera, 33STB, copre tutta la laguna, e una sola orbita, la 79, che passa verso
le 10 UTC, vede l'acqua senza il riflesso del sole: cosi' non ci sono giunte da nascondere. Le immagini sono quelle della
Collection 1, con la stessa elaborazione per tutti gli anni. Un ritaglio gia' scaricato non si scarica di nuovo.

    python scarica_sentinel_laguna.py                 tutti gli anni
    python scarica_sentinel_laguna.py 2025 2026       solo questi
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio as rio
from rasterio.windows import from_bounds

LAVORO = Path(__file__).resolve().parent / "_lavoro" / "sentinel_laguna"
AREA = (274200, 4187600, 279200, 4198900)  # UTM 33N: ovest, sud, est, nord
TESSERA, ORBITA = "MGRS-33STB", "_R079_"
PRIMO_ANNO, ULTIMO_ANNO = 2019, 2026
MESI = range(5, 11)  # da maggio a ottobre: sole alto e acqua piu' limpida
NUBI = 5  # per cento, su tutta la tessera
BANDE = ("coastal", "blue", "green", "red", "rededge1", "nir", "swir16", "scl")
os.environ.update(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    GDAL_HTTP_MAX_RETRY="4",
    GDAL_HTTP_USERAGENT="static-map-builder/1.0",
)


def chiedi(corpo):
    richiesta = urllib.request.Request(
        "https://earth-search.aws.element84.com/v1/search",
        data=json.dumps(corpo).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "static-map-builder/1.0"},
    )
    for prova in range(5):
        try:
            return json.loads(urllib.request.urlopen(richiesta, timeout=40).read())
        except (urllib.error.URLError, TimeoutError):
            time.sleep(2 * (prova + 1))
    raise SystemExit("L'archivio Earth Search non risponde: riprovare piu' tardi.")


def cerca(anno):
    """Le immagini di un anno, una per giorno: se un giorno e' doppio vale l'elaborazione piu' recente."""
    corpo = {
        "collections": ["sentinel-2-c1-l2a"],
        "bbox": [12.45, 37.85, 12.46, 37.86],
        "datetime": f"{anno}-{MESI[0]:02d}-01T00:00:00Z/{anno}-{MESI[-1]:02d}-31T23:59:59Z",
        "limit": 100,
        "query": {"eo:cloud_cover": {"lt": NUBI}, "grid:code": {"eq": TESSERA}},
        "fields": {"include": ["properties", "assets"], "exclude": ["geometry"]},
    }
    giorni = {}
    while corpo:
        risposta = chiedi(corpo)
        for f in risposta["features"]:
            p = f["properties"]
            if ORBITA in p["s2:product_uri"]:
                giorno = p["datetime"][:10]
                vecchia = giorni.get(giorno)
                if (
                    not vecchia
                    or p["s2:processing_baseline"] > vecchia["properties"]["s2:processing_baseline"]
                ):
                    giorni[giorno] = f
        corpo = next((v["body"] for v in risposta.get("links", []) if v["rel"] == "next"), None)
    return giorni


def leggi(voce):
    """Riflettanza per 10.000, senza il salto di 1.000 introdotto nel 2022. Zero dove manca il dato."""
    for prova in range(4):
        try:
            with rio.open("/vsicurl/" + voce["href"]) as d:
                valori = d.read(1, window=from_bounds(*AREA, d.transform))
            break
        except rio.errors.RasterioIOError:
            time.sleep(2 * (prova + 1))
    else:
        raise RuntimeError(f"Non riesco a leggere {voce['href']}")
    scala = voce["raster:bands"][0]
    if "offset" not in scala:
        return valori
    salto = round(scala["offset"] / scala["scale"])
    return np.where(valori > 0, valori.astype("i4") + salto, -32768).astype("i2")


def main():
    LAVORO.mkdir(parents=True, exist_ok=True)
    anni = [int(a) for a in sys.argv[1:]] or range(PRIMO_ANNO, ULTIMO_ANNO + 1)
    immagini = {giorno: f for anno in anni for giorno, f in cerca(anno).items()}
    mancano = {g: f for g, f in immagini.items() if not (LAVORO / f"{g}.npz").exists()}

    def scarica(giorno):
        voci = mancano[giorno]["assets"]
        with ThreadPoolExecutor(4) as gruppo:
            bande = dict(zip(BANDE, gruppo.map(leggi, [voci[b] for b in BANDE])))
        np.savez_compressed(LAVORO / f"{giorno}.npz", **bande)

    with ThreadPoolExecutor(5) as gruppo:
        list(gruppo.map(scarica, sorted(mancano)))
    print(f"{len(immagini)} giorni limpidi, {len(mancano)} scaricati adesso")


if __name__ == "__main__":
    main()
