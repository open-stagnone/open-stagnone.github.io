"""I passaggi di ECOSTRESS per le mappe del pomeriggio e della notte, dalla laguna a Favignana, Levanzo e Trapani (NASA LP DAAC).

I passaggi sono scritti in orbite_ecostress.csv: luglio e agosto dal 2023 al 2026, gia' scelti per ora e copertura. Di ognuno si
leggono temperatura, nubi, qualita' e acqua nelle due tessere che coprono l'area, 33STB e, a nord di 4.200.000, 33STC. Serve un
account gratuito NASA Earthdata, con nome e password nel file .netrc della propria cartella utente. Quello che c'e' gia' non si
scarica di nuovo.

Oltre a requisiti.txt serve requests.

    python scarica_ecostress.py
"""

import csv
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests
from rasterio.io import MemoryFile
from rasterio.windows import Window, from_bounds

from scarica_landsat import esegui

QUI = Path(__file__).resolve().parent
LAVORO = QUI / "_lavoro" / "ecostress_mappe"
ORBITE = QUI / "orbite_ecostress.csv"
CASA = "https://data.lpdaac.earthdatacloud.nasa.gov/lp-prod-protected/ECO_L2T_LSTE.002/"
CATALOGO = "https://cmr.earthdata.nasa.gov/search/granules.json"
AREA = (256800, 4183300, 281300, 4215200)  # UTM 33N: ovest, sud, est, nord
TESSERE = ("33STB", "33STC")
STRATI = {"LST": 0, "cloud": 255, "QC": 255, "water": 255}  # e che cosa scrivere dove il dato manca
_filo = threading.local()


def sessione():
    if not hasattr(_filo, "s"):
        _filo.s = requests.Session()
        _filo.s.headers["User-Agent"] = "static-map-builder/1.0"
    return _filo.s


def chiedi(indirizzo, **altro):
    for prova in range(5):
        try:
            r = sessione().get(indirizzo, timeout=(12, 60), **altro)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if prova == 4:
                raise
            time.sleep(2**prova)


def nome_esatto(scena, tessera):
    """La stessa scena in un'altra tessera puo' avere un'altra versione: il nome vero lo dice il catalogo."""
    testa, resto = scena.split("_33STB_")
    domanda = {
        "short_name": "ECO_L2T_LSTE",
        "version": "002",
        "readable_granule_name[]": f"{testa}_{tessera}_{resto[:15]}_*",
        "options[readable_granule_name][pattern]": "true",
    }
    voci = chiedi(CATALOGO, params=domanda).json()["feed"]["entry"]
    return max((v["title"] for v in voci), default=None)


def ritaglio(nome, strato, vuoto):
    """Un pezzo di una tessera, con la sua posizione. Vuoto se la tessera non tocca l'area."""
    r = chiedi(f"{CASA}{nome}/{nome}_{strato}.tif")
    with MemoryFile(r.content) as m, m.open() as d:
        f = from_bounds(*AREA, d.transform).round_offsets().round_lengths()
        f = f.intersection(Window(0, 0, d.width, d.height))
        valori = d.read(1, window=f, boundless=True, fill_value=vuoto)
        return valori, np.array(d.window_transform(f))[:6], d.crs.to_epsg(), d.scales[0], d.offsets[0]


def scarica(scena):
    file = LAVORO / f"{scena}.npz"
    if file.exists():
        return f"{scena}: gia' presente"
    contenuto, viste = {}, []
    for tessera in TESSERE:
        nome = scena if tessera == "33STB" else nome_esatto(scena, tessera)
        if not nome:
            continue
        for strato, vuoto in STRATI.items():
            valori, dove, epsg, scala, zero = ritaglio(nome, strato, vuoto)
            contenuto[f"{tessera}_{strato}"] = valori
            if strato == "LST":
                contenuto[f"{tessera}_dove"], contenuto["epsg"] = dove, epsg
                contenuto["scala"], contenuto["zero"] = scala, zero
        viste.append(tessera)
    provvisorio = file.with_suffix(".tmp.npz")
    np.savez_compressed(provvisorio, tessere=viste, **contenuto)
    provvisorio.replace(file)
    return f"{scena}: {' e '.join(viste)}"


def orbite(fascia=None):
    with open(ORBITE, encoding="utf-8") as f:
        return [r["scena"] for r in csv.DictReader(f) if fascia in (None, r["fascia"])]


def main():
    LAVORO.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(6) as gruppo:
        for esito in gruppo.map(scarica, orbite()):
            print(esito, flush=True)


if __name__ == "__main__":
    esegui(main)
