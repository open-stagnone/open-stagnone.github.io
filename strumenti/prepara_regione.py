"""Riserva (zone A e B) e habitat protetti, dai file scaricati con scarica_regione.py.

Le dodici voci della carta regionale sono riunite in sei classi leggibili; il codice europeo resta in ogni poligono.
"""

import json
from pathlib import Path

import geopandas as gpd

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
AREA = (274000, 4188000, 280500, 4200500)  # Stagnone e rive, in UTM 33N

CLASSI = {
    "laguna": ("Laguna costiera", ["1150", "1150*"]),
    "posidonia": ("Praterie di Posidonia", ["1120*"]),
    "steppe": ("Steppe salate", ["1510*"]),
    "salicornie": ("Salicornie e giunchi", ["1310", "1410", "1420"]),
    "macchia": ("Macchia, prati aridi e stagni", ["5330", "6220*", "3170*"]),
    "coste": ("Spiagge, dune e scogliere", ["1210", "1240", "2110"]),
}
ZONE = {"A": "Zona A, riserva", "B": "Zona B, preriserva"}


def leggi(nome):
    elementi = json.loads((QUI / "_lavoro" / f"regione_{nome}.json").read_text(encoding="utf-8"))["features"]
    strato = gpd.GeoDataFrame.from_features(elementi, crs=4326).to_crs(32633)
    strato.geometry = strato.geometry.make_valid()
    return strato


def solo_poligoni(strato):
    """La correzione delle geometrie puo' lasciare linee e punti: qui servono soltanto superfici."""
    pezzi = strato.explode(index_parts=False).explode(index_parts=False)
    return pezzi[pezzi.geom_type == "Polygon"]


def salva(strato, nome):
    strato = strato.to_crs(4326)
    strato.geometry = strato.geometry.set_precision(1e-5)
    strato = strato[~strato.geometry.is_empty]
    f = DATI / f"{nome}.geojson"
    f.unlink(missing_ok=True)
    strato.to_file(f, driver="GeoJSON", COORDINATE_PRECISION=5)
    print(nome, len(strato), "elementi,", round(f.stat().st_size / 1e3), "kB")


def riserva():
    r = leggi("riserva")
    r["ettari"] = (r.area / 1e4).round().astype(int)
    r["zona"] = r.ZONA
    r["nome"] = r.ZONA.map(ZONE)
    r.geometry = r.geometry.simplify(1.0)
    salva(r[["zona", "nome", "ettari", "geometry"]], "riserva")


def habitat():
    h = leggi("habitat").cx[AREA[0] : AREA[2], AREA[1] : AREA[3]]
    classe = {codice: k for k, (_, codici) in CLASSI.items() for codice in codici}
    h["classe"] = h.habitat.map(classe)
    assert h.classe.notna().all(), sorted(h.habitat[h.classe.isna()].unique())
    h["nome"] = h.classe.map({k: v[0] for k, v in CLASSI.items()})
    h["codice"] = h.habitat
    h["voce"] = (
        h.legenda_habitat.str.split(" - ", n=1).str[1].str.replace(r"\s+", " ", regex=True).str.strip()
    )
    h.geometry = h.geometry.simplify(1.0)
    h = solo_poligoni(h)
    h = h[h.area > 15]
    print((h.area.groupby(h.nome).sum() / 1e4).round(1).sort_values(ascending=False).to_string())
    salva(h[["classe", "nome", "codice", "voce", "geometry"]], "habitat")


if __name__ == "__main__":
    riserva()
    habitat()
