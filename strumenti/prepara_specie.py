"""Elenco delle specie e ricchezza per celle di 500 m.

Solo osservazioni con licenza CC0 o CC BY, cosi' tutto il materiale resta riutilizzabile.
"""

import json, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import geopandas as gpd, numpy as np, pandas as pd
from shapely.geometry import box

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
LAV = QUI / "_lavoro"
d = pd.read_csv(LAV / "gbif.csv.gz")
tot = len(d)
d = d[d.license.str.contains("zero|/by/", na=False) & d.species.notna()].copy()
print("osservazioni libere", len(d), "su", tot, "| specie", d.species.nunique())
G = {
    "Aves": "Uccelli",
    "Mammalia": "Mammiferi",
    "Reptilia": "Rettili",
    "Squamata": "Rettili",
    "Testudines": "Rettili",
    "Amphibia": "Anfibi",
    "Actinopterygii": "Pesci",
    "Elasmobranchii": "Pesci",
    "Insecta": "Insetti",
    "Ascidiacea": "Altri invertebrati",
}


def gruppo(r):
    if r["class"] in G:
        return G[r["class"]]
    if r.kingdom == "Plantae":
        return (
            "Piante marine"
            if str(r.family) in ("Posidoniaceae", "Cymodoceaceae", "Zosteraceae", "Ruppiaceae")
            else "Alghe" if r.phylum in ("Chlorophyta", "Rhodophyta") else "Piante"
        )
    if r.kingdom == "Chromista":
        return "Alghe"
    if r.kingdom == "Fungi":
        return "Funghi e licheni"
    if r.kingdom == "Animalia":
        return "Pesci" if r.phylum == "Chordata" else "Altri invertebrati"
    return "Microrganismi"


d["gruppo"] = d.apply(gruppo, axis=1)
s = (
    d.groupby("species")
    .agg(
        chiave=("speciesKey", "first"),
        gruppo=("gruppo", "first"),
        famiglia=("family", "first"),
        n=("key", "size"),
        ultimo=("year", "max"),
        iucn=("iucnRedListCategory", "first"),
    )
    .reset_index()
)
MEMORIA = LAV / "nomi.json"
NOTI = json.loads(MEMORIA.read_text(encoding="utf-8")) if MEMORIA.exists() else {}


def nome(k):
    if str(int(k)) in NOTI:
        return NOTI[str(int(k))]
    try:
        r = json.loads(
            urllib.request.urlopen(
                urllib.request.Request(
                    f"https://api.gbif.org/v1/species/{int(k)}/vernacularNames?limit=200",
                    headers={"User-Agent": "OpenStagnone/0.1"},
                ),
                timeout=15,
            ).read()
        )["results"]
        v = [x["vernacularName"] for x in r if x.get("language") == "ita"]
        v = min(set(v), key=lambda a: (-v.count(a), len(a), a)).strip() if v else ""
        return v[:1].upper() + v[1:].lower().replace("d'italia", "d'Italia")
    except Exception:
        return ""


# Dove GBIF ha nomi dialettali, stranieri o con errori vale nomi_italiani.csv. Un nome vuoto lascia solo quello latino.
CORRETTI = dict(pd.read_csv(QUI / "nomi_italiani.csv", keep_default_na=False).itertuples(index=False))
with ThreadPoolExecutor(12) as ex:
    s["nome"] = list(ex.map(nome, s.chiave))
MEMORIA.write_text(
    json.dumps({str(int(k)): v for k, v in zip(s.chiave, s.nome) if v}, ensure_ascii=False),
    encoding="utf-8",
)
s["nome"] = [CORRETTI.get(a, b) for a, b in zip(s.species, s.nome)]


def fonte(k):
    try:
        r = json.loads(
            urllib.request.urlopen(
                urllib.request.Request(
                    f"https://api.gbif.org/v1/dataset/{k}", headers={"User-Agent": "OpenStagnone/0.1"}
                ),
                timeout=15,
            ).read()
        )
        return (
            r.get("title", ""),
            "https://doi.org/" + r["doi"] if r.get("doi") else f"https://www.gbif.org/dataset/{k}",
            r.get("citation", {}).get("text", ""),
        )
    except Exception:
        return "", f"https://www.gbif.org/dataset/{k}", ""


q = (
    d.groupby("datasetKey")
    .agg(
        osservazioni=("key", "size"),
        licenza=("license", lambda v: " e ".join(sorted({"CC0" if "zero" in x else "CC BY 4.0" for x in v}))),
    )
    .reset_index()
    .sort_values("osservazioni", ascending=False)
)
with ThreadPoolExecutor(12) as ex:
    q[["raccolta", "collegamento", "citazione"]] = list(ex.map(fonte, q.datasetKey))
q[["raccolta", "osservazioni", "licenza", "collegamento", "citazione"]].to_csv(
    DATI / "fonti_specie.csv", index=False, encoding="utf-8"
)
print("raccolte citate", len(q), "senza titolo", int((q.raccolta == "").sum()))
print(q.head(8)[["raccolta", "osservazioni"]].to_string(index=False))
s = s.sort_values(["n", "species"], ascending=[False, True])
(DATI / "specie.json").write_text(
    json.dumps(
        [
            [
                r.species,
                r.nome,
                r.gruppo,
                int(r.n),
                int(r.ultimo) if r.ultimo == r.ultimo else None,
                r.iucn if isinstance(r.iucn, str) else "",
            ]
            for r in s.itertuples()
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    ),
    encoding="utf-8",
)
g = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.decimalLongitude, d.decimalLatitude), crs=4326).to_crs(
    32633
)
g = g[~(g.coordinateUncertaintyInMeters > 1000)]
P = 500
i, j = np.floor(g.geometry.x / P).astype(int), np.floor(g.geometry.y / P).astype(int)
q = (
    g.assign(i=i, j=j)
    .groupby(["i", "j"])
    .agg(specie=("species", "nunique"), osservazioni=("key", "size"))
    .reset_index()
)
c = gpd.GeoDataFrame(
    q[["specie", "osservazioni"]],
    geometry=[box(a * P, b * P, (a + 1) * P, (b + 1) * P) for a, b in zip(q.i, q.j)],
    crs=32633,
).to_crs(4326)
c.geometry = c.geometry.set_precision(1e-6)
c.to_file(DATI / "specie_celle.geojson", driver="GeoJSON")
print(
    "con nome italiano",
    int((s.nome != "").sum()),
    "| celle",
    len(c),
    "| gruppi",
    s.gruppo.value_counts().to_dict(),
)
print(
    "a rischio (IUCN):",
    s[s.iucn.isin(["CR", "EN", "VU"])][["species", "nome", "iucn", "n", "ultimo"]].to_string(index=False),
)
print(s.head(45)[["species", "nome", "n"]].to_string(index=False))
