"""Le profondita' da guardare insieme: laguna e mare vicino a riva, poi anche il largo, a 10 metri, e le isobate.

Le tre mappe nascono da script diversi e si raccordano gia' fra loro (prepara_batimetria_mare.py, prepara_batimetria_largo.py): qui si
mettono soltanto una accanto all'altra. In ogni punto vale la piu' precisa: vicino a riva, poi laguna, poi largo. Quella al largo ha
celle da 20 metri, e si interpola.

    python unisci_batimetria.py

Scrive:
    dati/geotiff/profondita_costa.tif         laguna e mare vicino a riva, con l'incertezza nella seconda banda
    dati/geotiff/profondita_completa.tif      lo stesso, fino a 25 metri
    dati/profondita/isobate.geojson           le linee ogni 5 metri, lisciate, fino a 20
"""

import json

import numpy as np
import rasterio as rio
from affine import Affine
from contourpy import contour_generator
from pyproj import Transformer
from rasterio.warp import Resampling, reproject
from scipy.ndimage import gaussian_filter
from shapely.geometry import LineString

from prepara_batimetria import DATI, DUBBIO

UTM = "EPSG:32633"
CELLA = 10
COSTA = ("profondita_laguna", "profondita_mare")  # dall'ultimo che conta al primo
COMPLETA = ("profondita_largo", *COSTA)
ISOBATE = (5, 10, 15, 20)
LISCIA = 6  # celle
CORTE = 700  # metri: le linee piu' corte si tolgono
SEMPLIFICA = 8  # metri
TONDO = 0.05  # metri: al largo l'errore e' di un metro, i centimetri farebbero solo peso


def unisci(pezzi):
    bordi = []
    for nome in pezzi:
        with rio.open(DATI / "geotiff" / f"{nome}.tif") as d:
            bordi.append(d.bounds)
    if pezzi == COMPLETA:
        bordi = bordi[:1]  # il largo copre gia' tutto
    ovest, sud = (min(b[k] for b in bordi) for k in (0, 1))
    est, nord = (max(b[k] for b in bordi) for k in (2, 3))
    griglia = Affine(CELLA, 0, ovest, 0, -CELLA, nord)
    forma = round((nord - sud) / CELLA), round((est - ovest) / CELLA)
    unite = np.full((2, *forma), np.nan, "f4")
    for nome in pezzi:
        with rio.open(DATI / "geotiff" / f"{nome}.tif") as d:
            valori = np.where(d.read() == d.nodata, np.nan, d.read()).astype("f4")
            pezzo = np.full((2, *forma), np.nan, "f4")
            reproject(
                valori,
                pezzo,
                src_transform=d.transform,
                src_crs=UTM,
                dst_transform=griglia,
                dst_crs=UTM,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=Resampling.nearest if d.res[0] == CELLA else Resampling.bilinear,
            )
        if nome == "profondita_largo":
            pezzo = np.round(pezzo / TONDO) * TONDO
        buone = np.isfinite(pezzo[0])
        unite[:, buone] = pezzo[:, buone]
    return unite, griglia


def isobate(mappa, griglia):
    """Linee sulla mappa lisciata. Dove la mappa manca si finge un fondo a 40 metri: la linea si chiude invece di spezzarsi."""
    c_e = np.isfinite(mappa)
    peso = gaussian_filter(c_e.astype("f4"), LISCIA)
    liscia = gaussian_filter(np.where(c_e, mappa, 0), LISCIA) / np.maximum(peso, 1e-3)
    liscia = np.where(peso > 0.5, liscia, np.nan)
    gradi = Transformer.from_crs(UTM, 4326, always_xy=True)
    linee = contour_generator(z=np.ma.masked_invalid(liscia))
    elementi = []
    for metri in ISOBATE:
        for punti in linee.lines(metri):
            linea = LineString([griglia * (x + 0.5, y + 0.5) for x, y in punti])
            if linea.length < CORTE:
                continue
            lon, lat = gradi.transform(*np.array(linea.simplify(SEMPLIFICA).coords).T)
            coordinate = [[round(a, 5), round(b, 5)] for a, b in zip(lon, lat)]
            forma = {"type": "LineString", "coordinates": coordinate}
            elementi.append({"type": "Feature", "properties": {"metri": metri}, "geometry": forma})
    return {"type": "FeatureCollection", "features": elementi}


def scrivi(nome, unite, griglia):
    profilo = dict(driver="GTiff", count=2, dtype="float32", crs=UTM, transform=griglia, nodata=-9999)
    profilo |= dict(height=unite.shape[1], width=unite.shape[2], compress="deflate", predictor=3)
    testi = "Profondita', metri sotto il livello tipico dell'acqua", DUBBIO
    with rio.open(DATI / "geotiff" / f"{nome}.tif", "w", **profilo) as d:
        for k, (valori, testo) in enumerate(zip(unite, testi), 1):
            d.write(np.where(np.isfinite(valori), valori, -9999).astype("f4"), k)
            d.set_band_description(k, testo)
    km2 = np.isfinite(unite[0]).sum() * CELLA**2 / 1e6
    print(f"{nome}: {unite.shape[2]} x {unite.shape[1]} celle, {km2:.1f} km2")


def main():
    scrivi("profondita_costa", *unisci(COSTA))
    unite, griglia = unisci(COMPLETA)
    scrivi("profondita_completa", unite, griglia)
    linee = isobate(unite[0], griglia)
    testo = json.dumps(linee, separators=(",", ":"))
    (DATI / "profondita" / "isobate.geojson").write_text(testo, encoding="utf-8")
    print(f"{len(linee['features'])} isobate, {len(testo) / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
