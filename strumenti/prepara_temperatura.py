"""Temperatura superficiale della laguna dal 2013 a oggi: una serie per ogni settore e per ogni cella da 90 metri.

Metodo:
1. di ogni passaggio Landsat 8 o 9 si tengono i pixel d'acqua senza nubi, ombre e cirri, ad almeno 100 metri dalla riva;
2. i pixel da 30 metri si mediano in celle da 90, vicine alla risoluzione vera del sensore termico (100 metri);
3. un passaggio entra nella serie se si vede almeno il 70% della laguna e la meta' del mare di confronto;
4. si scartano i passaggi in cui mare e laguna sono insieme molto lontani dal ciclo medio dell'anno: sono nubi sottili che
   la maschera non ha riconosciuto;
5. in laguna si scartano le singole celle molto piu' fredde del loro solito scarto dal resto dell'acqua: sono bordi di
   nube;
6. il valore di un settore e' la mediana delle sue celle ad almeno 200 metri dalla riva: piu' vicino, di giorno, la terra
   calda puo' alzare la misura di qualche decimo.

La costa e' quella di OpenStreetMap; le saline e le isole sono escluse. Prima serve scarica_landsat.py.

Scrive in dati/temperatura/:
    serie.json          passaggi, settori e mediane, per la sezione Analisi del sito
    celle.bin.gz        la stessa serie per ogni cella, in decimi di grado
    settori.geojson     i confini dei settori
    temperatura_settori.csv e temperatura_celle.nc, da scaricare
"""

import gzip
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from affine import Affine
from rasterio.features import geometry_mask
from shapely.geometry import Polygon, box

import raster_web
from prepara_fondale import coste
from scarica_landsat import COLONNE, LAVORO, PASSO, RIGHE, X0, Y1

DATI = Path(__file__).resolve().parents[1] / "dati"
USCITA = DATI / "temperatura"
UTM = 32633
RIVA = 100  # metri: piu' vicino il sensore mescola acqua e terra
SICURA = 200  # metri: da qui in poi il calore della terra non si sente quasi piu', e si calcolano le mediane
CELLA = 90
K = CELLA // PASSO
VUOTO = -32768
LAGUNA_MINIMA, MARE_MINIMO = 0.7, 0.5

# Punta dello Stagnone e Punta Palermo: la barriera di Posidonia fra i due bacini segue questa linea.
BARRIERA = ((12.4466, 37.8436), (12.4648, 37.8413))
NORD, CENTRO, MOZIA = 4196050, 4193550, 277200  # confini fra i settori, coordinate UTM 33N
SETTORI = {
    "laguna": ("Tutta la laguna", "I due bacini, senza saline"),
    "nord": ("Nord", "Dietro la Bocca Nord e San Teodoro"),
    "atolli": ("Atolli", "Fra Isola Lunga, Santa Maria e Mozia"),
    "est": ("Est", "Fra Mozia, San Leonardo e le saline"),
    "centro": ("Centro", "Da Mozia alla barriera di Posidonia"),
    "sud": ("Bacino sud", "Dalla barriera alla Bocca Sud e a Marsala"),
    "mare": ("Mare a ovest", "Davanti a Isola Lunga, da 300 metri a 2 chilometri dalla riva"),
}


def confini():
    """I settori: mezze fasce della laguna fra linee semplici, facili da rifare con qualsiasi programma."""
    mare, laguna = coste().to_crs(UTM)
    saline = gpd.read_file(DATI / "saline.geojson").to_crs(UTM).geometry.buffer(15).union_all()
    # Tolte le saline restano strisce sottili lungo gli argini: si tiene solo lo specchio d'acqua vero.
    laguna = laguna.difference(saline).buffer(-25).buffer(25)
    laguna = max(getattr(laguna, "geoms", [laguna]), key=lambda g: g.area)
    a, b = gpd.GeoSeries(gpd.points_from_xy(*zip(*BARRIERA)), crs=4326).to_crs(UTM)
    pendenza = (b.y - a.y) / (b.x - a.x)
    basso = Polygon(
        [(x, a.y + pendenza * (x - a.x)) for x in (270000, 282000)] + [(282000, 4180000), (270000, 4180000)]
    )
    alto = laguna.difference(basso)
    centrale = alto.intersection(box(0, CENTRO, 1e6, NORD))
    return {
        "laguna": laguna,
        "nord": alto.intersection(box(0, NORD, 1e6, 5e6)),
        "atolli": centrale.intersection(box(0, 0, MOZIA, 5e6)),
        "est": centrale.intersection(box(MOZIA, 0, 1e6, 5e6)),
        "centro": alto.intersection(box(0, 0, 1e6, CENTRO)),
        "sud": laguna.intersection(basso),
        "mare": mare.buffer(-300).intersection(box(272500, CENTRO, 275500, NORD)),
    }, mare


def a_blocchi(valori, buoni):
    """Media dei pixel buoni in ogni cella da 90 metri: ne servono almeno cinque su nove."""
    forma = (RIGHE // K, K, COLONNE // K, K)
    quanti = buoni.reshape(forma).sum((1, 3))
    somma = np.where(buoni, valori, 0).reshape(forma).sum((1, 3))
    return np.where(quanti >= 5, somma / np.maximum(quanti, 1), np.nan)


def leggi(file, acqua):
    """Temperatura e incertezza di un passaggio, in gradi, sulle celle da 90 metri."""
    d = np.load(file)
    temperatura = d["temperatura"] * 0.00341802 + 149 - 273.15
    buoni = acqua & (d["temperatura"] > 0) & ((d["maschera"] & 63) == 0)
    incertezza = d["incertezza"][buoni & (d["incertezza"] > 0)]
    return (
        pd.Timestamp(str(d["quando"])).tz_localize(None).round("s"),
        int(d["satellite"]),
        a_blocchi(temperatura, buoni),
        float(np.median(incertezza)) / 100 if len(incertezza) else np.nan,
    )


def ciclo_medio(quando, valori):
    """Lo scarto di ogni passaggio dal ciclo dell'anno, descritto con due armoniche."""
    w = 2 * np.pi * quando.dt.dayofyear.to_numpy() / 365.25
    base = np.c_[np.ones(len(w)), np.cos(w), np.sin(w), np.cos(2 * w), np.sin(2 * w)]
    c, *_ = np.linalg.lstsq(base, valori, rcond=None)
    scarto = valori - base @ c
    return scarto / (1.4826 * np.median(np.abs(scarto)))


def togli_nubi(cubo, dentro):
    """I bordi di nube sfuggiti alla maschera: celle della laguna troppo fredde rispetto al loro scarto abituale."""
    laguna = cubo[:, dentro]
    scarto = laguna - np.nanmedian(laguna, axis=1, keepdims=True)
    solito = np.nanmedian(scarto, axis=0)
    ampiezza = 1.4826 * np.nanmedian(np.abs(scarto - solito), axis=0)
    nube = scarto < solito - np.maximum(1.8, 5 * ampiezza)
    cubo[:, dentro] = np.where(nube, np.nan, laguna)
    return int(nube.sum()), int(np.isfinite(laguna).sum())


def serie(zone, acqua, dentro):
    file = sorted(LAVORO.glob("L*.npz"))
    with ThreadPoolExecutor(6) as gruppo:
        letti = sorted(gruppo.map(lambda f: (*leggi(f, acqua), f.stem), file), key=lambda p: p[0])
    cubo = np.stack([p[2] for p in letti])
    print("celle scartate per bordi di nube: %d su %d" % togli_nubi(cubo, dentro))
    tabella = pd.DataFrame({"quando": [p[0] for p in letti], "satellite": [p[1] for p in letti]})
    tabella["incertezza"] = [p[3] for p in letti]
    tabella["scena"] = [re.sub(r"_02_T1$", "", p[4]) for p in letti]
    for nome, dove in zone.items():
        dentro = cubo[:, dove]
        quota = np.isfinite(dentro).mean(1)
        mediana = np.array([np.nanmedian(r) if np.isfinite(r).any() else np.nan for r in dentro])
        tabella[nome] = np.where(quota >= 0.5, mediana, np.nan)
        if nome in ("laguna", "mare"):
            tabella[f"vista_{nome}"] = quota
    tieni = (tabella.vista_laguna >= LAGUNA_MINIMA) & (tabella.vista_mare >= MARE_MINIMO)
    print(f"passaggi letti {len(tabella)}, con laguna e mare in vista {tieni.sum()}", end=", ")
    tabella, cubo = tabella[tieni].reset_index(drop=True), cubo[tieni.to_numpy()]
    fuori = (ciclo_medio(tabella.quando, tabella.mare).abs() > 3.5) & (
        ciclo_medio(tabella.quando, tabella.laguna).abs() > 3.5
    )
    print("nubi sottili", tabella.scena[fuori].tolist())
    return tabella[~fuori].reset_index(drop=True), cubo[~fuori.to_numpy()]


def scrivi_celle(cubo, posti):
    decimi = np.where(np.isfinite(cubo), np.round(cubo * 10), VUOTO).astype("<i2")
    righe, colonne = np.nonzero(posti)
    with open(USCITA / "celle.bin.gz", "wb") as f:
        with gzip.GzipFile(filename="", fileobj=f, mode="wb", compresslevel=9, mtime=0) as z:
            z.write(np.ascontiguousarray(decimi[:, righe, colonne].T).tobytes())
    return (righe * (COLONNE // K) + colonne).tolist()


def scrivi_netcdf(tabella, cubo):
    import xarray as xr

    est = X0 + CELLA * (np.arange(cubo.shape[2]) + 0.5)
    nord = Y1 - CELLA * (np.arange(cubo.shape[1]) + 0.5)
    d = xr.Dataset(
        {
            "temperatura": (
                ("time", "y", "x"),
                cubo.astype("f4"),
                {
                    "long_name": "Temperatura superficiale dell'acqua",
                    "standard_name": "sea_surface_skin_temperature",
                    "units": "degree_Celsius",
                    "grid_mapping": "crs",
                },
            ),
            "incertezza": (
                "time",
                tabella.incertezza.to_numpy("f4"),
                {"long_name": "Incertezza mediana dichiarata dal prodotto (ST_QA)", "units": "K"},
            ),
            "satellite": (
                "time",
                tabella.satellite.to_numpy("i1"),
                {"long_name": "Landsat 8 oppure 9", "units": "1"},
            ),
            "crs": (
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
            ),
        },
        coords={
            "time": tabella.quando.to_numpy("datetime64[ns]"),
            "y": ("y", nord, {"standard_name": "projection_y_coordinate", "units": "m"}),
            "x": ("x", est, {"standard_name": "projection_x_coordinate", "units": "m"}),
        },
        attrs={
            "Conventions": "CF-1.8",
            "title": "Temperatura superficiale dello Stagnone di Marsala, Landsat 8 e 9",
            "institution": "Open Stagnone",
            "source": "Landsat Collection 2 livello 2, traccia 190/034, U.S. Geological Survey",
            "license": "CC BY 4.0",
            "references": "https://open-stagnone.github.io",
            "comment": "Celle da 90 metri a oltre 100 metri dalla riva. Temperatura della pelle dell'acqua, ore 11:45 circa.",
        },
    )
    piccoli = {
        "temperatura": {
            "dtype": "i2",
            "scale_factor": 0.01,
            "_FillValue": VUOTO,
            "zlib": True,
            "complevel": 9,
        },
        "time": {"units": "seconds since 2013-01-01", "calendar": "standard", "dtype": "i4"},
    }
    d.to_netcdf(USCITA / "temperatura_celle.nc", engine="netcdf4", encoding=piccoli)


def main():
    USCITA.mkdir(exist_ok=True)
    forme, mare = confini()
    griglia = Affine(PASSO, 0, X0, 0, -PASSO, Y1)

    def pixel(forma):
        return geometry_mask([forma], (RIGHE, COLONNE), griglia, invert=True)

    acqua = pixel(forme["laguna"].buffer(-RIVA)) | pixel(mare.buffer(-RIVA))
    larga = Affine(CELLA, 0, X0, 0, -CELLA, Y1)
    piene = np.isfinite(a_blocchi(np.zeros(acqua.shape), acqua))
    lontane = forme["laguna"].buffer(-SICURA).union(mare.buffer(-SICURA))
    zone = {
        nome: piene & geometry_mask([forma.intersection(lontane)], piene.shape, larga, invert=True)
        for nome, forma in forme.items()
    }
    zone["laguna"] = np.any([zone[n] for n in ("nord", "atolli", "est", "centro", "sud")], axis=0)
    dentro = piene & geometry_mask([forme["laguna"]], piene.shape, larga, invert=True)
    tabella, cubo = serie(zone, acqua, dentro)
    if not len(tabella):
        raise SystemExit("Nessun passaggio utile: lancia prima scarica_landsat.py")
    posti = np.isfinite(cubo).sum(0) >= 0.3 * len(cubo)
    cubo = np.where(posti, cubo, np.nan)
    celle = scrivi_celle(cubo, posti)
    scrivi_netcdf(tabella, cubo)

    quali = list(SETTORI)
    csv = tabella[["quando", "satellite", "scena", "vista_laguna", "incertezza", *quali]].round(2)
    csv = csv.rename(columns={"quando": "data_utc", "vista_laguna": "quota_laguna_visibile"})
    csv = csv.rename(columns={"incertezza": "incertezza_k"} | {n: f"{n}_c" for n in quali})
    csv.to_csv(
        USCITA / "temperatura_settori.csv", index=False, encoding="utf-8", date_format="%Y-%m-%dT%H:%M:%S"
    )

    nx, ny = COLONNE // K, RIGHE // K
    poligoni = raster_web.polinomi(X0, Y1, CELLA, nx, ny)
    settori = [
        {"id": n, "nome": SETTORI[n][0], "dove": SETTORI[n][1], "celle": int((zone[n] & posti).sum())}
        for n in quali
    ]
    # Il nome di un settore va nel punto piu' lontano dai suoi bordi.
    centri = shapely.get_point(shapely.maximum_inscribed_circle([forme[n] for n in quali], 20), 0)
    nomi = gpd.GeoSeries(centri, crs=UTM).to_crs(4326)
    mappa = gpd.GeoDataFrame(
        {
            "id": quali,
            "nome": [SETTORI[n][0] for n in quali],
            "ettari": [round(forme[n].area / 1e4) for n in quali],
            "lon": [round(p.x, 5) for p in nomi],
            "lat": [round(p.y, 5) for p in nomi],
        },
        geometry=[forme[n].simplify(4) for n in quali],
        crs=UTM,
    ).to_crs(4326)
    mappa.geometry = mappa.geometry.set_precision(1e-6)
    (USCITA / "settori.geojson").unlink(missing_ok=True)
    mappa.to_file(USCITA / "settori.geojson", driver="GeoJSON")

    contenuto = {
        "ultimo": tabella.quando.max().strftime("%Y-%m-%d"),
        "calcolato": datetime.now().strftime("%Y-%m-%d"),
        "griglia": {"nx": nx, "ny": ny, "lato": CELLA, **poligoni, "celle": celle},
        "settori": settori,
        "quando": tabella.quando.dt.strftime("%Y-%m-%d").tolist(),
        "satellite": tabella.satellite.tolist(),
        "valori": {n: [None if np.isnan(v) else round(float(v), 2) for v in tabella[n]] for n in quali},
    }
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    (USCITA / "serie.json").write_text(testo, encoding="utf-8")
    print(f"passaggi {len(tabella)}, dal {tabella.quando.min():%d/%m/%Y} al {tabella.quando.max():%d/%m/%Y}")
    print("celle", len(celle), {s["id"]: s["celle"] for s in settori})
    for f in sorted(USCITA.iterdir()):
        print(f"{f.name}: {f.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
