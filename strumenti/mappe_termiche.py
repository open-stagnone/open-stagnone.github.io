"""Mappe della temperatura superficiale: quanti gradi ha di solito l'acqua, in laguna e nel mare fino a Favignana e Levanzo.

Metodo, uguale per Landsat ed ECOSTRESS:
1. in ogni scena della stagione si tengono solo i punti d'acqua senza nuvole, ad almeno 100 metri dalla riva;
2. si toglie la mediana della laguna in quella scena, cosi' le scene di giorni diversi diventano confrontabili. Il riferimento e'
   uno solo, per la laguna e per il mare: prima della 0.16 erano due, e le due mappe non si potevano unire;
3. per ogni punto si prende la mediana di tutte le scene, e nella seconda banda del file la sua incertezza: mezza ampiezza
   dell'intervallo al 95%. Lo stesso conto si fa per qualche zona intera, e finisce nelle etichette del file: un punto
   della mappa puo' essere incerto e la sua zona no, o il contrario;
4. alla fine si rimette la temperatura tipica della laguna, cioe' la mediana fra le scene di quella tolta al punto 2.

Le due bocche sono linee tirate da noi per chiudere la laguna, non riva: laguna e mare si uniscono prima di togliere i primi
100 metri, altrimenti li' resterebbe un buco.

La laguna e' quella di prepara_temperatura.py. Il mare e' piu' grande di quello della serie: arriva a Favignana, Levanzo e Trapani,
con la costa di costa_egadi.geojson. Dove c'erano gia' (fino alla 0.16 si fermavano a Birgi e a tre chilometri dalla riva) le mappe
non sono cambiate. Le scene Landsat le scarica scarica_landsat.py, quelle di ECOSTRESS scarica_ecostress.py, che chiede un account
NASA Earthdata gratuito.

    python mappe_termiche.py                solo le mappe Landsat, estate e inverno
    python mappe_termiche.py ecostress      solo quelle di ECOSTRESS, pomeriggio e notte
"""

import json
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio as rio
from affine import Affine
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject
from shapely.geometry import Polygon
from shapely.ops import unary_union

import scarica_landsat
from costa import costa_egadi
from prepara_temperatura import RIVA, SICURA, UTM, confini, confini_fuori
from scarica_landsat import MAPPE

warnings.filterwarnings("ignore")

DATI = Path(__file__).resolve().parents[1] / "dati"
USCITA = DATI / "geotiff"
SERIE = DATI / "temperatura/temperatura_settori.csv"
PASSO = 30.0


class Griglia(NamedTuple):
    """Celle di 30 metri in UTM 33N, a coordinate tonde."""

    ovest: float
    nord: float
    righe: int
    colonne: int

    @property
    def affine(self):
        return Affine(PASSO, 0, self.ovest, 0, -PASSO, self.nord)

    @property
    def forma(self):
        return self.righe, self.colonne


COSTA = Griglia(257000.0, 4214970.0, 1050, 802)
NATIVA = Affine(
    PASSO, 0, scarica_landsat.X0_MAPPE, 0, -PASSO, scarica_landsat.Y1_MAPPE
)  # quella dei pixel Landsat
STAGIONI = {
    "estate": ("luglio-agosto", (7, 8), "temperatura_estate_mattina.tif"),
    "inverno": ("dicembre-febbraio", (12, 1, 2), "temperatura_inverno_mattina.tif"),
}
ORE = {"pomeriggio": "temperatura_estate_pomeriggio.tif", "notte": "temperatura_estate_notte.tif"}
DUBBIO = "Incertezza della differenza dalla laguna, C: mezza ampiezza dell'intervallo al 95%"
LUOGHI = {  # est, nord e raggio in metri: i tre posti che il sito confronta nelle ore del giorno
    "bocca_nord": (277200, 4197900, 250),
    "atolli": (276500, 4194150, 350),
    "bocca_sud": (276300, 4190500, 600),
}
SETTORI = ("nord", "atolli", "est", "centro", "sud")
ISOLE = 1500  # metri: la fascia di mare attorno a Favignana e Levanzo


def maschera(forma, rientro=0):
    return geometry_mask([forma.buffer(-rientro)], COSTA.forma, COSTA.affine, invert=True)


def allinea(valori, trasformazione, epsg):
    """Porta una scena sulla griglia comune."""
    uscita = np.full(COSTA.forma, np.nan, "f4")
    reproject(
        valori.astype("f4"),
        uscita,
        src_transform=trasformazione,
        src_crs=f"EPSG:{int(epsg)}",
        dst_transform=COSTA.affine,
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
    uscita = np.full(COSTA.forma, np.nan, "f4")
    for tessera in d["tessere"]:
        t = d[f"{tessera}_LST"].astype(float) * d["scala"] + d["zero"] - 273.15
        buono = (d[f"{tessera}_cloud"] == 0) & ((d[f"{tessera}_QC"] & 15) == 0) & (d[f"{tessera}_water"] == 1)
        pezzo = allinea(
            np.where(buono & (t > 16) & (t < 42), t, np.nan), Affine(*d[f"{tessera}_dove"]), d["epsg"]
        )
        uscita = np.where(np.isfinite(uscita), uscita, pezzo)
    return uscita


def intervallo(scene):
    """I due estremi dell'intervallo al 95% della mediana, punto per punto.

    Si leggono fra i valori messi in ordine, senza supporre come sono distribuiti: con 59 scene sono il 22esimo e il 38esimo.
    """
    quante = np.isfinite(scene).sum(0)
    ordinate = np.sort(scene, 0)  # i vuoti finiscono in fondo
    mezzo, largo = quante / 2, 1.96 * np.sqrt(quante) / 2
    basso = np.clip(np.rint(mezzo - largo).astype(int) - 1, 0, None)
    alto = np.minimum(np.rint(mezzo + largo).astype(int), np.maximum(quante - 1, 0))
    return [np.take_along_axis(ordinate, k[None], 0)[0] for k in (basso, alto)]


def per_zona(scene, zone):
    """Per ogni zona: mediana e intervallo al 95% fra le scene. Di una scena conta la mediana della zona, se se ne vede il 30%."""
    esito = {}
    for nome, dentro in zone.items():
        pezzi = scene[:, dentro]
        valori = np.where(np.isfinite(pezzi).mean(1) > 0.3, np.nanmedian(pezzi, 1), np.nan)
        sotto, sopra = intervallo(valori[:, None])
        esito[nome] = [round(float(v), 2) for v in (np.nanmedian(valori), sotto[0], sopra[0])]
    return esito


def temperatura_tipica(nome, file, leggi, zone, copertura, descrizione):
    """Mediana, scena per scena, della differenza fra ogni punto e la laguna, piu' la temperatura tipica della laguna."""
    laguna, acqua, luoghi = zone

    def scarto(f):
        t = leggi(f)
        dentro = t[laguna]
        if np.isfinite(dentro).mean() <= copertura:
            return None
        tolta = np.nanmedian(dentro)
        return t - tolta, tolta

    with ThreadPoolExecutor(4) as gruppo:
        lette = [s for s in gruppo.map(scarto, file) if s is not None]
    scene, tolte = np.array([s for s, _ in lette]), np.array([t for _, t in lette])
    abbastanza = np.isfinite(scene).sum(0) >= max(4, 0.3 * len(scene))
    differenza = np.where(abbastanza & acqua, np.nanmedian(scene, 0), np.nan)
    sotto, sopra = intervallo(scene)
    dubbio = np.where(np.isfinite(differenza), (sopra - sotto) / 2, np.nan)
    tipica = round(float(np.median(tolte)), 1)
    USCITA.mkdir(parents=True, exist_ok=True)
    profilo = dict(
        driver="GTiff",
        height=COSTA.righe,
        width=COSTA.colonne,
        count=2,
        dtype="float32",
        crs="EPSG:32633",
        transform=COSTA.affine,
        nodata=-9999,
        compress="deflate",
        predictor=3,
    )
    with rio.open(USCITA / nome, "w", **profilo) as d:
        for k, (valori, testo) in enumerate(((differenza + tipica, descrizione), (dubbio, DUBBIO)), 1):
            d.write(np.where(np.isnan(valori), -9999, valori).astype("f4"), k)
            d.set_band_description(k, testo)
        d.update_tags(passaggi=len(scene), riferimento=tipica, zone=json.dumps(per_zona(scene, luoghi)))
    basso, alto = np.nanpercentile(differenza + tipica, [1, 99])
    print(f"{nome}: {len(scene)} scene, laguna {tipica} gradi, da {basso:.1f} a {alto:.1f} (1-99%)")


def zone():
    """La laguna su cui si calcola la mediana, tutta l'acqua che si disegna e le zone di cui il sito scrive i valori."""
    forme, mare = confini()
    fuori = confini_fuori(mare)[0]
    egadi = gpd.GeoSeries([costa_egadi()], crs=3857).to_crs(UTM).iloc[0]
    acqua = maschera(forme["laguna"].buffer(5).union(egadi.buffer(5)), 5 + RIVA)
    righe, colonne = np.indices(COSTA.forma)
    est, nord = COSTA.ovest + PASSO * (colonne + 0.5), COSTA.nord - PASSO * (righe + 0.5)
    luoghi = {nome: np.hypot(est - x, nord - y) < raggio for nome, (x, y, raggio) in LUOGHI.items()}
    luoghi |= {f"settore_{s}": maschera(forme[s], RIVA) for s in SETTORI} | {
        "mare": maschera(forme["mare"], RIVA)
    }
    luoghi |= {nome: maschera(fuori[nome]) for nome in ("mare_nord", "mare_sud", "largo")}
    grandi = [Polygon(i) for i in egadi.interiors if Polygon(i).area > 1e6]
    luoghi |= {"egadi": maschera(unary_union(grandi).buffer(ISOLE))}
    return maschera(forme["laguna"], SICURA), acqua, {nome: dove & acqua for nome, dove in luoghi.items()}


def passaggi(stagione):
    """I passaggi della serie in quella stagione, per nome: le nubi sottili sono gia' escluse."""
    serie = pd.read_csv(SERIE, parse_dates=["data_utc"])
    return serie[serie.data_utc.dt.month.isin(STAGIONI[stagione][1])]


def landsat(stagione, dove):
    """La mappa Landsat di una stagione. Servono i ritagli di tutti i suoi passaggi."""
    mesi, _, nome = STAGIONI[stagione]
    scelti = passaggi(stagione)
    file = [MAPPE / f"{s}_02_T1.npz" for s in scelti.scena]
    anni = f"{scelti.data_utc.dt.year.min()}-{scelti.data_utc.dt.year.max()}"
    temperatura_tipica(
        nome, file, leggi_landsat, dove, 0.7, f"Temperatura superficiale tipica, C, mattina, {mesi} {anni}"
    )


def ecostress(dove):
    import scarica_ecostress  # chiede requests, che al lavoro automatico di GitHub non serve

    for fascia, nome in ORE.items():
        file = [scarica_ecostress.LAVORO / f"{s}.npz" for s in scarica_ecostress.orbite(fascia)]
        testo = f"Temperatura superficiale tipica, C, {fascia}, luglio-agosto 2023-2026"
        temperatura_tipica(nome, file, leggi_ecostress, dove, 0.6, testo)


def main():
    dove = zone()
    if sys.argv[1:] == ["ecostress"]:
        return ecostress(dove)
    for stagione in STAGIONI:
        landsat(stagione, dove)


if __name__ == "__main__":
    main()
