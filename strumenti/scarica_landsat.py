"""Temperatura superficiale Landsat 8 e 9 sulla laguna e sul mare vicino: un ritaglio per ogni passaggio, dal 2013 a oggi.

Livello 2, Collection 2, dall'archivio pubblico Microsoft Planetary Computer: non serve registrarsi. Si scaricano solo i
ritagli che mancano.

    python scarica_landsat.py                 tutti gli anni
    python scarica_landsat.py 2025 2026       solo questi
"""

import json
import os
import sys
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np

os.environ.update(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
    GDAL_HTTP_CONNECTTIMEOUT="10",
    GDAL_HTTP_TIMEOUT="30",
    GDAL_HTTP_MAX_RETRY="2",
    GDAL_HTTP_RETRY_DELAY="2",
    GDAL_HTTP_USERAGENT="static-map-builder/1.0",
)
import rasterio as rio
from rasterio.windows import from_bounds

LAVORO = (
    Path(__file__).resolve().parent / "_lavoro" / "landsat_largo"
)  # in "landsat" ci sono quelli di prima, piu' piccoli
ELENCO = LAVORO / "archivio.json"
ARCHIVIO = "https://planetarycomputer.microsoft.com/api"
AREA = [12.42, 37.80, 12.49, 37.91]
# UTM 33N, sulla griglia dei pixel Landsat: 372 colonne e 702 righe da 30 metri, senza ricampionare. Da Birgi a oltre Capo
# Lilibeo. Fino alla versione 0.13 era solo il pezzo attorno alla laguna: 306 colonne e 390 righe da (269895, 4199415).
X0, Y1, COLONNE, RIGHE, PASSO = 269895, 4204545, 372, 702, 30
BANDE = {"lwir11": "temperatura", "qa_pixel": "maschera", "qa": "incertezza"}
# Le mappe delle stagioni arrivano piu' in la', fino a Favignana, Levanzo e Trapani: 802 colonne e 1.050 righe, sulla stessa griglia.
# La serie resta sul riquadro di sopra.
MAPPE = LAVORO.with_name("landsat_mappe")
X0_MAPPE, Y1_MAPPE, COLONNE_MAPPE, RIGHE_MAPPE = X0 - 430 * PASSO, Y1 + 348 * PASSO, 802, 1050


def chiedi(indirizzo, corpo=None):
    testate = {"Content-Type": "application/json", "User-Agent": "static-map-builder/1.0"}
    richiesta = urllib.request.Request(indirizzo, data=corpo and json.dumps(corpo).encode(), headers=testate)
    for prova in range(4):
        try:
            return json.loads(urllib.request.urlopen(richiesta, timeout=30).read())
        except OSError:
            if prova == 3:
                raise
            time.sleep(3 * 2**prova)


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


def archivio(anni=None):
    """I passaggi che esistono nell'archivio, per nome."""
    with ThreadPoolExecutor(4) as gruppo:
        elenchi = list(gruppo.map(cerca, anni or range(2013, date.today().year + 1)))
    return {p["id"]: p for elenco in elenchi for p in elenco}


def leggi(indirizzo, mappe=False):
    x0, y1, colonne, righe = (
        (X0_MAPPE, Y1_MAPPE, COLONNE_MAPPE, RIGHE_MAPPE) if mappe else (X0, Y1, COLONNE, RIGHE)
    )
    with rio.open(f"/vsicurl/{indirizzo}") as d:
        assert d.crs.to_epsg() == 32633, d.crs
        finestra = from_bounds(x0, y1 - righe * PASSO, x0 + colonne * PASSO, y1, d.transform)
        assert abs(finestra.col_off % 1) < 1e-6 and abs(finestra.row_off % 1) < 1e-6, finestra
        return d.read(1, window=finestra.round_offsets().round_lengths())


def scarica(passaggio, chiave, mappe=False):
    uscita = (MAPPE if mappe else LAVORO) / f"{passaggio['id']}.npz"
    proprieta = passaggio["properties"]
    for prova in range(3):
        try:
            strati = {
                nome: leggi(f"{passaggio['assets'][banda]['href']}?{chiave}", mappe)
                for banda, nome in BANDE.items()
                if not (mappe and nome == "incertezza")
            }
            break
        except rio.errors.RasterioError as errore:
            if prova == 2:
                print("non si legge", passaggio["id"], type(errore).__name__)
                return False
            time.sleep(2 * (prova + 1))
    provvisorio = uscita.with_suffix(".tmp.npz")
    np.savez_compressed(
        provvisorio, quando=proprieta["datetime"], satellite=proprieta["platform"][-1], **strati
    )
    provvisorio.replace(uscita)
    return True


def prendi(passaggi, mappe=False, tutti=False):
    """Scarica i ritagli che non ci sono ancora: quelli della serie, quelli larghi delle mappe, o con `tutti` gli uni e gli altri insieme.
    Restituisce i nomi di quelli che l'archivio non riesce a dare."""
    mancano = []
    for larghi in (False, True) if tutti else (mappe,):
        cartella = MAPPE if larghi else LAVORO
        cartella.mkdir(parents=True, exist_ok=True)
        mancano += [(p, larghi) for p in passaggi if not (cartella / f"{p['id']}.npz").exists()]
    if not mancano:
        return []
    print(f"passaggi {len(passaggi)}, da scaricare {len(mancano)}", flush=True)
    chiave = chiedi(f"{ARCHIVIO}/sas/v1/token/landsat-c2-l2")["token"]
    with ThreadPoolExecutor(6) as gruppo:
        esiti = list(gruppo.map(lambda m: scarica(m[0], chiave, m[1]), mancano))
    return sorted({p["id"] for (p, _), riuscito in zip(mancano, esiti) if not riuscito})


def esegui(principale):
    """Lancia uno script e chiude subito: dopo aver letto dalla rete, GDAL a volte resta appeso in uscita."""
    codice = 0
    try:
        principale()
    except SystemExit as uscita:
        codice = uscita.code if isinstance(uscita.code, int) else int(bool(uscita.code))
        if isinstance(uscita.code, str):
            print(uscita.code, file=sys.stderr)
    except BaseException:
        traceback.print_exc()
        codice = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(codice)


def main():
    trovati = archivio([int(a) for a in sys.argv[1:]])
    falliti = prendi(list(trovati.values()))
    # L'elenco serve a prepara_temperatura.py per segnare anche i passaggi che non si leggono.
    elenco = {i: [p["properties"]["datetime"], p["properties"]["platform"][-1]] for i, p in trovati.items()}
    if ELENCO.exists():
        elenco = json.loads(ELENCO.read_text(encoding="utf-8")) | elenco
    ELENCO.write_text(json.dumps(elenco), encoding="utf-8")
    print("letti", len(trovati) - len(falliti), "passaggi su", len(trovati))


if __name__ == "__main__":
    esegui(main)
