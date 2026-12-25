"""Praterie di Posidonia: carta nazionale ISPRA distribuita da EMODnet, ritagliata sullo Stagnone.

I poligoni di mosaico compaiono due volte nella fonte, come praterie vive e come praterie morte: qui una volta sola.
Il campo "dove" distingue i ciuffi della laguna dalle grandi praterie in mare aperto, che sulla mappa restano tenui.
"""

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
from shapely.geometry import box

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
AREA = (12.29, 37.73, 12.59, 37.99)
NOMI = {
    "Mosaico di praterie a Posidonia oceanica vive e morte": "Mosaico di praterie vive e morte",
    "Prateria a Posidonia oceanica su matte": "Prateria su matte (strati di vecchie radici)",
    "Prateria a Posidonia oceanica": "Prateria",
}


def leggi():
    elementi = json.loads((QUI / "_lavoro/posidonia_emodnet.json").read_text(encoding="utf-8"))["features"]
    g = gpd.GeoDataFrame.from_features(elementi, crs=4326)[["geometry", "hab_origin"]].to_crs(32633)
    g.geometry = g.geometry.make_valid()
    centri = g.geometry.centroid
    impronta = (
        centri.x.round(1).astype(str)
        + "_"
        + centri.y.round(1).astype(str)
        + "_"
        + g.area.round(0).astype(str)
    )
    return g[~impronta.duplicated()]


def in_laguna(g):
    """In laguna i pezzi sono piccoli e stanno dentro l'area disegnata dalla carta regionale degli habitat."""
    habitat = gpd.read_file(DATI / "habitat.geojson").to_crs(32633)
    laguna = habitat[habitat.classe.isin(["laguna", "posidonia"])].geometry.buffer(100).union_all()
    return g.geometry.representative_point().within(laguna) & (g.area < 2e5)


def main():
    g = leggi()
    ritaglio = gpd.GeoSeries([box(*AREA)], crs=4326).to_crs(32633).iloc[0]
    g.geometry = g.geometry.intersection(ritaglio).simplify(2.0)
    g = g[~g.geometry.is_empty & (g.area > 25)].explode(index_parts=False)
    g = g[(g.geometry.type == "Polygon") & (g.area > 25)].copy()
    g["nome"] = g.hab_origin
    for lungo, breve in NOMI.items():
        g["nome"] = g.nome.str.replace(lungo, breve)
    g["dove"] = np.where(in_laguna(g), "laguna", "mare")
    ettari = (g.area.groupby(g.dove).sum() / 1e4).round().astype(int).to_dict()
    print("poligoni", g.dove.value_counts().to_dict(), "| ettari", ettari)
    o = g[["dove", "nome", "geometry"]].to_crs(4326)
    o.geometry = o.geometry.set_precision(1e-5)
    o = o[~o.geometry.is_empty]
    f = DATI / "praterie.geojson"
    f.unlink(missing_ok=True)
    o.to_file(f, driver="GeoJSON", COORDINATE_PRECISION=5)
    print("peso", round(f.stat().st_size / 1e3), "kB")


if __name__ == "__main__":
    main()
