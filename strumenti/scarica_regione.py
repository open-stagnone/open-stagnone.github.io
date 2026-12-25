"""Confini della riserva e carta degli habitat dai servizi della Regione Siciliana (S.I.T.R. e O.R.B.S., CC BY 4.0)."""

import json
import urllib.parse
import urllib.request
from pathlib import Path

LAVORO = Path(__file__).resolve().parent / "_lavoro"
SERVIZI = "https://map.sitr.regione.sicilia.it/orbs/rest/services/"
AREA = "12.40,37.79,12.52,37.93"
STRATI = {
    "riserva": "aree_protette/riserve_naturali/MapServer/2",
    "habitat": "natura2000/habitat_pianidigestione_natura2000/MapServer/0",
}


def interroga(strato, inizio=0, quanti=500):
    domanda = {
        "where": "1=1",
        "geometry": AREA,
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "outSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "*",
        "geometryPrecision": 6,
        "resultOffset": inizio,
        "resultRecordCount": quanti,
        "f": "geojson",
    }
    indirizzo = f"{SERVIZI}{strato}/query?{urllib.parse.urlencode(domanda)}"
    richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "static-map-builder/1.0"})
    return json.loads(urllib.request.urlopen(richiesta, timeout=50).read())


def main():
    LAVORO.mkdir(exist_ok=True)
    for nome, strato in STRATI.items():
        elementi = []
        while True:
            pagina = interroga(strato, len(elementi))["features"]
            elementi += pagina
            if len(pagina) < 500:
                break
        testo = json.dumps({"type": "FeatureCollection", "features": elementi})
        (LAVORO / f"regione_{nome}.json").write_text(testo, encoding="utf-8")
        print(nome, len(elementi), "elementi")


if __name__ == "__main__":
    main()
