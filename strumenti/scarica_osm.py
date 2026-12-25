"""Aree protette, saline, isole e canali da OpenStreetMap (licenza ODbL)."""

import json, time, urllib.parse, urllib.request
from pathlib import Path

LAV = Path(__file__).resolve().parent / "_lavoro"
LAV.mkdir(exist_ok=True)
B = "37.795,12.405,37.915,12.515"
Q = f"""[out:json][timeout:50];(relation({B})[boundary=protected_area];way({B})[boundary=protected_area];relation({B})[leisure=nature_reserve];way({B})[leisure=nature_reserve];way({B})[landuse=salt_pond];relation({B})[landuse=salt_pond];way({B})[place~"island|islet"];relation({B})[place~"island|islet"];way({B})[waterway];way({B})[man_made=pier];way({B})[historic=archaeological_site];relation({B})[historic=archaeological_site];);out body geom;"""
for k, s in enumerate(
    (
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass-api.de/api/interpreter",
    )
):
    try:
        r = json.loads(
            urllib.request.urlopen(
                urllib.request.Request(
                    s,
                    data=("data=" + urllib.parse.quote(Q)).encode(),
                    headers={"User-Agent": "static-map-builder/1.0"},
                ),
                timeout=50,
            ).read()
        )
        break
    except Exception as e:
        print(s, type(e).__name__, str(e)[:80])
        time.sleep(4)
        r = None
if r:
    (LAV / "osm.json").write_text(json.dumps(r), encoding="utf-8")
    import collections

    c = collections.Counter()
    for e in r["elements"]:
        t = e["tags"]
        k = next(
            (
                f"{x}={t[x]}"
                for x in ("boundary", "leisure", "landuse", "place", "waterway", "man_made", "historic")
                if x in t
            ),
            "?",
        )
        c[k] += 1
        if k.startswith(("boundary", "leisure", "place", "historic")):
            print(
                e["type"],
                e["id"],
                k,
                "|",
                t.get("name", ""),
                "|",
                t.get("protect_class", ""),
                t.get("ref", ""),
                t.get("site_type", ""),
            )
    print(dict(c))
