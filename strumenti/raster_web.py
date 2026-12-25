"""Da griglia UTM 33N a immagine per la mappa, valori interrogabili e GeoTIFF scaricabile."""

import hashlib
from pathlib import Path

import numpy as np
import rasterio as rio
from affine import Affine
from matplotlib import colormaps
from matplotlib.colors import LinearSegmentedColormap, to_hex
from PIL import Image
from pyproj import Transformer
from scipy.ndimage import zoom

DATI = Path(__file__).resolve().parents[1] / "dati"
CENTRO = (12.455, 37.86)
AV, IND = Transformer.from_crs(32633, 4326, always_xy=True), Transformer.from_crs(4326, 32633, always_xy=True)


def angoli(x0, y1, lx, ly):
    return [
        [round(v, 7) for v in AV.transform(x, y)]
        for x, y in ((x0, y1), (x0 + lx, y1), (x0 + lx, y1 - ly), (x0, y1 - ly))
    ]


def _fit(a, b, z):
    M = np.c_[np.ones_like(a), a, b, a * b, a * a, b * b]
    c, *_ = np.linalg.lstsq(M, z, rcond=None)
    return [float(f"{v:.10g}") for v in c], float(np.abs(M @ c - z).max())


def polinomi(x0, y1, p, nx, ny):
    """Da longitudine e latitudine a colonna e riga (con decimali) e viceversa, errore massimo in celle."""
    c, r = np.meshgrid(np.linspace(0, nx, 25), np.linspace(0, ny, 25))
    c, r = c.ravel(), r.ravel()
    lo, la = AV.transform(x0 + c * p, y1 - r * p)
    a, b = lo - CENTRO[0], la - CENTRO[1]
    col, e1 = _fit(a, b, c)
    riga, e2 = _fit(a, b, r)
    lon, e3 = _fit(c - nx / 2, r - ny / 2, a)
    lat, e4 = _fit(c - nx / 2, r - ny / 2, b)
    assert max(e1, e2) < 0.1 and max(e3, e4) < 1e-5, (e1, e2, e3, e4)
    return dict(col=col, riga=riga, lon=lon, lat=lat)


def mappa(colori):
    """Da un elenco di colori, o dal nome di una scala di matplotlib, alla funzione che li interpola."""
    return LinearSegmentedColormap.from_list("t", colori) if isinstance(colori, list) else colormaps[colori]


def _colora(z, ok, colori, vmin, vmax, k, sfuma):
    """Immagine ingrandita k volte, con media pesata sulle sole celle valide: i bordi restano puliti e morbidi."""
    w = zoom(ok.astype(float), k, order=1, grid_mode=True, mode="nearest")
    v = zoom(np.where(ok, z, 0.0), k, order=1, grid_mode=True, mode="nearest") / np.maximum(w, 1e-6)
    im = (colori(np.clip((v - vmin) / (vmax - vmin), 0, 1)) * 255).astype("u1")
    alfa = np.clip((w - 0.3) / 0.4, 0, 1)
    if sfuma:
        righe, colonne = np.indices(ok.shape)
        prima = np.where(ok.any(1), ok.argmax(1), 0)[:, None]
        bordo = np.minimum(np.minimum(colonne - prima, righe), ok.shape[0] - 1 - righe)
        t = np.clip(bordo / sfuma, 0, 1)
        alfa = alfa * np.clip(zoom(t * t * (3 - 2 * t), k, order=1, grid_mode=True, mode="nearest"), 0, 1)
    im[..., 3] = (alfa * 255).round().astype("u1")
    return im


def _impronta(geotiff):
    """Il segno lasciato nel GeoTIFF dall'ultima esportazione."""
    if not geotiff.exists():
        return None
    with rio.open(geotiff) as d:
        return d.tags().get("impronta")


def esporta(
    nome,
    z,
    x0,
    y1,
    p,
    colori,
    vmin,
    vmax,
    scala=0.01,
    decimali=1,
    ingrandisci=4,
    descr="",
    cartella=DATI,
    sfuma=0,
    etichette=None,
):
    """Scrive immagine, griglia di valori e GeoTIFF, ma solo se valori, colori o testi sono cambiati.

    Con sfuma il bordo in mare aperto, a ovest, a nord e a sud, si dissolve in quel numero di celle.
    """
    ny, nx = z.shape
    ok = np.isfinite(z)
    pieni = np.where(ok, z, -9999).astype("f4")
    scelte = (pieni.shape, x0, y1, p, colori, vmin, vmax, scala, ingrandisci, sfuma, descr, etichette)
    impronta = hashlib.sha1(pieni.tobytes() + repr(scelte).encode()).hexdigest()
    immagine, valori = cartella / f"{nome}.webp", cartella / f"{nome}.bin"
    (DATI / "geotiff").mkdir(exist_ok=True)
    g = (DATI / "geotiff" if cartella == DATI else cartella) / f"{nome}.tif"
    if not (immagine.exists() and valori.exists() and _impronta(g) == impronta):
        im = _colora(z, ok, mappa(colori), vmin, vmax, ingrandisci, sfuma)
        Image.fromarray(im).save(immagine, quality=92, method=6)
        np.where(ok, np.round(np.where(ok, z, 0) / scala), -32768).astype("<i2").tofile(valori)
        with rio.open(
            g,
            "w",
            driver="GTiff",
            height=ny,
            width=nx,
            count=1,
            dtype="float32",
            crs="EPSG:32633",
            transform=Affine(p, 0, x0, 0, -p, y1),
            nodata=-9999,
            compress="deflate",
            predictor=3,
        ) as d:
            d.write(pieni, 1)
            d.set_band_description(1, descr)
            d.update_tags(**(etichette or {}), impronta=impronta)
    rel = "dati" if cartella == DATI else f"dati/{cartella.name}"
    q = polinomi(x0, y1, p, nx, ny)
    return dict(
        file=f"{rel}/{nome}.webp",
        angoli=angoli(x0, y1, nx * p, ny * p),
        scarica=f"{rel}/geotiff/{nome}.tif" if cartella == DATI else None,
        griglia=dict(
            file=f"{rel}/{nome}.bin",
            nx=nx,
            ny=ny,
            scala=scala,
            decimali=decimali,
            col=q["col"],
            riga=q["riga"],
        ),
        colori=[to_hex(mappa(colori)(t)) for t in np.linspace(0, 1, 9)],
    )
