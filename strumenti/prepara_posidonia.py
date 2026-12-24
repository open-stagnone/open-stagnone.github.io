"""Strato delle praterie: carta nazionale ISPRA distribuita da EMODnet, ritagliata sullo Stagnone. I poligoni di mosaico compaiono due volte nella fonte (praterie vive e morte): qui una sola."""

import json
from pathlib import Path
import geopandas as gpd, numpy as np
from shapely.geometry import box

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
g = gpd.GeoDataFrame.from_features(
    json.loads((QUI / "_lavoro/posidonia_emodnet.json").read_text(encoding="utf-8"))["features"], crs=4326
)[["geometry", "hab_origin"]].to_crs(32633)
g.geometry = g.geometry.make_valid()
c = g.geometry.centroid
g = g[
    ~(
        c.x.round(1).astype(str) + "_" + c.y.round(1).astype(str) + "_" + g.area.round(0).astype(str)
    ).duplicated()
]
v = gpd.GeoSeries([box(12.29, 37.73, 12.59, 37.99)], crs=4326).to_crs(32633).iloc[0]
g.geometry = g.geometry.intersection(v).simplify(2.0)
g = g[~g.geometry.is_empty & (g.area > 25)].explode(index_parts=False)
g = g[g.geometry.type == "Polygon"]
g = g[g.area > 25]
g["tipo"] = np.where(g.hab_origin.str.startswith("Mosaico"), "mosaico", "prateria")
g["nome"] = (
    g.hab_origin.str.replace(
        "Mosaico di praterie a Posidonia oceanica vive e morte", "Mosaico di praterie vive e morte"
    )
    .str.replace("Prateria a Posidonia oceanica su matte", "Prateria su matte (strati di vecchie radici)")
    .str.replace("Prateria a Posidonia oceanica", "Prateria")
)
print(
    "poligoni",
    len(g),
    "| ettari per tipo",
    {k: round(v / 1e4) for k, v in g.area.groupby(g.tipo).sum().items()},
)
o = g[["tipo", "nome", "geometry"]].to_crs(4326)
o.geometry = o.geometry.set_precision(1e-5)
o = o[~o.geometry.is_empty]
f = DATI / "praterie.geojson"
f.unlink(missing_ok=True)
o.to_file(f, driver="GeoJSON", COORDINATE_PRECISION=5)
print("peso", round(f.stat().st_size / 1e3), "kB")
