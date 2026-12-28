"""Scarica le forzanti pubbliche, dal novembre 2023 al settembre 2025.

    meteo_ecmwf.csv     aria, umidita', vento, sole, nubi, pioggia, pressione: ECMWF IFS, da Open-Meteo (CC BY 4.0)
    vento_birgi.csv, pioggia_birgi_12h.csv  vento, temperatura e pioggia misurati all'aeroporto di Trapani Birgi, archivio orario NOAA ISD (dominio pubblico)
    mare_marettimo.csv  livello del mare ogni 10 minuti, mareografo di Marettimo, da IOC Sea Level Monitoring
    mare_temperatura.csv  temperatura del mare davanti alle due bocche, da Open-Meteo Marine

Uso: python forzanti.py [meteo] [birgi] [livello] [mare]      (senza niente: tutto)
"""

import io, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd

QUI = Path(__file__).resolve().parent / "ingressi"
INIZIO, FINE = "2023-11-01", "2025-09-15"


def leggi(u, t=50):
    for k in range(4):
        try:
            return urllib.request.urlopen(
                urllib.request.Request(u, headers={"User-Agent": "static-map-builder/1.0"}), timeout=t
            ).read()
        except Exception as e:
            err = e
            time.sleep(3 * (k + 1))
    raise err


def meteo():
    var = "temperature_2m,relative_humidity_2m,dew_point_2m,wind_speed_10m,wind_direction_10m,shortwave_radiation,cloud_cover,precipitation,surface_pressure"
    k = json.loads(
        leggi(
            f"https://archive-api.open-meteo.com/v1/archive?latitude=37.86&longitude=12.44&start_date={INIZIO}&end_date={FINE}&hourly={var}&models=ecmwf_ifs&wind_speed_unit=ms&timezone=GMT&cell_selection=sea"
        )
    )
    d = pd.DataFrame(k["hourly"]).rename(columns={"time": "utc"})
    d.to_csv(QUI / "meteo_ecmwf.csv", index=False)
    print(
        "meteo ECMWF",
        k["latitude"],
        k["longitude"],
        "ore",
        len(d),
        "vuoti",
        int(d.isna().sum().sum()),
        "vento medio %.2f, pioggia %.0f mm" % (d.wind_speed_10m.mean(), d.precipitation.sum()),
        flush=True,
    )


def birgi():
    """Archivio orario mondiale della NOAA (Integrated Surface Database, dominio pubblico), stazione 164290 Trapani Birgi."""
    L = []
    for anno in range(int(INIZIO[:4]), int(FINE[:4]) + 1):
        d = pd.read_csv(
            io.BytesIO(leggi(f"https://noaa-global-hourly-pds.s3.amazonaws.com/{anno}/16429099999.csv", 100)),
            usecols=["DATE", "WND", "TMP", "DEW", "AA1"],
            parse_dates=["DATE"],
            low_memory=False,
        )
        L.append(d)
    d = pd.concat(L).rename(columns={"DATE": "utc"})
    w = d.WND.str.split(",", expand=True)
    q = lambda c, vuoto, k: pd.to_numeric(c, errors="coerce").where(lambda v: v != vuoto) / k
    d["drct"] = q(w[0], 999, 1)
    d["vento_ms"] = q(w[3], 9999, 10).where(~w[4].isin(["2", "3", "6", "7"]))
    d["tmpc"], d["dwpc"] = (
        q(d[c].str.split(",").str[0], 9999, 10) for c in ("TMP", "DEW")
    )  # si scartano i valori con codice sospetto o errato
    d = d[(d.utc >= INIZIO) & (d.utc <= FINE) & d.vento_ms.notna()].sort_values("utc").drop_duplicates("utc")
    d[["utc", "drct", "vento_ms", "tmpc", "dwpc"]].to_csv(QUI / "vento_birgi.csv", index=False)
    a = pd.concat(L)[["DATE", "AA1"]].dropna()
    s = a.AA1.str.split(",", expand=True)
    p = pd.DataFrame(dict(utc=a.DATE, ore=s[0].astype(int), pioggia_mm=s[1].astype(float) / 10))
    p = p[(p.ore == 12) & (p.pioggia_mm < 900)].drop_duplicates("utc").sort_values("utc")
    p = p[(p.utc >= INIZIO) & (p.utc <= FINE)]
    p.drop(columns="ore").to_csv(QUI / "pioggia_birgi_12h.csv", index=False)
    print("pioggia misurata: %d intervalli di 12 ore, %.0f mm" % (len(p), p.pioggia_mm.sum()), flush=True)
    g = d.set_index("utc").vento_ms.resample("1h").mean()
    print(
        "Birgi righe",
        len(d),
        "dal",
        d.utc.min(),
        "al",
        d.utc.max(),
        "| ore con vento %.1f%%" % (100 * g.notna().mean()),
        "| vento medio %.2f m/s, massimo %.1f" % (g.mean(), g.max()),
        flush=True,
    )


def livello():
    def pezzo(a):
        b = min(a + pd.Timedelta(days=5), pd.Timestamp(FINE) + pd.Timedelta(days=1))
        try:
            return pd.DataFrame(
                json.loads(
                    leggi(
                        f"https://www.ioc-sealevelmonitoring.org/service.php?query=data&code=MRTM&timestart={a.date()}&timestop={b.date()}&format=json",
                        60,
                    )
                )
            )
        except Exception as e:
            print("mancante", a.date(), type(e).__name__, flush=True)
            return pd.DataFrame()

    with ThreadPoolExecutor(6) as ex:
        g = pd.concat(ex.map(pezzo, pd.date_range(INIZIO, FINE, freq="5D")))
    g["utc"] = pd.to_datetime(g.stime)
    g["v"] = pd.to_numeric(g.slevel, errors="coerce")
    L = []
    for s, q in g.groupby("sensor"):
        q = q.drop_duplicates("utc").set_index("utc").v.sort_index()
        L.append(q.resample("10min").median().rename(s))
    L = pd.concat(L, axis=1)
    L.to_csv(QUI / "mare_marettimo_grezzo.csv.gz", float_format="%.4f")
    print(
        "Marettimo righe",
        len(g),
        "sensori",
        list(L.columns),
        "| vuoti per sensore",
        (100 * L.isna().mean()).round(1).to_dict(),
        "| mediane",
        L.median().round(3).to_dict(),
        flush=True,
    )


def mare():
    k = json.loads(
        leggi(
            f"https://marine-api.open-meteo.com/v1/marine?latitude=37.79,37.96&longitude=12.38,12.38&start_date={INIZIO}&end_date={FINE}&hourly=sea_surface_temperature&timezone=GMT&cell_selection=sea"
        )
    )
    m = pd.DataFrame(
        {
            "utc": k[0]["hourly"]["time"],
            "ovest_sud_C": k[0]["hourly"]["sea_surface_temperature"],
            "nord_C": k[1]["hourly"]["sea_surface_temperature"],
        }
    )
    m.to_csv(QUI / "mare_temperatura.csv", index=False)
    print(
        "mare",
        [(q["latitude"], q["longitude"]) for q in k],
        "vuoti %",
        (100 * m.isna().mean()).round(1).to_dict(),
        "| dal",
        m.dropna().utc.min(),
        "| medie per mese",
        m.assign(mese=m.utc.str[:7]).groupby("mese").ovest_sud_C.mean().round(1).to_dict(),
        flush=True,
    )


if __name__ == "__main__":
    for n in sys.argv[1:] or ("meteo", "birgi", "livello", "mare"):
        globals()[n]()
