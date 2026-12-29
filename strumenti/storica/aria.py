"""Aria, vento, sole e umidita' ora per ora dal 1984: rianalisi ERA5 (ECMWF, Copernicus) da Open-Meteo, CC BY 4.0. Servono a due cose:
sapere di quanto si scalda l'acqua fra le nove e le dieci del mattino, e avere un terzo testimone indipendente dal satellite. Uso: python aria.py
"""

import json, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd

QUI = Path(__file__).resolve().parent
V = "temperature_2m,relative_humidity_2m,wind_speed_10m,shortwave_radiation,cloud_cover,precipitation,surface_pressure"
VAPORE = "total_column_integrated_water_vapour"


def pezzo(a, quali=V):
    fine = min(pd.Timestamp(f"{a + 3}-12-31"), pd.Timestamp("2026-12-20"))
    u = f"https://archive-api.open-meteo.com/v1/archive?latitude=37.86&longitude=12.46&start_date={a}-01-01&end_date={fine:%Y-%m-%d}&hourly={quali}&models=era5&wind_speed_unit=ms&timezone=GMT&cell_selection=nearest"
    for k in range(6):
        try:
            return pd.DataFrame(
                json.loads(
                    urllib.request.urlopen(
                        urllib.request.Request(u, headers={"User-Agent": "static-map-builder/1.0"}),
                        timeout=90,
                    ).read()
                )["hourly"]
            )
        except Exception as e:
            err = e
            time.sleep(12 * (k + 1))
    raise err


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as g:
        if not (QUI / "ingressi/era5_ore.csv.gz").exists():
            d = pd.concat(g.map(pezzo, range(1983, 2027, 4))).rename(columns={"time": "utc"})
            d.to_csv(QUI / "ingressi/era5_ore.csv.gz", index=False)
            y = d.groupby(d.utc.str[:4]).temperature_2m.mean()
            print(
                "ore",
                len(d),
                "vuoti",
                int(d.isna().sum().sum()),
                "| aria per decennio",
                y.groupby(y.index.str[:3]).mean().round(2).to_dict(),
            )
        v = pd.concat(g.map(lambda a: pezzo(a, VAPORE), range(1983, 2027, 4))).rename(
            columns={"time": "utc", VAPORE: "vapore_mm"}
        )
        v.to_csv(QUI / "ingressi/era5_vapore.csv.gz", index=False)
        print("vapore: ore", len(v), "vuoti", int(v.isna().sum().sum()), "media %.1f mm" % v.vapore_mm.mean())
