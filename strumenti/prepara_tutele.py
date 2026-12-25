"""Siti Natura 2000 e qualita' delle acque di balneazione: dati dell'Agenzia europea dell'ambiente, distribuiti da EMODnet Human Activities (CC BY 4.0). Scarica e prepara."""

import json, urllib.parse, urllib.request
from pathlib import Path
import geopandas as gpd, pandas as pd

DATI = Path(__file__).resolve().parents[1] / "dati"


def leggi(strato):
    q = dict(
        service="WFS",
        version="1.1.0",
        request="GetFeature",
        typeName=f"emodnet:{strato}",
        outputFormat="application/json",
        srsName="EPSG:4326",
        bbox="12.40,37.80,12.51,37.92,EPSG:4326",
    )
    r = urllib.request.Request(
        "https://ows.emodnet-humanactivities.eu/wfs?" + urllib.parse.urlencode(q),
        headers={"User-Agent": "static-map-builder/1.0"},
    )
    return gpd.GeoDataFrame.from_features(
        json.loads(urllib.request.urlopen(r, timeout=50).read())["features"], crs=4326
    )


n = leggi("natura2000areas")
n = n[n.sitecode.isin(["ITA010001", "ITA010021", "ITA010026", "ITA010028"])].copy()
n["nome"] = n.sitename.str.replace("Fondali dell'isola dello", "Fondali dello")
n["codice"] = n.sitecode
n["tipo"] = n.sitetype.map(
    {
        "A": "Protezione speciale per gli uccelli",
        "B": "Conservazione speciale degli habitat",
        "C": "Uccelli e habitat",
    }
)
n["ettari"] = n.area_ha.astype(int)
n = n.to_crs(32633)
n.geometry = n.geometry.make_valid().simplify(4.0)
n = n.sort_values("ettari", ascending=False).to_crs(4326)
n[["codice", "nome", "tipo", "ettari", "geometry"]].to_file(
    DATI / "natura2000.geojson", driver="GeoJSON", COORDINATE_PRECISION=5
)
print(n[["codice", "nome", "tipo", "ettari"]].to_string(index=False))
b = leggi("bathingwaters")
b["anno"] = b.year.astype(int)
b["giudizio"] = (
    b["class"]
    .str.extract(r"(\d)")[0]
    .map({"1": "Eccellente", "2": "Buona", "3": "Sufficiente", "4": "Scarsa"})
    .fillna("Non classificata")
)
u = b.sort_values("anno").groupby("bwid").tail(1).copy()


def nome(t):
    t = t.title().replace("S.Teodoro", "San Teodoro").replace(" Mt ", " m ").replace("Mt.", "m ")
    return " ".join(
        (
            w.lower()
            if w.lower()
            in ("di", "del", "della", "dalla", "dal", "a", "da", "e", "m", "la", "al", "dello", "delle")
            and i
            else w
        )
        for i, w in enumerate(t.split())
    )


u["nome"] = u.bwname.map(nome)
u["anni_eccellenti"] = (
    u.bwid.map(b[b.giudizio == "Eccellente"].groupby("bwid").anno.nunique()).fillna(0).astype(int)
)
u["anni_osservati"] = u.bwid.map(b.groupby("bwid").anno.nunique())
u[["nome", "giudizio", "anno", "anni_eccellenti", "anni_osservati", "geometry"]].to_file(
    DATI / "balneazione.geojson", driver="GeoJSON", COORDINATE_PRECISION=5
)
print(u[["nome", "giudizio", "anno", "anni_eccellenti", "anni_osservati"]].to_string(index=False))
for f in ("natura2000", "balneazione"):
    print(f, round((DATI / f"{f}.geojson").stat().st_size / 1e3), "kB")
