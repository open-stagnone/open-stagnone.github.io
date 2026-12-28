"""Taratura dell'attrito sui livelli misurati dall'Universita' di Palermo, 1-10 luglio 2025 (Zenodo 10.5281/zenodo.25524111, CC BY 4.0).

Si impongono i livelli misurati alle due bocche e il vento misurato in laguna, e si guarda che livello calcola il modello ad Altavilla Est.
Gli zeri degli strumenti non sono allineati: contano ampiezza e ritardo, non la quota media. Si sceglie sui primi quattro giorni, si verifica sugli altri quattro.
Uso: python livelli.py [processi] [fine | medi | soglia]
    "fine" cerca attorno ai valori migliori, "medi" fra le due leggi d'attrito, "soglia" prova la Bocca Nord bassa come nella misura pubblicata
"""

import itertools, json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
import stagnone2d as M

QUI = Path(__file__).resolve().parent
PAL = QUI / "ingressi/palermo"
OUT = QUI / "risultati"
OUT.mkdir(exist_ok=True)
COORD = {"altavilla": (12.451652, 37.891785), "nord": (12.457240, 37.905274), "sud": (12.449667, 37.842221)}
INIZIO = pd.Timestamp("2025-07-01")
TARATURA, VERIFICA = slice("2025-07-02", "2025-07-05"), slice("2025-07-06", "2025-07-09")


def stazioni():
    lon, lat = zip(*COORD.values())
    a, e2, k0, l0 = 6378137.0, 0.00669437999014, 0.9996, np.radians(15.0)
    f, l = (
        np.radians(lat),
        np.radians(lon) - l0,
    )  # proiezione UTM 33 scritta per esteso, per non dipendere da pyproj
    N = a / np.sqrt(1 - e2 * np.sin(f) ** 2)
    t, c, A = np.tan(f) ** 2, e2 / (1 - e2) * np.cos(f) ** 2, l * np.cos(f)
    m = a * (
        (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * f
        - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * np.sin(2 * f)
        + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * np.sin(4 * f)
        - 35 * e2**3 / 3072 * np.sin(6 * f)
    )
    x = 500000 + k0 * N * (A + (1 - t + c) * A**3 / 6 + (5 - 18 * t + t**2 + 72 * c) * A**5 / 120)
    y = k0 * (m + N * np.tan(f) * (A**2 / 2 + (5 - t + 9 * c + 4 * c**2) * A**4 / 24))
    return {n: (float(q), float(w)) for n, q, w in zip(COORD, x, y)}


def misure():
    L = {
        k: pd.read_csv(PAL / f"wl_{n}_10min_UTC.csv", parse_dates=["datetime_utc"])
        .set_index("datetime_utc")
        .wl_m
        for k, n in (("altavilla", "AltavilaEst"), ("nord", "BocaNord"), ("sud", "BocaSud"))
    }
    L = pd.concat(L, axis=1).asfreq("10min").interpolate(limit_direction="both")
    L.index.name = "utc"
    return L


def griglia_corta(P):
    """La laguna fra le due stazioni delle bocche: li' si impone il livello misurato."""
    g = dict(np.load(QUI / "ingressi/griglia_50m.npz"))
    rn, rs = (int(np.argmin(np.abs(g["y"] - P[k][1]))) for k in ("nord", "sud"))
    A = g["acqua"].copy()
    A[:rn] = False
    A[rs + 1 :] = False
    from collections import deque  # solo l'acqua collegata alla stazione

    r, c = np.where(A)
    g["acqua"] = A
    g["bordo_nord"] = np.zeros_like(A)
    g["bordo_nord"][rn] = A[rn]
    g["bordo_sud"] = np.zeros_like(A)
    g["bordo_sud"][rs] = A[rs]
    g["laguna"] = g["laguna"] & A & ~g["bordo_nord"] & ~g["bordo_sud"]
    return g


def valuta(o, c):
    k = o.notna() & c.notna()
    o, c = o[k], c[k]
    o, c = o - o.mean(), c - c.mean()
    s = o.std()
    rit = max((np.corrcoef(o[12:-12], c.shift(-k)[12:-12])[0, 1], 10 * k) for k in range(-12, 13))
    return dict(
        errore_cm=100 * float(np.sqrt(((o - c) ** 2).mean())),
        corr=float(np.corrcoef(o, c)[0, 1]),
        ampiezza=float(c.std() / s),
        ritardo_min=rit[1],
    )


def corsa(par, tutto=False):
    par = {"soglia_nord": 1.0, **par}
    P, L = stazioni(), misure()
    W = M.leggi("vento_misurato_ore.csv")
    d = L.sud - (L.sud.mean() - L.nord.mean())
    m = M.Stagnone(
        griglia=griglia_corta(P),
        inizio=INIZIO,
        giorni=9,
        forzanti=dict(vento=W, livelli=dict(nord=L.nord, sud=d)),
        **par,
    )
    i, j = m.cella_di(*P["altavilla"])
    R = []
    for _ in range(9 * 144 - 1):
        m.avanza(10)
        p = m.portate()
        R.append((m.ora, m.eta[i + 1, j + 1]))
    c = pd.Series(dict(R))
    o = L.altavilla.reindex(c.index)
    r = {
        **par,
        **{f"tar_{k}": v for k, v in valuta(o[TARATURA], c[TARATURA]).items()},
        **{f"ver_{k}": v for k, v in valuta(o[VERIFICA], c[VERIFICA]).items()},
    }
    return (r, c) if tutto else r


PROVE = (
    [
        dict(attrito="uniforme", Ks=k, cd=c)
        for k, c in itertools.product((6.0, 8.0, 10.0, 12.0, 15.0, 20.0), (0.0015, 0.0025, 0.0035))
    ]
    + [
        dict(attrito="profondita", Ks=k, esp=e, cd=c)
        for k, e, c in itertools.product(
            (15.0, 20.0, 25.0), (1.0, 1.5, 2.0, 2.5, 3.0), (0.0015, 0.0025, 0.0035)
        )
    ]
    + [
        dict(attrito="praterie", densita=d, cd=c)
        for d, c in itertools.product((0.1, 0.25, 0.5, 1.0, 2.0, 4.0), (0.0015, 0.0025, 0.0035))
    ]
)
if __name__ == "__main__":
    print("stazioni:", {k: (round(x), round(y)) for k, (x, y) in stazioni().items()}, flush=True)
    soglia = [
        dict(attrito="uniforme", Ks=k, cd=c, soglia_nord=0.67)
        for k, c in itertools.product((8.0, 9.0, 10.0, 11.0), (0.0025, 0.0030))
    ] + [dict(attrito="profondita", Ks=11.5, esp=1.0, cd=0.0025, soglia_nord=0.67)]
    medi = [
        dict(attrito="profondita", Ks=k, esp=e, cd=c)
        for k, e, c in itertools.product((10.0, 11.5, 13.0, 15.0), (0.5, 1.0, 1.5), (0.0025, 0.0030))
    ]
    fini = [
        dict(attrito="profondita", Ks=k, esp=e, cd=c)
        for k, e, c in itertools.product(
            (13.0, 15.0, 17.0, 20.0), (2.0, 2.5, 3.0), (0.0010, 0.0015, 0.0020, 0.0025)
        )
    ] + [
        dict(attrito="uniforme", Ks=k, cd=c)
        for k, c in itertools.product((8.0, 9.0, 10.0, 11.0), (0.0015, 0.0020, 0.0025, 0.0030, 0.0035))
    ]
    F = OUT / "taratura_livelli.csv"
    gia = pd.read_csv(F) if F.exists() and {"fine", "medi", "soglia"} & set(sys.argv) else None
    prove = [
        q
        for q in (
            soglia
            if "soglia" in sys.argv
            else medi if "medi" in sys.argv else fini if "fine" in sys.argv else PROVE
        )
        if gia is None
        or not (
            (gia.attrito == q["attrito"])
            & (gia.Ks == q.get("Ks", -1))
            & (gia.cd.round(4) == q["cd"])
            & (gia.esp.fillna(-1) == q.get("esp", -1))
            & (gia.soglia_nord == q.get("soglia_nord", 1.0))
        ).any()
    ]
    print("prove da fare:", len(prove), flush=True)
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 8) as ex:
        R = pd.DataFrame(list(ex.map(corsa, prove)))
    if gia is not None:
        R = pd.concat([gia, R])
    R = R.sort_values("tar_errore_cm")
    R.to_csv(OUT / "taratura_livelli.csv", index=False, float_format="%.4f")
    pd.set_option("display.width", 220)
    for a, q in R.groupby("attrito"):
        print(f"\n{a}: le migliori")
        print(q.head(6).drop(columns="attrito").dropna(axis=1, how="all").round(4).to_string(index=False))
