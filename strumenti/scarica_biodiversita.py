"""Osservazioni di specie da GBIF. Si pubblicano solo elenchi e conteggi per celle di 500 m, mai le posizioni esatte."""

import json, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd

DATI = Path(__file__).resolve().parents[1] / "dati"
LAV = Path(__file__).resolve().parent / "_lavoro"
LAV.mkdir(exist_ok=True)
AREA = "POLYGON((12.42 37.80,12.50 37.80,12.50 37.91,12.42 37.91,12.42 37.80))"


def pagina(o):
    q = urllib.parse.urlencode(
        {"geometry": AREA, "limit": 300, "offset": o, "hasCoordinate": "true", "occurrenceStatus": "PRESENT"}
    )
    for k in range(4):
        try:
            return json.loads(
                urllib.request.urlopen(
                    urllib.request.Request(
                        "https://api.gbif.org/v1/occurrence/search?" + q,
                        headers={"User-Agent": "static-map-builder/1.0"},
                    ),
                    timeout=40,
                ).read()
            )
        except Exception as e:
            err = e
            time.sleep(2 + 2 * k)
    raise err


n = pagina(0)["count"]
print("osservazioni", n)
with ThreadPoolExecutor(5) as ex:
    r = [x for p in ex.map(pagina, range(0, n, 300)) for x in p["results"]]
c = [
    "key",
    "species",
    "acceptedScientificName",
    "kingdom",
    "phylum",
    "class",
    "family",
    "iucnRedListCategory",
    "year",
    "month",
    "decimalLatitude",
    "decimalLongitude",
    "coordinateUncertaintyInMeters",
    "license",
    "datasetKey",
    "taxonRank",
    "speciesKey",
]
d = pd.DataFrame([{k: x.get(k) for k in c} for x in r]).drop_duplicates("key")
d.to_csv(LAV / "gbif.csv.gz", index=False)
print("scaricate", len(d), "| specie", d.species.nunique(), "| regni", d.kingdom.value_counts().to_dict())
print(
    d["class"].value_counts().head(8).to_dict(),
    "| minacciate:",
    d[d.iucnRedListCategory.isin(["CR", "EN", "VU"])].species.nunique(),
)
