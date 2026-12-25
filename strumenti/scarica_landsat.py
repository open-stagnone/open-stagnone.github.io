"""Temperatura superficiale Landsat 8 e 9 sulla laguna: un ritaglio per ogni passaggio, dal 2013 a oggi.

Livello 2, Collection 2, dall'archivio pubblico Microsoft Planetary Computer: non serve registrarsi. Si scaricano solo i
passaggi che mancano, quindi per aggiornare la serie basta rilanciarlo.

    python scarica_landsat.py                 tutti gli anni
    python scarica_landsat.py 2025 2026       solo questi
"""

import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np

os.environ.update(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
    GDAL_HTTP_MAX_RETRY="3",
    GDAL_HTTP_TIMEOUT="40",
    GDAL_HTTP_USERAGENT="static-map-builder/1.0",
)
import rasterio as rio
from rasterio.windows import from_bounds

LAVORO = Path(__file__).resolve().parent / "_lavoro" / "landsat"
ARCHIVIO = "https://planetarycomputer.microsoft.com/api"
AREA = [12.42, 37.80, 12.49, 37.91]
# UTM 33N, sulla griglia dei pixel Landsat: 306 colonne e 390 righe da 30 metri, senza ricampionare.
X0, Y1, COLONNE, RIGHE, PASSO = 269895, 4199415, 306, 390, 30
BANDE = {"lwir11": "temperatura", "qa_pixel": "maschera", "qa": "incertezza"}


def chiedi(indirizzo, corpo=None):
    testate = {"Content-Type": "application/json", "User-Agent": "static-map-builder/1.0"}
    richiesta = urllib.request.Request(indirizzo, data=corpo and json.dumps(corpo).encode(), headers=testate)
    for prova in range(3):
        try:
            return json.loads(urllib.request.urlopen(richiesta, timeout=40).read())
        except OSError:
            if prova == 2:
                raise
            time.sleep(2**prova)


def cerca(anno):
    """Tutti i passaggi dell'anno con la traccia 190/034, l'unica che copre sempre la laguna."""
    corpo = {
        "collections": ["landsat-c2-l2"],
        "bbox": AREA,
        "datetime": f"{anno}-01-01T00:00:00Z/{anno}-12-31T23:59:59Z",
        "limit": 200,
        "query": {
            "platform": {"in": ["landsat-8", "landsat-9"]},
            "landsat:wrs_path": {"eq": "190"},
            "landsat:collection_category": {"eq": "T1"},
        },
    }
    risposta = chiedi(f"{ARCHIVIO}/stac/v1/search", corpo)
    assert len(risposta["features"]) < 200, "Servono altre pagine di risultati"
    return risposta["features"]


def leggi(indirizzo):
    with rio.open(f"/vsicurl/{indirizzo}") as d:
        assert d.crs.to_epsg() == 32633, d.crs
        finestra = from_bounds(X0, Y1 - RIGHE * PASSO, X0 + COLONNE * PASSO, Y1, d.transform)
        assert abs(finestra.col_off % 1) < 1e-6 and abs(finestra.row_off % 1) < 1e-6, finestra
        return d.read(1, window=finestra.round_offsets().round_lengths())


def scarica(passaggio, chiave):
    uscita = LAVORO / f"{passaggio['id']}.npz"
    proprieta = passaggio["properties"]
    for prova in range(3):
        try:
            strati = {
                nome: leggi(f"{passaggio['assets'][banda]['href']}?{chiave}") for banda, nome in BANDE.items()
            }
            break
        except rio.errors.RasterioError as errore:
            if prova == 2:
                print("non riuscito", passaggio["id"], type(errore).__name__)
                return False
            time.sleep(2 * (prova + 1))
    provvisorio = uscita.with_suffix(".tmp.npz")
    np.savez_compressed(
        provvisorio, quando=proprieta["datetime"], satellite=proprieta["platform"][-1], **strati
    )
    provvisorio.replace(uscita)
    return True


def main():
    LAVORO.mkdir(parents=True, exist_ok=True)
    anni = [int(a) for a in sys.argv[1:]] or range(2013, date.today().year + 1)
    with ThreadPoolExecutor(4) as gruppo:
        passaggi = [p for elenco in gruppo.map(cerca, anni) for p in elenco]
    mancano = [p for p in passaggi if not (LAVORO / f"{p['id']}.npz").exists()]
    print(f"passaggi {len(passaggi)}, da scaricare {len(mancano)}", flush=True)
    if mancano:
        chiave = chiedi(f"{ARCHIVIO}/sas/v1/token/landsat-c2-l2")["token"]
        with ThreadPoolExecutor(6) as gruppo:
            esiti = list(gruppo.map(lambda p: scarica(p, chiave), mancano))
        print("scaricati", sum(esiti), "su", len(mancano))


if __name__ == "__main__":
    main()
