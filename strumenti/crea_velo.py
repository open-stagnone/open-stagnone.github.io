"""Il velo che fa risaltare la laguna: un'ombra blu-verde, nulla dentro la riserva e sempre piu' fitta allontanandosi.

Sta sopra il satellite e sotto gli strati, cosi' campagna e mare aperto restano leggibili ma non rubano l'attenzione.
"""

import math
from pathlib import Path

import geopandas as gpd
import numpy as np
from affine import Affine
from PIL import Image
from rasterio.features import rasterize
from scipy.ndimage import distance_transform_edt, gaussian_filter
from shapely.ops import unary_union

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
AREA = (11.70, 37.30, 13.25, 38.45)  # piu' larga di quanto la mappa possa mostrare
LATO = 1200
COLORE = (6, 28, 35)
MASSIMO = 0.62


def mercatore(lon, lat):
    raggio = 6378137
    return math.radians(lon) * raggio, math.asinh(math.tan(math.radians(lat))) * raggio


def main():
    x0, y0 = mercatore(*AREA[:2])
    x1, y1 = mercatore(*AREA[2:])
    passo = (x1 - x0) / LATO
    forma = (round((y1 - y0) / passo), LATO)
    cuore = [
        gpd.read_file(DATI / f"{nome}.geojson").to_crs(3857).geometry.make_valid().union_all()
        for nome in ("riserva", "saline", "isole")
    ]
    griglia = Affine(passo, 0, x0, 0, -passo, y1)
    dentro = rasterize([unary_union(cuore).buffer(150)], out_shape=forma, transform=griglia).astype(bool)
    chilometri = distance_transform_edt(~dentro) * passo * math.cos(math.radians(37.86)) / 1000
    alfa = 1 - np.exp(-((chilometri / 2.3) ** 1.25))
    alfa = gaussian_filter(alfa, 2.2) * MASSIMO
    immagine = np.zeros((*forma, 4), "u1")
    immagine[..., :3] = COLORE
    immagine[..., 3] = (alfa * 255).round()
    f = DATI / "sfondo" / "velo.webp"
    Image.fromarray(immagine, "RGBA").save(f, quality=90, method=6, exact=True)
    print("velo", immagine.shape, round(f.stat().st_size / 1e3), "kB")


if __name__ == "__main__":
    main()
