"""Rosso, verde e blu dell'estate 2026 da Sentinel-2 (dati Copernicus liberi, archivio pubblico Earth Search).

Servono due orbite. Quella delle 10:00 vede l'acqua senza riflessi del sole ma non arriva alle Egadi; quella delle
10:10 copre tutto, con il riflesso. Per ognuna si salva la mediana dei passaggi limpidi: le unisce prepara_sfondo.py.
"""

import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio as rio
from rasterio.windows import from_bounds

LAVORO = Path(__file__).resolve().parent / "_lavoro"
AREA = (261000, 4176000, 293000, 4210000)  # UTM 33N
CELLE = ((AREA[3] - AREA[1]) // 10, (AREA[2] - AREA[0]) // 10)
BANDE = ("red", "green", "blue")
GIORNI = {
    "10:00": ("08-01", "08-04", "08-09", "08-11", "08-14", "08-24", "08-31", "09-08"),
    "10:10": ("08-04", "08-07", "08-12", "08-14", "08-17", "09-01", "09-06"),
}
os.environ.update(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    GDAL_HTTP_MAX_RETRY="4",
    GDAL_HTTP_USERAGENT="static-map-builder/1.0",
)


def cerca():
    domanda = {
        "collections": ["sentinel-2-l2a"],
        "bbox": [12.40, 37.80, 12.52, 37.93],
        "datetime": "2026-08-01T00:00:00Z/2026-09-30T23:59:59Z",
        "limit": 200,
        "query": {"eo:cloud_cover": {"lt": 12}},
    }
    richiesta = urllib.request.Request(
        "https://earth-search.aws.element84.com/v1/search",
        data=json.dumps(domanda).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "static-map-builder/1.0"},
    )
    return json.loads(urllib.request.urlopen(richiesta, timeout=50).read())["features"]


def leggi(indirizzo):
    for prova in range(4):
        try:
            with rio.open("/vsicurl/" + indirizzo) as d:
                finestra = from_bounds(*AREA, d.transform)
                return d.read(1, window=finestra, boundless=True, fill_value=0, out_shape=CELLE)
        except rio.errors.RasterioIOError:
            time.sleep(2 * (prova + 1))
    raise RuntimeError(f"Non riesco a leggere {indirizzo}")


def mediana(immagini, ora):
    giorni = GIORNI[ora]
    pila = np.zeros((len(giorni), 3, *CELLE), "u2")

    def riempi(lavoro):
        immagine, banda = lavoro
        valori = leggi(immagine["assets"][BANDE[banda]]["href"])
        dove = valori > 0
        pila[giorni.index(immagine["properties"]["datetime"][5:10]), banda][dove] = valori[dove]

    scelte = [
        f
        for f in immagini
        if f["properties"]["datetime"][11:16] == ora
        and f["properties"]["datetime"][5:10] in giorni
        and f["properties"]["grid:code"] in ("MGRS-33STB", "MGRS-33STC")
    ]
    with ThreadPoolExecutor(6) as gruppo:
        list(gruppo.map(riempi, [(f, b) for f in scelte for b in range(3)]))
    esito = np.zeros((3, *CELLE), "f4")
    for r in range(0, CELLE[0], 200):
        fetta = pila[:, :, r : r + 200].astype("f4")
        fetta[fetta == 0] = np.nan
        esito[:, r : r + 200] = np.nanmedian(fetta, axis=0)
    return esito


def main():
    immagini = cerca()
    for ora in GIORNI:
        esito = mediana(immagini, ora)
        np.save(LAVORO / f"sentinel_{ora.replace(':', '')}.npy", esito)
        print(ora, "celle senza dato:", round(float(np.isnan(esito[0]).mean()), 3))


if __name__ == "__main__":
    main()
