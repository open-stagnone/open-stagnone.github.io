"""Quello che serve alla profondita' del mare fuori dalla laguna, da Capo Lilibeo a Trapani, con Favignana e Levanzo.

Le immagini scaricate per la laguna qui non bastano: la loro orbita, la 79, si ferma davanti a Isola Lunga. Serve la 122, che
vede tutto il mare ma con piu' riflesso del sole. Per questo si cercano anche marzo, aprile, novembre e dicembre, quando il
sole e' piu' basso. Le tessere sono due, cucite lungo la linea nord 4.200.000.

Il laser e' lo stesso di scarica_icesat.py, su un'area piu' grande: serve l'account NASA Earthdata descritto li'.

I rilievi vengono da EMODnet Bathymetry, il fondale europeo del 2024 (celle di circa 100 metri, CC BY 4.0), insieme all'elenco di
quale rilievo sta sotto ogni cella: servono solo quelle misurate davvero, non i ripieghi.

Quello che c'e' gia' non si scarica di nuovo.

    python scarica_batimetria_mare.py
"""

import time
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from pathlib import Path

import h5py
import numpy as np
import rasterio as rio
from pyproj import Transformer
from rasterio.windows import from_bounds

import scarica_icesat as laser
import scarica_sentinel_laguna as sentinel
from scarica_landsat import esegui

LAVORO = Path(__file__).resolve().parent / "_lavoro" / "batimetria_egadi"
AREA = (
    256980,
    4183440,
    281100,
    4215000,
)  # UTM 33N: ovest, sud, est, nord. Fino alla 0.16 arrivava solo a Birgi
TAGLIO = 4200000
PEZZI = {"MGRS-33STC": (AREA[0], TAGLIO, AREA[2], AREA[3]), "MGRS-33STB": (AREA[0], AREA[1], AREA[2], TAGLIO)}

# Valgono anche nei processi figli, che rileggono questo file.
_gradi = Transformer.from_crs(32633, 4326, always_xy=True)
_lon, _lat = _gradi.transform([AREA[0], AREA[0], AREA[2], AREA[2]], [AREA[1], AREA[3], AREA[1], AREA[3]])
laser.OVEST, laser.EST, laser.SUD, laser.NORD = min(_lon), max(_lon), min(_lat), max(_lat)
laser.INTORNO = 90000  # punti: qui la striscia e' lunga 31 chilometri
sentinel.ORBITA, sentinel.MESI = "_R122_", range(3, 13)

EMODNET = "https://ows.emodnet-bathymetry.eu/"


def passaggio(nome, indirizzo):
    """Il pezzo di un passaggio del laser che cade nell'area."""
    righe = []
    with h5py.File(laser.Remoto(indirizzo), "r") as d:
        for k, fascio in enumerate(laser.FASCI):
            if fascio not in d or "lat_ph" not in d[fascio] or not len(d[fascio]["lat_ph"]):
                continue
            g = d[fascio]
            a, b = laser.striscia(g["lat_ph"])
            if b - a < 10:
                continue
            lon = g["lon_ph"][a:b]
            dentro = np.flatnonzero((lon > laser.OVEST) & (lon < laser.EST))
            if len(dentro) < 10:
                continue
            a, b = a + dentro[0], a + dentro[-1] + 1
            pezzo = {breve: g[campo][a:b] for campo, breve in laser.CAMPI.items()}
            righe.append(pezzo | {"fascio": np.full(b - a, k, "i1")})
    unite = {c: np.concatenate([r[c] for r in righe]) for c in righe[0]} if righe else {}
    provvisorio = LAVORO / "icesat" / f"{nome}.tmp.npz"
    np.savez_compressed(provvisorio, **unite)
    provvisorio.replace(LAVORO / "icesat" / f"{nome}.npz")
    return nome


def leggi(voce, riquadro):
    """Riflettanza per 10.000, senza il salto di 1.000 introdotto nel 2022. Un valore molto basso dove manca il dato."""
    for prova in range(5):
        try:
            with rio.open("/vsicurl/" + voce["href"]) as d:
                valori = d.read(1, window=from_bounds(*riquadro, d.transform))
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


def giorno(quando, tessere):
    lavori = [(b, t) for b in sentinel.BANDE for t in PEZZI]
    with ThreadPoolExecutor(6) as gruppo:
        pezzi = list(gruppo.map(lambda v: leggi(tessere[v[1]]["assets"][v[0]], PEZZI[v[1]]), lavori))
    bande = {b: np.concatenate(pezzi[2 * k : 2 * k + 2]) for k, b in enumerate(sentinel.BANDE)}
    provvisorio = LAVORO / "sentinel" / f"{quando}.tmp.npz"
    np.savez_compressed(provvisorio, **bande)
    provvisorio.replace(LAVORO / "sentinel" / f"{quando}.npz")
    return quando


def immagini():
    """I giorni limpidi in cui ci sono tutte e due le tessere."""
    trovati = {}
    for tessera in PEZZI:
        sentinel.TESSERA = tessera
        for anno in range(sentinel.PRIMO_ANNO, sentinel.ULTIMO_ANNO + 1):
            for quando, voce in sentinel.cerca(anno).items():
                trovati.setdefault(quando, {})[tessera] = voce
    return {q: t for q, t in sorted(trovati.items()) if len(t) == len(PEZZI)}


def rilievi():
    """Il fondale EMODnet e i poligoni che dicono da quale rilievo viene ogni cella."""
    ovest, sud, est, nord = laser.OVEST - 0.03, laser.SUD - 0.03, laser.EST + 0.03, laser.NORD + 0.03
    fondale = [("service", "WCS"), ("version", "2.0.1"), ("request", "GetCoverage"), ("format", "image/tiff")]
    fondale += [
        ("coverageId", "emodnet__mean"),
        ("subset", f"Lat({sud},{nord})"),
        ("subset", f"Long({ovest},{est})"),
    ]
    fonti = [
        ("service", "WFS"),
        ("version", "2.0.0"),
        ("request", "GetFeature"),
        ("outputFormat", "application/json"),
    ]
    fonti += [("typeNames", "emodnet:source_references"), ("bbox", f"{ovest},{sud},{est},{nord},EPSG:4326")]
    for nome, servizio, domanda in (("emodnet.tif", "wcs", fondale), ("emodnet_fonti.geojson", "wfs", fonti)):
        if not (LAVORO / nome).exists():
            indirizzo = f"{EMODNET}{servizio}?{urllib.parse.urlencode(domanda)}"
            richiesta = urllib.request.Request(indirizzo, headers=laser.AGENTE)
            contenuto = urllib.request.urlopen(richiesta, timeout=120).read()
            assert b"ExceptionReport" not in contenuto[:500], contenuto[:500]
            (LAVORO / nome).write_bytes(contenuto)
            print(nome, round(len(contenuto) / 1e3), "kB", flush=True)


def main():
    for nome in ("icesat", "sentinel"):
        (LAVORO / nome).mkdir(parents=True, exist_ok=True)
    rilievi()
    passaggi = {n: i for n, i in laser.cerca().items() if not (LAVORO / "icesat" / f"{n}.npz").exists()}
    print(f"passaggi del laser da scaricare: {len(passaggi)}", flush=True)
    with ProcessPoolExecutor(8) as gruppo:
        for fatto in as_completed([gruppo.submit(passaggio, n, i) for n, i in passaggi.items()]):
            print(fatto.result(), flush=True)
    giorni = {q: t for q, t in immagini().items() if not (LAVORO / "sentinel" / f"{q}.npz").exists()}
    print(f"giorni di Sentinel-2 da scaricare: {len(giorni)}", flush=True)
    with ThreadPoolExecutor(5) as gruppo:
        for fatto in as_completed([gruppo.submit(giorno, q, t) for q, t in giorni.items()]):
            print(fatto.result(), flush=True)


if __name__ == "__main__":
    esegui(main)
