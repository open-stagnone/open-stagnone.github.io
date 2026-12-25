"""Mappe della temperatura superficiale: dove l'acqua e' di solito piu' calda o piu' fredda del resto della laguna.

Metodo, uguale per Landsat ed ECOSTRESS:
1. in ogni scena della stagione si tengono solo i punti d'acqua senza nuvole;
2. si toglie la mediana della laguna in quella scena, cosi' le scene di giorni diversi diventano confrontabili;
3. per ogni punto si prende la mediana di tutte le scene.

La laguna e il mare sono quelli di prepara_temperatura.py. Le scene Landsat le scarica scarica_landsat.py. Per ECOSTRESS
servono i ritagli in formato .npz, da un account NASA Earthdata, e un CSV che dica se ogni scena e' del pomeriggio o della
notte (colonne id e fascia).

    python mappe_termiche.py                                       solo le due mappe Landsat, estate e inverno
    python mappe_termiche.py --ecostress RITAGLI --orbite orbite.csv      anche pomeriggio e notte
"""

import argparse
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio as rio
from affine import Affine
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject
from shapely.geometry import box

from prepara_temperatura import RIVA, SICURA, confini
from scarica_landsat import LAVORO

warnings.filterwarnings("ignore")

DATI = Path(__file__).resolve().parents[1] / "dati"
USCITA = DATI / "geotiff"
SERIE = DATI / "temperatura/temperatura_settori.csv"
RIGHE, COLONNE, PASSO = 390, 306, 30.0  # griglia comune in UTM 33N, celle di 30 m
GRIGLIA = Affine(PASSO, 0, 269900.0, 0, -PASSO, 4199400.0)
NATIVA = Affine(PASSO, 0, 269895.0, 0, -PASSO, 4199415.0)  # quella dei pixel Landsat
VICINO = box(273500, 4180000, 290000, 4210000)  # del mare si mostra solo la fascia davanti a Isola Lunga
STAGIONI = {
    "estate": ("luglio-agosto", (7, 8), "temperatura_landsat_scarto.tif"),
    "inverno": ("dicembre-febbraio", (12, 1, 2), "temperatura_landsat_inverno_scarto.tif"),
}


def maschera(*geometrie, rientro=RIVA):
    ristrette = [g.buffer(-rientro) for g in geometrie]
    return geometry_mask(ristrette, (RIGHE, COLONNE), GRIGLIA, invert=True)


def allinea(valori, trasformazione, epsg):
    """Porta una scena sulla griglia comune."""
    uscita = np.full((RIGHE, COLONNE), np.nan, "f4")
    reproject(
        valori.astype("f4"),
        uscita,
        src_transform=trasformazione,
        src_crs=f"EPSG:{int(epsg)}",
        dst_transform=GRIGLIA,
        dst_crs="EPSG:32633",
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    return uscita


def leggi_landsat(file):
    """Temperatura superficiale Landsat Collection 2 livello 2, in gradi, senza nubi, ombre e cirri."""
    d = np.load(file)
    t = d["temperatura"] * 0.00341802 + 149 - 273.15
    buono = ((d["maschera"] & 63) == 0) & (d["temperatura"] > 0) & (t > 2) & (t < 42)
    return allinea(np.where(buono, t, np.nan), NATIVA, 32633)


def leggi_ecostress(file):
    """Temperatura superficiale ECOSTRESS L2T LSTE versione 2, in gradi, solo acqua e solo dati di buona qualita'."""
    d = np.load(file)
    t = d["LST"].astype(float) * d["scale"] + d["offset"] - 273.15
    buono = (t > 16) & (t < 42) & (d["cloud"] == 0) & ((d["QC"] & 15) == 0) & (d["water"] == 1)
    return allinea(np.where(buono, t, np.nan), Affine(*d["aff"]), d["epsg"])


def scarto_tipico(nome, file, leggi, laguna, acqua, copertura, descrizione):
    """Mediana, scena per scena, della differenza fra ogni punto e la mediana della laguna."""

    def scarto(f):
        t = leggi(f)
        dentro = t[laguna]
        return t - np.nanmedian(dentro) if np.isfinite(dentro).mean() > copertura else None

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
        d.update_tags(passaggi=len(scene))
    dentro = np.nanpercentile(mappa[laguna], [1, 50, 99])
    print(f"{nome}: {len(scene)} scene, laguna da {dentro[0]:.1f} a {dentro[2]:.1f} gradi (1-99%)")


def zone():
    """La laguna su cui si calcola la mediana e tutta l'acqua che si disegna."""
    forme, mare = confini()
    return maschera(forme["laguna"], rientro=SICURA), maschera(forme["laguna"], mare.intersection(VICINO))


def passaggi(stagione):
    """I passaggi della serie in quella stagione, per nome: le nubi sottili sono gia' escluse."""
    serie = pd.read_csv(SERIE, parse_dates=["data_utc"])
    return serie[serie.data_utc.dt.month.isin(STAGIONI[stagione][1])]


def landsat(stagione, laguna, acqua):
    """La mappa Landsat di una stagione. Servono i ritagli di tutti i suoi passaggi."""
    mesi, _, nome = STAGIONI[stagione]
    scelti = passaggi(stagione)
    file = [LAVORO / f"{s}_02_T1.npz" for s in scelti.scena]
    anni = f"{scelti.data_utc.dt.year.min()}-{scelti.data_utc.dt.year.max()}"
    testo = f"Scarto dalla mediana della laguna, C, mattina, {mesi} {anni}"
    scarto_tipico(nome, file, leggi_landsat, laguna, acqua, 0.7, testo)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--ecostress", type=Path)
    a.add_argument("--orbite", type=Path)
    a = a.parse_args()

    laguna, acqua = zone()
    for stagione in STAGIONI:
        landsat(stagione, laguna, acqua)
    if a.ecostress:
        orbite = pd.read_csv(a.orbite)
        for fascia in ("pomeriggio", "notte"):
            file = [a.ecostress / f"{i}.npz" for i in orbite[orbite.fascia == fascia].id]
            testo = f"Scarto dalla mediana della laguna, C, {fascia}, luglio-agosto 2023-2026"
            nome = f"temperatura_ecostress_{fascia}_scarto.tif"
            scarto_tipico(nome, file, leggi_ecostress, laguna, acqua, 0.6, testo)


if __name__ == "__main__":
    main()
