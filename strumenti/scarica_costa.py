"""La riva esterna vista dal satellite, da Birgi a Capo Lilibeo, estate per estate dal 1984: un ritaglio per ogni giorno limpido.

Stesse scene e stesse regole di scarica_riva.py, su un tratto molto piu' lungo. Da Sentinel-2 servono due tessere, cucite
all'altezza di Isola Lunga, e si legge solo la striscia entro un chilometro dalla riva. Con le immagini si scaricano le linee
di costa che ISPRA ha tracciato sulle foto aeree, per controllo, e quella delle carte IGM attorno al 1950. Si scarica solo
quello che manca.

    python scarica_costa.py                 tutti gli anni
    python scarica_costa.py 2025 2026       solo questi
"""

import json
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from affine import Affine

from costa import BOCCHE, LARGA
from scarica_landsat import ARCHIVIO, chiedi, esegui
from scarica_riva import BANDE, CARTE, MESI, PRIMO, RACCOLTE, cerca

import rasterio as rio  # dopo scarica_landsat, che prepara GDAL a leggere dalla rete
from rasterio.features import geometry_mask
from rasterio.windows import Window, from_bounds

LAVORO = Path(__file__).resolve().parent / "_lavoro" / "costa"
AREA = {  # ovest, sud, est, nord in UTM 33N, sulla griglia di ogni satellite
    "landsat": (269895, 4183485, 281055, 4204545),
    "sentinel": (269890, 4183480, 281060, 4204550),
}
CUCITURA = 4195000  # a nord di qui la tessera 33STC, a sud la 33STB
STRISCIA = 1000  # metri dalla riva
FORMA = tuple(
    (AREA["sentinel"][k + 2] - AREA["sentinel"][k]) // 10 for k in (1, 0)
)  # righe e colonne a 10 metri
FOTO = {"ispra_1999": 1999, "ispra_2005": 2005, "ispra_2019": 2019}
IGM = {"igm_1950": "https://sinacloud.isprambiente.it/arcgisina/rest/services/coste/coste/MapServer/30"}
RIQUADRO = "12.375,37.770,12.520,37.965"


def riva_esterna():
    """La linea di costa verso il mare: il bordo del mare, senza il riquadro e senza le chiusure delle due bocche."""
    g = gpd.read_file(LARGA)
    pezzi = [shapely.box(*g.total_bounds).exterior, shapely.MultiLineString(BOCCHE)]
    riquadro, bocche = gpd.GeoSeries(pezzi, crs=4326).to_crs(32633)
    mare = g.to_crs(32633).geometry.iloc[0]
    return shapely.line_merge(mare.boundary.difference(riquadro.buffer(15)).difference(bocche.buffer(3)))


def striscia():
    ovest, _, _, nord = AREA["sentinel"]
    return ~geometry_mask([riva_esterna().buffer(STRISCIA)], FORMA, Affine(10, 0, ovest, 0, -10, nord))


def blocchi(d, serve, passo):
    """Legge solo i blocchi del file che toccano la zona richiesta, sulla griglia comune da `passo` metri."""
    ovest, _, _, nord = AREA["sentinel"]
    ovest, nord, volte = ovest // passo * passo, -(-nord // passo) * passo, passo // 10
    righe, colonne = (n * 10 // passo + (passo == 20) for n in FORMA)
    r0, c0 = round((d.transform.f - nord) / passo), round((ovest - d.transform.c) / passo)
    lato, tela = d.block_shapes[0][0], np.zeros((righe, colonne), d.dtypes[0])
    for i in range(r0 // lato * lato, r0 + righe, lato):
        for j in range(c0 // lato * lato, c0 + colonne, lato):
            su, giu = max(i, r0, 0), min(i + lato, r0 + righe, d.height)
            sin, des = max(j, c0, 0), min(j + lato, c0 + colonne, d.width)
            if su >= giu or sin >= des:
                continue
            pezzo = (slice(su - r0, giu - r0), slice(sin - c0, des - c0))
            if serve[tuple(slice(s.start * volte, s.stop * volte) for s in pezzo)].any():
                tela[pezzo] = d.read(1, window=Window(sin, su, des - sin, giu - su))
    return tela


def apri(scena, banda, chiave):
    d = rio.open(f"/vsicurl/{scena['assets'][banda]['href']}?{chiave}")
    assert d.crs.to_epsg() == 32633, d.crs
    return d


def da_landsat(scena, chiave):
    strati = {}
    for banda, nome in BANDE["landsat"].items():
        with apri(scena, banda, chiave) as d:
            finestra = from_bounds(*AREA["landsat"], d.transform).round_offsets().round_lengths()
            strati[nome] = d.read(1, window=finestra, boundless=True, fill_value=0)
    return strati | {"scena": scena["id"], "zero": 0}


def da_sentinel(coppia, chiave):
    """Le due tessere dello stesso passaggio, nord e sud, cucite."""
    serve, strati = striscia(), {}
    y = AREA["sentinel"][3] - 10 * np.arange(FORMA[0]) - 5
    a_nord = np.repeat((y > CUCITURA)[:, None], FORMA[1], 1)
    for banda, nome in BANDE["sentinel"].items():
        passo, pezzi = 20 if banda == "SCL" else 10, []
        for scena, parte in zip(coppia, (a_nord, ~a_nord)):
            with apri(scena, banda, chiave) as d:
                pezzi.append(blocchi(d, serve & parte, passo))
        cima = -(-AREA["sentinel"][3] // passo) * passo
        sopra = cima - passo * (np.arange(len(pezzi[0])) + 0.5) > CUCITURA
        strati[nome] = np.where(sopra[:, None], *pezzi)
        if passo == 10:
            strati[nome][~serve] = 0
    # Dal gennaio 2022 i numeri di Sentinel-2 partono da mille invece che da zero.
    zeri = [1000 if float(s["properties"].get("s2:processing_baseline", 0)) >= 4 else 0 for s in coppia]
    return strati | {"scena": [s["id"] for s in coppia], "zero": zeri}


def scarica(scena, famiglia, chiave):
    p = (scena if famiglia == "landsat" else scena[1])["properties"]
    uscita = LAVORO / f"{p['datetime'][:10]}_{famiglia}_{p['platform'][-2:].strip('-')}.npz"
    if uscita.exists():
        return True
    for prova in range(4):
        try:
            strati = (da_landsat if famiglia == "landsat" else da_sentinel)(scena, chiave)
            break
        except rio.errors.RasterioError as errore:
            if prova == 3:
                print("non si legge", uscita.stem, type(errore).__name__)
                return False
            time.sleep(2 * (prova + 1))
    provvisorio = uscita.with_suffix(".tmp.npz")
    np.savez_compressed(provvisorio, **strati)
    provvisorio.replace(uscita)
    return True


def coppie(anno):
    """Per ogni giorno scelto sulla tessera sud, la scena dello stesso passaggio sulla tessera nord."""
    corpo = {
        "collections": [RACCOLTE["sentinel"]],
        "intersects": {"type": "Point", "coordinates": [12.47, 37.94]},
        "datetime": f"{anno}-{MESI[0]}T00:00:00Z/{anno}-{MESI[1]}T23:59:59Z",
        "limit": 200,
        "query": {"s2:mgrs_tile": {"eq": "33STC"}},
    }
    trovate = chiedi(f"{ARCHIVIO}/stac/v1/search", corpo)["features"]
    nord = {s["properties"]["datetime"][:10]: s for s in trovate}
    sud = {s["properties"]["datetime"][:10]: s for s in cerca("sentinel", anno)}
    return [(nord[giorno], s) for giorno, s in sud.items() if giorno in nord]


def carte():
    """Le linee di costa tracciate a mano da ISPRA sulle foto aeree, con il tipo di costa, e quella delle carte IGM."""
    for nome, servizio in ({n: CARTE[n] for n in FOTO} | IGM).items():
        uscita, tutte = LAVORO / f"{nome}.json", []
        while not uscita.exists():
            domanda = {
                "where": "1=1",
                "geometry": RIQUADRO,
                "geometryType": "esriGeometryEnvelope",
                "inSR": 4326,
                "outSR": 4326,
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": "*",
                "geometryPrecision": 6,
                "resultOffset": len(tutte),
                "f": "geojson",
            }
            pagina = chiedi(f"{servizio}/query?{urllib.parse.urlencode(domanda)}")
            tutte += pagina["features"]
            altre = pagina.get("exceededTransferLimit") or pagina.get("properties", {}).get(
                "exceededTransferLimit"
            )
            if not altre or not pagina["features"]:
                assert tutte, f"{nome}: nessuna linea"
                uscita.write_text(
                    json.dumps({"type": "FeatureCollection", "features": tutte}), encoding="utf-8"
                )


def main():
    LAVORO.mkdir(parents=True, exist_ok=True)
    carte()
    anni = [int(a) for a in sys.argv[1:]] or range(PRIMO, date.today().year + 1)
    for famiglia, da, trova in (
        ("landsat", PRIMO, lambda a: cerca("landsat", a)),
        ("sentinel", 2016, coppie),
    ):
        with ThreadPoolExecutor(4) as gruppo:
            scene = sum(gruppo.map(trova, [a for a in anni if a >= da]), [])
        if not scene:
            continue
        chiave = chiedi(f"{ARCHIVIO}/sas/v1/token/{RACCOLTE[famiglia]}")["token"]
        with ThreadPoolExecutor(8 if famiglia == "landsat" else 6) as gruppo:
            esiti = list(gruppo.map(lambda s: scarica(s, famiglia, chiave), scene))
        print(famiglia, f"{min(anni)}-{max(anni)}:", sum(esiti), "immagini su", len(scene), flush=True)


if __name__ == "__main__":
    esegui(main)
