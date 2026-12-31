"""La temperatura del mare zona per zona, da Marsala alle Egadi: un valore per zona e per passaggio.

I confini vengono dai dati (ricava_mare.py) e stanno in zone_mare.geojson. I passaggi sono quelli della serie: se uno e' buono lo
decidono la laguna e il riquadro di mare davanti a Isola Lunga, in prepara_temperatura.py. Qui si legge il ritaglio largo di quel
passaggio, lo stesso delle mappe di temperatura, su celle da 90 metri:
1. si tengono i pixel d'acqua senza nubi, ombre e cirri, ad almeno 200 metri dalla riva e 500 da Favignana e Levanzo;
2. si tolgono le celle oltre tre gradi sotto la mediana della loro zona: sono bordi di nube;
3. nelle tre zone lontane da riva il passaggio non vale se i gradi sono sparsi: piu' di 3,5 fra il decimo piu' freddo e quello piu'
   caldo. L'acqua aperta e' uniforme anche quando e' molto fredda, le nubi sfuggite no. Succede in due o tre passaggi su cento;
4. il valore e' la mediana della zona, se se ne vede almeno la meta'.

Dallo stesso ritaglio vengono i quadrati da 270 metri della mappa di Analisi, che al largo prosegue le celle da 90 vicino a riva: li'
l'acqua e' uniforme, e piu' fitti peserebbero dieci volte tanto. Un quadrato molto piu' freddo del suo solito e' un bordo di nube e si toglie;
le soglie sono ferme in soglie_mare.json.
"""

import gzip
import json
from functools import cache
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from affine import Affine
from netCDF4 import Dataset
from rasterio.features import geometry_mask
from shapely.geometry import Polygon
from shapely.ops import unary_union

import raster_web
from costa import costa_egadi
from scarica_landsat import COLONNE_MAPPE, MAPPE, PASSO, RIGHE_MAPPE, X0_MAPPE, Y1_MAPPE

QUI = Path(__file__).resolve().parent
FORME = QUI / "zone_mare.geojson"
SOGLIE = QUI / "soglie_mare.json"
STORICHE = MAPPE.with_name("landsat_mappe_storiche")
UTM = 32633
CELLA, K = 90, 90 // PASSO
SICURA = 200  # metri dalla riva
FREDDE = -300  # centesimi: sotto la mediana della zona e' un bordo di nube
OVEST, NORD = X0_MAPPE, Y1_MAPPE
SPARSI = 350  # centesimi: oltre, in mare aperto ci sono nubi
APERTE = ("nord_fuori", "lingua", "egadi")
VUOTO = -32768
SFUMA = 600  # metri: ai bordi del riquadro la mappa si dissolve
NY, NX = RIGHE_MAPPE // K, COLONNE_MAPPE // K
INSIEME = 3
QUADRATO, RIGHE, COLONNE = CELLA * INSIEME, NY // INSIEME, NX // INSIEME
ZONE = {
    "bassi": ("Bassi fondali", "Uno o due metri d'acqua lungo il lato mare di Isola Lunga"),
    "costiera": ("Fascia costiera", "L'acqua bassa vicino a riva, da Capo Lilibeo a Trapani"),
    "nord_fuori": ("Mare a nord", "Al largo della costa fra Birgi e Trapani"),
    "lingua": ("Lingua fredda", "Davanti a Isola Lunga e a Capo Lilibeo: d'estate è l'acqua più fredda"),
    "egadi": ("Mare delle Egadi", "Attorno a Levanzo e a nord di Favignana, il riferimento lontano"),
}


@cache
def costa():
    """Il mare in UTM, senza la laguna, e le isole piu' grandi di un chilometro quadrato."""
    mare = gpd.GeoSeries([costa_egadi()], crs=3857).to_crs(UTM).iloc[0]
    return mare, unary_union([Polygon(i) for i in mare.interiors if Polygon(i).area > 1e6])


@cache
def pixel_d_acqua():
    """I pixel da 30 metri ad almeno 100 metri dalla riva."""
    fine = Affine(PASSO, 0, OVEST, 0, -PASSO, NORD)
    return geometry_mask([costa()[0].buffer(-100)], (RIGHE_MAPPE, COLONNE_MAPPE), fine, invert=True)


def a_celle(valori, buoni):
    """Media dei pixel buoni in ogni cella: ne servono almeno cinque su nove."""
    valori, buoni = (v[: NY * K, : NX * K].reshape(NY, K, NX, K) for v in (valori, buoni))
    quanti = buoni.sum((1, 3))
    return np.where(quanti >= 5, np.where(buoni, valori, 0).sum((1, 3)) / np.maximum(quanti, 1), np.nan)


@cache
def celle_d_acqua():
    acqua = pixel_d_acqua()
    return np.isfinite(a_celle(np.zeros(acqua.shape), acqua))


@cache
def zone():
    """Quali celle d'acqua stanno in ogni zona."""
    larga = Affine(CELLA, 0, OVEST, 0, -CELLA, NORD)
    forme = gpd.read_file(FORME).to_crs(UTM).set_index("id").geometry
    assert list(forme.index) == list(ZONE), "zone_mare.geojson non ha le zone attese"
    piene = celle_d_acqua()
    return {n: geometry_mask([forme[n]], piene.shape, larga, invert=True)[piene] for n in ZONE}


def leggi(file, piene):
    """Un passaggio sulle celle d'acqua, in centesimi di grado."""
    d = np.load(file)
    gradi = d["temperatura"] * 0.00341802 + 149 - 273.15
    buoni = pixel_d_acqua() & (d["temperatura"] > 0) & ((d["maschera"] & 63) == 0)
    quando = pd.Timestamp(str(d["quando"])).tz_localize(None).round("s")
    return quando, np.round(a_celle(gradi, buoni)[piene] * 100)


def a_quadrati(valori):
    """Dalle celle da 90 metri ai quadrati da 270: la media, se ne vale almeno cinque su nove."""
    piena = np.full(celle_d_acqua().shape, np.nan)
    piena[celle_d_acqua()] = valori
    blocchi = piena[: RIGHE * INSIEME, : COLONNE * INSIEME].reshape(RIGHE, INSIEME, COLONNE, INSIEME)
    quanti = np.isfinite(blocchi).sum((1, 3))
    return np.where(quanti >= 5, np.nansum(blocchi, (1, 3)) / np.maximum(quanti, 1), np.nan)


@cache
def quadrati():
    """I quadrati d'acqua della mappa larga."""
    return np.isfinite(a_quadrati(np.zeros(celle_d_acqua().sum())))


def quadrati_di(nome):
    """Quali quadrati hanno il centro in una zona."""
    r, c = np.nonzero(quadrati())
    centri = shapely.points(OVEST + QUADRATO * (c + 0.5), NORD - QUADRATO * (r + 0.5))
    return shapely.contains(gpd.read_file(FORME).to_crs(UTM).set_index("id").geometry[nome], centri)


@cache
def griglia():
    """La mappa larga per il sito: posizione, quadrati d'acqua e quanto si vedono, da 0 a 9. Ai bordi del riquadro sfuma."""
    r, c = np.nonzero(quadrati())
    bordo = np.minimum.reduce([r, RIGHE - 1 - r, c, COLONNE - 1 - c]) + 0.5
    forza = np.clip(np.round(bordo * QUADRATO / SFUMA * 9), 0, 9).astype(int)
    return {
        "nx": COLONNE,
        "ny": RIGHE,
        "lato": QUADRATO,
        **raster_web.polinomi(OVEST, NORD, QUADRATO, COLONNE, RIGHE),
        "celle": np.flatnonzero(quadrati()).tolist(),
        "forza": "".join(map(str, forza)),
    }


def passaggio(file, soglie=None):
    """Un passaggio: la mediana di ogni zona, in gradi, e i quadrati da 270 metri, in centesimi. Una zona e' vuota se se ne vede meno
    della meta'; un quadrato se e' molto piu' freddo del suo solito scarto dal resto del mare."""
    _, valori = leggi(file, celle_d_acqua())
    esito = {}
    for nome, dove in zone().items():
        v = valori[dove]
        if np.isfinite(v).mean() >= 0.5:
            v = np.where(v - np.nanmedian(v) < FREDDE, np.nan, v)
        visto = np.isfinite(v).mean() >= 0.5
        if visto and nome in APERTE:
            visto = np.subtract(*np.nanpercentile(valori[dove], [90, 10])) <= SPARSI
        esito[nome] = round(float(np.nanmedian(v)) / 100, 2) if visto else np.nan
    q = np.round(a_quadrati(valori)[quadrati()])
    if soglie is None:
        soglie = leggi_soglie()
    if np.isfinite(q).any():
        q = np.where(q - np.nanmedian(q) < soglie, np.nan, q)
    return esito | {"quadrati": q}


def leggi_soglie():
    d = json.loads(SOGLIE.read_text(encoding="utf-8"))
    if d["posti"] != np.flatnonzero(quadrati()).tolist():
        raise SystemExit("Il mare largo e' cambiato: le sue soglie vanno ricalcolate con --soglie-mare")
    return np.array(d["quadrati"])


def calcola_soglie(file):
    """Lo scarto abituale di ogni quadrato dalla mediana del mare, da tutti i passaggi. Si calcola una volta e resta fermo."""
    tutti = np.stack([passaggio(f, -np.inf)["quadrati"] for f in file])
    scarto = tutti - np.nanmedian(tutti, 1)[:, None]
    solito = np.nanmedian(scarto, 0)
    ampiezza = 1.4826 * np.nanmedian(np.abs(scarto - solito), 0)
    soglie = np.round(solito - np.maximum(180, 5 * ampiezza)).astype(int)
    contenuto = {
        "nota": "Soglie contro i bordi di nube nei quadrati da 270 metri, in centesimi di grado, da prepara_temperatura.py --soglie-mare",
        "passaggi": len(file),
        "posti": np.flatnonzero(quadrati()).tolist(),
        "quadrati": soglie.tolist(),
    }
    SOGLIE.write_text(json.dumps(contenuto, separators=(",", ":")), encoding="utf-8")


def scrivi_quadrati(cartella, nome, valori):
    """Per il sito: decimi di grado, un passaggio dopo l'altro."""
    decimi = np.where(np.isfinite(valori), np.round(valori / 10), VUOTO).astype("<i2")
    with open(cartella / f"{nome}.bin.gz", "wb") as f:
        with gzip.GzipFile(filename="", fileobj=f, mode="wb", compresslevel=9, mtime=0) as z:
            z.write(decimi.tobytes())


def scrivi_netcdf(file, tavola, valori, dal, titolo, commento, scarto=None):
    """I quadrati di tutti i passaggi, con le stesse convenzioni della serie vicino a riva."""
    with Dataset(file, "w") as d:
        d.setncatts(
            {
                "Conventions": "CF-1.8",
                "title": titolo,
                "institution": "Open Stagnone",
                "source": "Landsat Collection 2 livello 2, traccia 190/034, U.S. Geological Survey",
                "license": "CC BY 4.0",
                "references": "https://open-stagnone.github.io",
                "comment": commento,
            }
        )
        for n, quanti in (("time", None), ("y", RIGHE), ("x", COLONNE)):
            d.createDimension(n, quanti)

        def variabile(nome, tipo, dimensioni, v, attributi, **altro):
            x = d.createVariable(nome, tipo, dimensioni, **altro)
            x.set_auto_maskandscale(False)
            x.setncatts(attributi)
            x[...] = v

        secondi = ((tavola.data_utc - pd.Timestamp(dal)) // pd.Timedelta("1s")).to_numpy("i4")
        tempo = {"standard_name": "time", "units": f"seconds since {dal}", "calendar": "standard"}
        variabile("time", "i4", ("time",), secondi, tempo)
        nord, est = NORD - QUADRATO * (np.arange(RIGHE) + 0.5), OVEST + QUADRATO * (np.arange(COLONNE) + 0.5)
        variabile("y", "f8", ("y",), nord, {"standard_name": "projection_y_coordinate", "units": "m"})
        variabile("x", "f8", ("x",), est, {"standard_name": "projection_x_coordinate", "units": "m"})
        pieno = np.full((len(valori), RIGHE, COLONNE), VUOTO, "i2")
        pieno[:, quadrati()] = np.where(np.isfinite(valori), valori, VUOTO)
        variabile(
            "temperatura",
            "i2",
            ("time", "y", "x"),
            pieno,
            {
                "long_name": "Temperatura superficiale del mare",
                "standard_name": "sea_surface_skin_temperature",
                "units": "degree_Celsius",
                "grid_mapping": "crs",
                "scale_factor": 0.01,
            },
            zlib=True,
            complevel=9,
            chunksizes=(1, RIGHE, COLONNE),
            fill_value=VUOTO,
        )
        if scarto is not None:
            variabile(
                "correzione_satellite",
                "f4",
                ("time",),
                scarto,
                {"long_name": "Gradi aggiunti per la taratura del satellite", "units": "K"},
            )
        variabile(
            "satellite",
            "i1",
            ("time",),
            tavola.satellite.to_numpy("i1"),
            {"long_name": "Landsat", "units": "1"},
        )
        variabile(
            "crs",
            "i4",
            (),
            0,
            {
                "grid_mapping_name": "transverse_mercator",
                "epsg_code": "EPSG:32633",
                "semi_major_axis": 6378137.0,
                "inverse_flattening": 298.257223563,
                "latitude_of_projection_origin": 0.0,
                "longitude_of_central_meridian": 15.0,
                "false_easting": 500000.0,
                "false_northing": 0.0,
                "scale_factor_at_central_meridian": 0.9996,
            },
        )


def leggi_quadrati(file):
    with Dataset(file) as d:
        d.set_auto_maskandscale(False)
        cubo = d["temperatura"][:][:, quadrati()].astype(float)
    return np.where(cubo == VUOTO, np.nan, cubo)


def prove():
    """Quanto reggono i confini e quanto spiegano, da ricava_mare.py."""
    return json.loads(
        (QUI.parent / "dati" / "temperatura" / "zone_mare_prove.json").read_text(encoding="utf-8")
    )
