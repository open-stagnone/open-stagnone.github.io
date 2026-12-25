"""Vettori della mappa da OpenStreetMap (ODbL): saline, isole e canali. In piu' le bocche della laguna.

Il confine della riserva e gli habitat vengono invece dalla Regione: vedi prepara_regione.py.
"""

import json
from pathlib import Path

import geopandas as gpd
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize, unary_union

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
ISOLE = {"Isola Grande": "Isola Lunga (Isola Grande)", "Isola San Pantaleo": "Mozia (San Pantaleo)"}
BOCCHE = {  # posizioni indicative, in UTM 33N; misure da Ingrassia, Nasello e Ciraolo, 2024
    "N": (276490, 4198420, "Bocca Nord", "400 m × 0,30 m", "larghezza e profondità media"),
    "A": (275425, 4196790, "Canale di Altavilla", "Da misurare", "attraversa il nord di Isola Lunga"),
    "S": (274700, 4190300, "Bocca Sud", "2.900 m × 1–1,5 m", "larghezza e profondità"),
}


def geometria(elemento):
    if elemento["type"] == "way":
        punti = [(p["lon"], p["lat"]) for p in elemento["geometry"]]
        chiusa = len(punti) > 3 and punti[0] == punti[-1] and "waterway" not in elemento["tags"]
        return Polygon(punti) if chiusa else LineString(punti)
    linee = {"outer": [], "inner": []}
    for membro in elemento.get("members", []):
        if membro["type"] == "way" and membro.get("geometry"):
            ruolo = "inner" if membro.get("role") == "inner" else "outer"
            linee[ruolo].append(LineString([(p["lon"], p["lat"]) for p in membro["geometry"]]))
    fuori, dentro = (
        unary_union(list(polygonize(unary_union(v)))) if v else None for v in (linee["outer"], linee["inner"])
    )
    return fuori.difference(dentro) if fuori and dentro else fuori


def scrivi(nome, righe):
    g = gpd.GeoDataFrame(righe, crs=4326).to_crs(32633)
    g = g[~g.geometry.is_empty & g.geometry.notna()]
    g.geometry = g.geometry.make_valid().simplify(1.0)
    g = g.to_crs(4326)
    g.geometry = g.geometry.set_precision(1e-6)
    f = DATI / f"{nome}.geojson"
    g.to_file(f, driver="GeoJSON")
    print(nome, len(g), round(f.stat().st_size / 1e3), "kB")


def main():
    elementi = json.loads((QUI / "_lavoro/osm.json").read_text(encoding="utf-8"))["elements"]

    def con(chiave, *valori):
        return [e for e in elementi if e["tags"].get(chiave, "") in valori]

    def nome(elemento):
        return elemento["tags"].get("name", "")

    scrivi("saline", [dict(nome=nome(e), geometry=geometria(e)) for e in con("landuse", "salt_pond")])
    isole = [e for e in con("place", "islet", "island") if nome(e) != "Isola di Sicilia"]
    scrivi("isole", [dict(nome=ISOLE.get(nome(e), nome(e)), geometry=geometria(e)) for e in isole])
    canali = con("waterway", "canal", "ditch", "drain")
    scrivi("canali", [dict(nome=nome(e), tipo=e["tags"]["waterway"], geometry=geometria(e)) for e in canali])
    bocche = [
        dict(id=k, nome=n, misura=m, nota=t, geometry=Point(x, y)) for k, (x, y, n, m, t) in BOCCHE.items()
    ]
    bocche = gpd.GeoDataFrame(bocche, crs=32633).to_crs(4326)
    bocche.geometry = bocche.geometry.set_precision(1e-6)
    (DATI / "ingressi.geojson").unlink(missing_ok=True)
    bocche.to_file(DATI / "ingressi.geojson", driver="GeoJSON")


if __name__ == "__main__":
    main()
