"""Praterie marine dalla raccolta europea EMODnet Seabed Habitats (variabile "seagrass cover", edizione 2025, CC BY 4.0)."""

import json, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LAV = Path(__file__).resolve().parent / "_lavoro"
LAV.mkdir(exist_ok=True)
U = "https://ows.emodnet-seabedhabitats.eu/geoserver/emodnet_view/wfs?"


def pagina(i, n=1000):
    q = dict(
        service="WFS",
        version="2.0.0",
        request="GetFeature",
        typeNames="emodnet_view:seagrass_eov_poly_2025",
        outputFormat="application/json",
        srsName="EPSG:4326",
        bbox="37.72,12.28,38.00,12.60,urn:ogc:def:crs:EPSG::4326",
        count=n,
        startIndex=i,
        sortBy="objectid",
    )
    for k in range(3):
        try:
            return json.loads(
                urllib.request.urlopen(
                    urllib.request.Request(
                        U + urllib.parse.urlencode(q), headers={"User-Agent": "static-map-builder/1.0"}
                    ),
                    timeout=45,
                ).read()
            )
        except Exception as e:
            err = e
    raise err


p = pagina(0)
tot = p.get("numberMatched") or p.get("totalFeatures")
print("poligoni dichiarati", tot)
F = p["features"]
with ThreadPoolExecutor(4) as ex:
    for q in ex.map(pagina, range(1000, int(tot), 1000)):
        F += q["features"]
V = {f["properties"]["objectid"]: f for f in F}
print("scaricati", len(F), "distinti", len(V))
(LAV / "posidonia_emodnet.json").write_text(
    json.dumps(dict(type="FeatureCollection", features=list(V.values()))), encoding="utf-8"
)
