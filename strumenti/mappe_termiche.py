"""Mappe del calore: dove l'acqua e' di solito piu' calda o piu' fredda della media della laguna.

Metodo, uguale per Landsat ed ECOSTRESS:
1. in ogni scena estiva si tengono solo i punti d'acqua senza nuvole;
2. si toglie la media della laguna in quella scena, cosi' le scene di giorni diversi diventano confrontabili;
3. per ogni punto si prende la mediana di tutte le scene.

Servono:
- una cartella con i ritagli delle scene in formato .npz (sottocartelle landsat/ ed ecostress/);
- un CSV che dica se ogni scena ECOSTRESS e' del pomeriggio o della notte (colonne id e fascia);
- il contorno della laguna e quello del mare vicino, in qualsiasi formato letto da geopandas.

Uso: python mappe_termiche.py RITAGLI --orbite orbite.csv --laguna laguna.geojson --mare mare.geojson
"""

import argparse
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio as rio
from affine import Affine
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject

warnings.filterwarnings("ignore")

USCITA = Path(__file__).resolve().parents[1] / "dati/geotiff"
RIGHE, COLONNE, PASSO = 390, 290, 30.0  # griglia comune in UTM 33N, celle di 30 m
GRIGLIA = Affine(PASSO, 0, 269900.0, 0, -PASSO, 4199400.0)
RIVA = 100  # metri: il sensore termico vede 70-100 m per volta e piu' vicino alla riva mescola acqua e terra


def maschera(*geometrie):
    ristrette = [g.buffer(-RIVA) for g in geometrie]
    return geometry_mask(ristrette, (RIGHE, COLONNE), GRIGLIA, invert=True)


def allinea(valori, trasformazione, epsg):
    """Porta una scena sulla griglia comune."""
    uscita = np.full((RIGHE, COLONNE), np.nan, "f4")
    reproject(
        valori.astype("f4"),
        uscita,
        src_transform=Affine(*trasformazione),
        src_crs=f"EPSG:{int(epsg)}",
        dst_transform=GRIGLIA,
        dst_crs="EPSG:32633",
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    return uscita


def leggi_landsat(file):
    """Temperatura superficiale Landsat Collection 2 livello 2, in gradi, senza nuvole e ombre."""
    d = np.load(file)
    t = d["lwir11"] * 0.00341802 + 149 - 273.15
    buono = ((d["qa_pixel"] & 63) == 0) & (t > 15) & (t < 42)
    return allinea(np.where(buono, t, np.nan), d["aff"], d["epsg"])


def leggi_ecostress(file):
    """Temperatura superficiale ECOSTRESS L2T LSTE versione 2, in gradi, solo acqua e solo dati di buona qualita'."""
    d = np.load(file)
    t = d["LST"].astype(float) * d["scale"] + d["offset"] - 273.15
    buono = (t > 16) & (t < 42) & (d["cloud"] == 0) & ((d["QC"] & 15) == 0) & (d["water"] == 1)
    return allinea(np.where(buono, t, np.nan), d["aff"], d["epsg"])


def scarto_tipico(nome, file, leggi, laguna, acqua, copertura, descrizione):
    """Mediana, scena per scena, della differenza fra ogni punto e la media della laguna."""

    def scarto(f):
        t = leggi(f)
        dentro = t[laguna]
        return t - np.nanmean(dentro) if np.isfinite(dentro).mean() > copertura else None

    with ThreadPoolExecutor(4) as gruppo:
        scene = np.array([s for s in gruppo.map(scarto, file) if s is not None])
    abbastanza = np.isfinite(scene).sum(0) >= max(4, 0.3 * len(scene))
    mappa = np.where(abbastanza & acqua, np.nanmedian(scene, 0), np.nan)
    USCITA.mkdir(parents=True, exist_ok=True)
    profilo = dict(
        driver="GTiff",
        height=RIGHE,
        width=COLONNE,
        count=1,
        dtype="float32",
        crs="EPSG:32633",
        transform=GRIGLIA,
        nodata=-9999,
        compress="deflate",
        predictor=3,
    )
    with rio.open(USCITA / nome, "w", **profilo) as d:
        d.write(np.where(np.isnan(mappa), -9999, mappa).astype("f4"), 1)
        d.set_band_description(1, descrizione)
    print(
        f"{nome}: {len(scene)} scene, laguna fra {np.nanmin(mappa[laguna]):.1f} e {np.nanmax(mappa[laguna]):.1f} gradi"
    )


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("ritagli", type=Path)
    a.add_argument("--orbite", type=Path, required=True)
    a.add_argument("--laguna", required=True)
    a.add_argument("--mare", required=True)
    a.add_argument("--quali", nargs="+", default=["landsat", "pomeriggio", "notte"])
    a = a.parse_args()

    dentro = gpd.read_file(a.laguna).to_crs(32633).union_all()
    fuori = gpd.read_file(a.mare).to_crs(32633).union_all()
    laguna, acqua = maschera(dentro), maschera(dentro, fuori)
    if "landsat" in a.quali:
        file = sorted((a.ritagli / "landsat").glob("*.npz"))
        testo = "Scarto dalla media della laguna, C, mattina, luglio-agosto 2013-2026"
        scarto_tipico("temperatura_landsat_scarto.tif", file, leggi_landsat, laguna, acqua, 0.8, testo)
    orbite = pd.read_csv(a.orbite)
    for fascia in ("pomeriggio", "notte"):
        if fascia in a.quali:
            file = [a.ritagli / "ecostress" / f"{i}.npz" for i in orbite[orbite.fascia == fascia].id]
            testo = f"Scarto dalla media della laguna, C, {fascia}, luglio-agosto 2023-2026"
            scarto_tipico(
                f"temperatura_ecostress_{fascia}_scarto.tif", file, leggi_ecostress, laguna, acqua, 0.6, testo
            )


if __name__ == "__main__":
    main()
