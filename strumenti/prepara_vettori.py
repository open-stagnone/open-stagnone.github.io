"""Vettori della mappa: riserva, saline, isole, canali e siti storici da OpenStreetMap (ODbL), piu' le bocche della laguna."""

import json
from pathlib import Path
import geopandas as gpd
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize, unary_union

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
E = json.loads((QUI / "_lavoro/osm.json").read_text(encoding="utf-8"))["elements"]


def geom(e):
    if e["type"] == "way":
        p = [(q["lon"], q["lat"]) for q in e["geometry"]]
        return Polygon(p) if len(p) > 3 and p[0] == p[-1] and "waterway" not in e["tags"] else LineString(p)
    L = {"outer": [], "inner": []}
    for m in e.get("members", []):
        if m["type"] == "way" and m.get("geometry"):
            L["inner" if m.get("role") == "inner" else "outer"].append(
                LineString([(q["lon"], q["lat"]) for q in m["geometry"]])
            )
    a = unary_union(list(polygonize(unary_union(L["outer"])))) if L["outer"] else None
    b = unary_union(list(polygonize(unary_union(L["inner"])))) if L["inner"] else None
    return a.difference(b) if a and b else a


def scrivi(nome, righe, cartella=DATI, toll=1.0):
    g = gpd.GeoDataFrame(righe, crs=4326).to_crs(32633)
    g = g[~g.geometry.is_empty & g.geometry.notna()]
    g.geometry = g.geometry.make_valid().simplify(toll)
    g = g.to_crs(4326)
    g.geometry = g.geometry.set_precision(1e-6)
    g.to_file(cartella / f"{nome}.geojson", driver="GeoJSON")
    print(nome, len(g), round((cartella / f"{nome}.geojson").stat().st_size / 1e3), "kB")


t = lambda e, k: e["tags"].get(k, "")
scrivi(
    "riserva", [dict(nome=t(e, "name"), geometry=geom(e)) for e in E if t(e, "boundary") == "protected_area"]
)
scrivi("saline", [dict(nome=t(e, "name"), geometry=geom(e)) for e in E if t(e, "landuse") == "salt_pond"])
scrivi(
    "isole",
    [
        dict(
            nome={
                "Isola Grande": "Isola Lunga (Isola Grande)",
                "Isola San Pantaleo": "Mozia (San Pantaleo)",
            }.get(t(e, "name"), t(e, "name")),
            geometry=geom(e),
        )
        for e in E
        if t(e, "place") in ("islet", "island") and t(e, "name") != "Isola di Sicilia"
    ],
)
scrivi(
    "canali",
    [
        dict(nome=t(e, "name"), tipo=t(e, "waterway"), geometry=geom(e))
        for e in E
        if t(e, "waterway") in ("canal", "ditch", "drain")
    ],
)
SITI = {
    "kothon temple": "Tempio del Kothon",
    "insula romana": "Insula romana di Lilibeo",
    "Zona Industriale": "Zona industriale antica",
    "Necropoli": "Necropoli di Mozia",
    "Mozia": "Mozia, città fenicia",
}
scrivi(
    "siti_storici",
    [
        dict(nome=SITI.get(t(e, "name"), t(e, "name")), geometry=geom(e).representative_point())
        for e in E
        if t(e, "historic") and t(e, "name") and geom(e) is not None
    ],
)
P = {
    "N": (276490, 4198420, "Bocca Nord"),
    "A": (275425, 4196790, "Canale di Altavilla"),
    "S": (274700, 4190300, "Bocca Sud"),
}
g = gpd.GeoDataFrame([dict(id=k, nome=v[2], geometry=Point(v[:2])) for k, v in P.items()], crs=32633).to_crs(
    4326
)
g.to_file(DATI / "ingressi.geojson", driver="GeoJSON")
