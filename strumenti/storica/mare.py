"""La temperatura del mare davanti a Isola Lunga da due serie indipendenti da Landsat, per controllare che i satelliti vecchi e nuovi diano gli stessi gradi.

    mare_cci.csv        serie climatica europea (ESA SST CCI, CDR 3.0, livello 4, celle di 5 km, 1980-2024), dal CEDA. Un giorno ogni quattro, piu' tutti i giorni dei passaggi Landsat
    mare_coraltemp.csv  serie NOAA Coral Reef Watch (CoralTemp 3.1, 5 km, dal 1985 a oggi), dal server ERDDAP di PacIOOS
Uso: python mare.py [cci] [coraltemp]"""

import json, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd

QUI = Path(__file__).resolve().parent
DENTRO = QUI / "ingressi"
SITO = QUI.parents[1]
H = {"User-Agent": "static-map-builder/1.0"}
CEDA = "https://dap.ceda.ac.uk/{}/neodc/eocis/data/global_and_regional/sea_surface_temperature/CDR_v3/Analysis/L4/v3.0.1/{:%Y/%m/%d}/"
LAT, LON = (2555, 2557), (3845, 3848)  # quattro celle per tre, da 12,275 a 12,425 E e da 37,775 a 37,875 N


def leggi(u, t=40):
    for k in range(4):
        try:
            return (
                urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=t)
                .read()
                .decode("utf-8", "replace")
            )
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return ""
            err = e
        except Exception as e:
            err = e
        time.sleep(1.5 * (k + 1))
    return ""


def cci(giorno):
    n = f"{giorno:%Y%m%d}120000-ESACCI-L4_GHRSST-SSTdepth-OSTIA-GLOB_CDR3.0-v02.0-fv01.0.nc"
    q = f".ascii?analysed_sst[0:1:0][{LAT[0]}:1:{LAT[1]}][{LON[0]}:1:{LON[1]}],analysed_sst_uncertainty[0:1:0][{LAT[0]}:1:{LAT[1]}][{LON[0]}:1:{LON[1]}]"
    t = leggi(CEDA.format("thredds/dodsC", giorno) + n + q)
    if "analysed_sst" not in t:
        f = re.findall(
            r'href="([^"/]+\.nc)"', leggi(CEDA.format("neodc", giorno).replace("/neodc/neodc/", "/neodc/"))
        )
        if not f:
            return giorno, np.nan, np.nan
        t = leggi(CEDA.format("thredds/dodsC", giorno) + f[0] + q)

    def blocco(nome, dove=t):
        m = re.search(rf"\n{nome}\.{nome}\[1\]\[3\]\[4\]\n(.*?)\n\n", dove, re.S)
        v = (
            np.array([[float(x) for x in r.split(",")[1:]] for r in m.group(1).strip().split("\n")])
            if m
            else np.array([np.nan])
        )
        return np.where(v < -3000, np.nan, v)

    s, u = blocco("analysed_sst"), blocco("analysed_sst_uncertainty")
    return (
        giorno,
        round(float(np.nanmean(s)) / 100, 2) if np.isfinite(s).any() else np.nan,
        round(float(np.nanmean(u)) / 100, 2) if np.isfinite(u).any() else np.nan,
    )


def prendi_cci():
    f = DENTRO / "mare_cci.csv"
    gia = (
        pd.read_csv(f, parse_dates=["giorno"])
        if f.exists()
        else pd.DataFrame(columns=["giorno", "gradi", "incertezza"])
    )
    passaggi = {p["datetime"][:10] for p in json.loads((DENTRO / "archivio.json").read_text())} | set(
        pd.read_csv(SITO / "dati/temperatura/passaggi.csv").data_utc.str[:10]
    )
    G = sorted(
        set(pd.to_datetime(sorted(passaggi))) | set(pd.date_range("1984-01-01", "2024-12-31", freq="4D"))
    )
    G = [g for g in G if g <= pd.Timestamp("2024-12-31") and g not in set(gia.giorno)]
    print("giorni da leggere", len(G), flush=True)
    R = []
    t0 = time.time()
    for i in range(0, len(G), 240):
        with ThreadPoolExecutor(8) as g:
            R += list(g.map(cci, G[i : i + 240]))
        d = (
            pd.concat([gia, pd.DataFrame(R, columns=["giorno", "gradi", "incertezza"])])
            .dropna(subset=["gradi"])
            .sort_values("giorno")
        )
        d.to_csv(f, index=False)
        print(
            f"{i + 240} su {len(G)}, {time.time() - t0:.0f} s, vuoti {sum(np.isnan(r[1]) for r in R)}",
            flush=True,
        )


def coraltemp():
    """Un giorno ogni cinque, un anno per volta: il servizio apre un file per giorno ed e' lento. Si riprende da dove si era arrivati."""
    f = DENTRO / "mare_coraltemp.csv"
    gia = (
        pd.read_csv(f)
        if f.exists() and f.stat().st_size > 1000
        else pd.DataFrame(columns=["giorno", "gradi"])
    )
    fatti = set(gia.giorno.str[:4]) if len(gia) else set()

    def pezzo(a):
        da, al = ("1985-04-01" if a == 1985 else f"{a}-01-01"), ("last" if a == 2026 else f"{a}-12-31")
        r = leggi(
            f"https://pae-paha.pacioos.hawaii.edu/erddap/griddap/dhw_5km.csv?CRW_SST%5B({da}):5:({al})%5D%5B(37.875):1:(37.875)%5D%5B(12.325):1:(12.325)%5D",
            120,
        ).split("\n")
        return [
            (x.split(",")[0][:10], float(x.split(",")[3]))
            for x in r[2:]
            if x.count(",") == 3 and x.split(",")[3] != "NaN"
        ]

    A = [a for a in range(1985, 2027) if str(a) not in fatti]
    print("anni da leggere", len(A), flush=True)
    for i in range(0, len(A), 4):
        with ThreadPoolExecutor(4) as g:
            R = [x for q in g.map(pezzo, A[i : i + 4]) for x in q]
        gia = pd.concat([gia, pd.DataFrame(R, columns=["giorno", "gradi"])]).sort_values("giorno")
        gia.to_csv(f, index=False)
        print("fino al", A[min(i + 3, len(A) - 1)], len(gia), flush=True)


if __name__ == "__main__":
    for n in sys.argv[1:] or ("cci", "coraltemp"):
        (prendi_cci if n == "cci" else coraltemp)()
