"""La linea di costa di OpenStreetMap (ODbL): da qui vengono la laguna e il mare usati in tutti i conti.

Sta ferma in costa.geojson, cosi' i risultati non cambiano ogni volta che qualcuno corregge la mappa. Per rifarla:

    python costa.py

Poi vanno rilanciati prepara_temperatura.py --soglie, mappe_termiche.py e prepara_fondale.py.

Il mare fino a Birgi e oltre Capo Lilibeo, che serve solo alla temperatura, sta a parte in costa_larga.geojson: cosi'
allargare l'area non ha toccato niente di quello che c'era gia'. Per rifare solo questo:

    python costa.py larga

Le mappe arrivano ancora piu' in la', fino a Favignana, Levanzo e Trapani: per loro c'e' costa_egadi.geojson.

    python costa.py egadi
"""

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import shapely
from shapely.geometry import LineString, Point, box
from shapely.ops import polygonize, unary_union

COSTA = Path(__file__).resolve().parent / "costa.geojson"
LARGA = COSTA.with_name("costa_larga.geojson")
EGADI = COSTA.with_name("costa_egadi.geojson")
OVERPASS = "https://overpass-api.de/api/interpreter"

# Le due aperture verso il mare: la laguna si ferma qui. Le linee finiscono un poco dentro la terra.
BOCCHE = (
    [(12.4549, 37.9046), (12.4593, 37.9080)],
    [(12.4462, 37.8447), (12.4450, 37.8207)],
)


def coste():
    """Mare e laguna, in Web Mercator."""
    return gpd.read_file(COSTA).to_crs(3857).geometry


def costa_larga():
    """Tutto il mare da Birgi a Capo Lilibeo, in Web Mercator."""
    return gpd.read_file(LARGA).to_crs(3857).geometry.iloc[0]


def costa_egadi():
    """Tutto il mare da Capo Lilibeo a Trapani, con Favignana e Levanzo, in Web Mercator."""
    return gpd.read_file(EGADI).to_crs(3857).geometry.iloc[0]


def linee(sud, ovest, nord, est):
    """Le linee di costa in un riquadro di gradi."""
    domanda = f'[out:json][timeout:40];way["natural"="coastline"]({sud},{ovest},{nord},{est});out geom;'
    corpo = urllib.parse.urlencode({"data": domanda}).encode()
    richiesta = urllib.request.Request(OVERPASS, corpo, {"User-Agent": "static-map-builder/1.0"})
    vie = json.loads(urllib.request.urlopen(richiesta, timeout=60).read())["elements"]
    return [LineString([(p["lon"], p["lat"]) for p in v["geometry"]]) for v in vie] + [
        LineString(b) for b in BOCCHE
    ]


def scrivi_mare(file, ovest, sud, est, nord):
    pezzi = polygonize(
        unary_union(
            [*linee(sud - 0.01, ovest - 0.005, nord + 0.01, est + 0.005), box(ovest, sud, est, nord).exterior]
        )
    )
    mare = next(p for p in pezzi if p.contains(Point(12.40, 37.86)))
    file.unlink(missing_ok=True)
    forma = gpd.GeoDataFrame({"nome": ["mare"]}, geometry=[shapely.set_precision(mare, 1e-6)], crs=4326)
    forma.to_file(file, driver="GeoJSON", COORDINATE_PRECISION=6)
    print(file.stem, round(file.stat().st_size / 1e3), "kB,", len(mare.interiors), "isole e scogli")


def main():
    if sys.argv[1:] == ["larga"]:
        return scrivi_mare(LARGA, 12.365, 37.765, 12.555, 37.975)
    if sys.argv[1:] == ["egadi"]:
        return scrivi_mare(EGADI, 12.205, 37.755, 12.555, 38.085)
    pezzi = list(
        polygonize(
            unary_union([*linee(37.775, 12.38, 37.935, 12.54), box(12.385, 37.785, 12.535, 37.93).exterior])
        )
    )
    scelti = [next(p for p in pezzi if p.contains(Point(q))) for q in ((12.40, 37.86), (12.46, 37.872))]
    forme = gpd.GeoDataFrame({"nome": ["mare", "laguna"]}, geometry=scelti, crs=4326)
    forme.geometry = shapely.set_precision(forme.geometry.to_numpy(), 1e-7)
    COSTA.unlink(missing_ok=True)
    forme.to_file(COSTA, driver="GeoJSON", COORDINATE_PRECISION=7)
    print("mare e laguna,", round(COSTA.stat().st_size / 1e3), "kB")


if __name__ == "__main__":
    main()
