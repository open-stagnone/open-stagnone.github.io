"""L'errore di Landsat 5 fra il 1988 e il 1999 e' di Marsala o del satellite? Lo stesso confronto con la serie europea in altri quattro punti di mare aperto, lungo altre orbite.
Per ogni punto una novantina di passaggi limpidi sparsi fra il 1984 e il 2011, finestra di 2 km. Scrive risultati/altri_mari_5.csv e altri_mari_789.csv. Uso: python altri_mari.py 5   oppure   789
"""

import re, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI.parent))
import importlib.util, numpy as np, pandas as pd, scarica_landsat as s, rasterio as rio
from pyproj import Transformer
from rasterio.windows import from_bounds

sp = importlib.util.spec_from_file_location("mare", QUI / "mare.py")
M = importlib.util.module_from_spec(sp)
sp.loader.exec_module(M)
PUNTI = {
    "Catania": (15.55, 37.30),
    "Palermo": (13.60, 38.45),
    "Ancona": (14.40, 43.95),
    "Maiorca": (2.25, 39.20),
}
GRUPPI = {
    "5": [
        (a, b, ["landsat-5"])
        for a, b in ((1984, 1987), (1988, 1993), (1994, 1999), (2000, 2005), (2006, 2011))
    ],
    "789": [(a, b, ["landsat-7"]) for a, b in ((1999, 2005), (2006, 2012), (2013, 2017))]
    + [(a, b, ["landsat-8", "landsat-9"]) for a, b in ((2013, 2018), (2019, 2024))],
}


def cci(giorno, lon, lat):
    i, j = int(round((lat + 89.975) / 0.05)), int(round((lon + 179.975) / 0.05))
    t = M.leggi(
        M.CEDA.format("thredds/dodsC", giorno)
        + f"{giorno:%Y%m%d}120000-ESACCI-L4_GHRSST-SSTdepth-OSTIA-GLOB_CDR3.0-v02.0-fv01.0.nc.ascii?analysed_sst[0:1:0][{i}:1:{i}][{j}:1:{j}]"
    )
    m = re.search(r"analysed_sst\.analysed_sst\[1\]\[1\]\[1\]\n[^,]*, (-?\d+)", t)
    v = int(m.group(1)) if m else -9999
    return v / 100 if v > -3000 else np.nan


def uno(a):
    nome, lon, lat, p, chiave = a
    g = pd.Timestamp(p["properties"]["datetime"][:19])
    f = lambda b: rio.open(f"/vsicurl/{p['assets'][b]['href']}?{chiave}")
    try:
        with f("lwir" if "lwir" in p["assets"] else "lwir11") as d, f("qa_pixel") as q:
            x, y = Transformer.from_crs(4326, d.crs, always_xy=True).transform(lon, lat)
            w = from_bounds(x - 1000, y - 1000, x + 1000, y + 1000, d.transform)
            t, m = d.read(1, window=w).astype(float), q.read(1, window=w)
        ok = (t > 0) & ((m & 63) == 0)
        v = np.median(t[ok]) * 0.00341802 + 149 - 273.15 if ok.mean() > 0.8 else np.nan
    except Exception:
        v = np.nan
    return dict(
        posto=nome,
        quando=g,
        satellite=int(p["properties"]["platform"][-1]),
        landsat=v,
        europeo=cci(g.normalize(), lon, lat) if np.isfinite(v) else np.nan,
    )


def main():
    quale = sys.argv[1] if len(sys.argv) > 1 else "5"
    t0 = time.time()
    L = []
    chiave = s.chiedi(f"{s.ARCHIVIO}/sas/v1/token/landsat-c2-l2")["token"]
    for n, (lon, lat) in PUNTI.items():
        F = []
        for a, b, sat in GRUPPI[quale]:
            c = {
                "collections": ["landsat-c2-l2"],
                "intersects": {"type": "Point", "coordinates": [lon, lat]},
                "datetime": f"{a}-01-01T00:00:00Z/{b}-12-31T23:59:59Z",
                "limit": 250,
                "query": {
                    "platform": {"in": sat},
                    "eo:cloud_cover": {"lt": 25},
                    "landsat:collection_category": {"eq": "T1"},
                },
            }
            r = sorted(
                s.chiedi(f"{s.ARCHIVIO}/stac/v1/search", c)["features"],
                key=lambda p: p["properties"]["datetime"],
            )
            F += (
                [r[i] for i in np.unique(np.linspace(0, len(r) - 1, min(len(r), 20)).astype(int))]
                if r
                else []
            )
        L += [(n, lon, lat, p, chiave) for p in F]
        print(n, "passaggi scelti", len(F), flush=True)
    with ThreadPoolExecutor(12) as e:
        R = pd.DataFrame(list(e.map(uno, L)))
    R.to_csv(QUI / f"risultati/altri_mari_{quale}.csv", index=False)
    q = R.dropna().copy()
    q["d"] = q.landsat - q.europeo
    q["periodo"] = np.select(
        [q.quando < "1988-01-15", q.quando < "1999-10-01"], ["1984-87", "1988-99"], "1999-2011"
    )
    print(f"letti {len(q)} in {time.time() - t0:.0f} s")
    print(
        q.pivot_table(index="posto", columns="periodo", values="d", aggfunc=["median", "size"])
        .round(2)
        .to_string()
    )
    print("tutti insieme:", q.groupby("periodo").d.median().round(2).to_dict())
    print("per anno:", q.groupby(q.quando.dt.year).d.median().round(1).to_dict())


if __name__ == "__main__":
    s.esegui(main)
