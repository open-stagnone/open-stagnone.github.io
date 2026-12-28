"""Mette in ordine i dati scaricati, prima di darli al modello.

    livello   mareografo di Marettimo ripulito, con lo zero del fondale e i vuoti riempiti        -> ingressi/mare_livello.csv
    praterie  mappa della vegetazione di Palermo (Zenodo 10.5281/zenodo.25524111) su celle di 50 m -> ingressi/praterie_50m.npz
    vento     vento orario di Birgi, e lo stesso portato in laguna                                 -> ingressi/vento_birgi_ore.csv, vento_laguna_ore.csv

    pioggia   misurata a Birgi, ora per ora                                                       -> ingressi/pioggia_ore.csv

Uso: python prepara.py [livello] [praterie] [vento] [pioggia]
"""

import sys, warnings

warnings.filterwarnings("ignore")
from pathlib import Path
import numpy as np, pandas as pd

QUI = Path(__file__).resolve().parent
SITO = QUI.parents[1]
PAL = QUI / "ingressi/palermo"
SPOSTATO = pd.Timestamp(
    "2025-03-01"
)  # da qui in poi il mareografo segna circa 15 cm in piu': lo dice il laser


def livello():
    g = pd.read_csv(QUI / "ingressi/mare_marettimo_grezzo.csv.gz", index_col=0, parse_dates=True)
    g.index.name = "utc"
    met = pd.read_csv(QUI / "ingressi/meteo_ecmwf.csv", parse_dates=["utc"]).set_index("utc")
    from stagnone2d import riempi_con_marea

    for c in g:
        g[c] = g[c].where((g[c] - g[c].rolling("3h", center=True).median()).abs() < 0.10)  # scatti isolati
    v = g.mean(axis=1)
    v[(g.pr1 - g.pr2).abs() > 0.05] = np.nan
    l = pd.read_csv(SITO / "dati/profondita/profondita_laser.csv")
    ore = {}  # ora e livello di ogni passaggio del laser
    import json

    P = json.loads((SITO / "dati/profondita/profili.json").read_text(encoding="utf-8"))
    zero = P["livello"]
    for q in P["profili"]:
        ore[q["data"]] = (pd.Timestamp(f"{q['data']} {q['ora']}"), q["livello"])
    for d, q in l.groupby("data"):
        ore.setdefault(d, (None, float(q.livello_acqua_m.median())))
    z = v.interpolate(limit=12)
    R = [
        (d, t, liv - zero - z.asof(t))
        for d, (t, liv) in sorted(ore.items())
        if t is not None and t >= v.index[0]
    ]
    for d, t, s in R:
        print(f"   laser del {d}: il mareografo va corretto di {100 * s:+.0f} cm")
    prima = np.mean([s for _, t, s in R if t < SPOSTATO])
    print(
        f"zero del mareografo nel 2024: {100 * prima:+.1f} cm, da {sum(t < SPOSTATO for _, t, _ in R)} passaggi"
    )
    calc = lambda q: q - (riempi_con_marea(q, met.surface_pressure) - q).mean()
    a, b = v[:SPOSTATO], v[SPOSTATO:]
    ib = lambda q: (
        q.resample("1D").mean()
        + 0.0101 * (met.surface_pressure.resample("1D").mean().reindex(q.resample("1D").mean().index) - 1013)
    )
    A, B = ib(v["2024-04-01":"2024-08-31"]), ib(v["2025-04-01":"2025-08-31"])
    salto = B.mean() - A.mean()
    print(
        f"aprile-agosto 2025 meno aprile-agosto 2024, tolta la pressione: {100 * salto:+.1f} cm -> tolti dal 2025"
    )
    v = pd.concat([a[a.index < SPOSTATO], b - salto])
    vuoti = v.isna().mean()
    w = riempi_con_marea(v, met.surface_pressure) + prima
    rng = np.random.default_rng(1)
    E = []  # quanto sbaglia il riempimento: si nascondono 24 ore vere alla volta
    for i in rng.integers(0, len(v) - 144, 150):
        if v.iloc[i : i + 144].isna().mean() < 0.1:
            E.append((i, None))
    q = v.copy()
    mask = np.zeros(len(v), bool)
    for i, _ in E[::3]:
        mask[i : i + 144] = True
    q[mask] = np.nan
    r = (riempi_con_marea(q, met.surface_pressure) - v)[mask].dropna()
    print(
        "vuoti %.1f%%; errore del riempimento su %d ore nascoste: %.1f cm (con una retta %.1f)"
        % (100 * vuoti, len(r) / 6, 100 * r.std(), 100 * (q.interpolate() - v)[mask].dropna().std())
    )
    w.rename("livello_m").to_csv(QUI / "ingressi/mare_livello.csv", float_format="%.4f")
    print("livello medio per mese, cm:", (100 * w.resample("1MS").mean()).round(0).astype(int).tolist())


def praterie():
    from pyproj import Transformer
    from scipy.spatial import cKDTree

    a = np.loadtxt(PAL / "stagnone_trachytopes_v3.arl", comments="#")
    x, y = Transformer.from_crs(4326, 32633, always_xy=True).transform(a[:, 0], a[:, 1])
    g = np.load(QUI / "ingressi/griglia_50m.npz")
    p, i = np.unique(np.round(np.c_[x, y], 1), axis=0, return_inverse=True)
    q = np.zeros((len(p), 5))
    np.add.at(q, (i.ravel(), a[:, 3].astype(int)), a[:, 4])
    X, Y = np.meshgrid(g["x"], g["y"])
    A = g["acqua"]
    al = cKDTree(p)
    out = np.zeros(A.shape + (4,))
    r, c = np.where(A)
    vicini = al.query_ball_point(np.c_[X[A], Y[A]], 45.0)
    lontani = 0
    for k, (i, j) in enumerate(zip(r, c)):
        n = vicini[k]
        if not n:
            d, n = al.query([X[i, j], Y[i, j]], 1)
            n = [n]
            lontani += d > 80
        out[i, j] = q[n][:, 1:].mean(0)
    s = out.sum(2, keepdims=True)
    out = np.where(s > 0, out / np.maximum(s, 1e-9), np.array([1.0, 0, 0, 0]))
    L = g["laguna"]
    ha = PRJ and out[L].sum(0) * 0.25
    np.savez_compressed(
        QUI / "ingressi/praterie_50m.npz",
        **{n: out[..., k].astype("f4") for k, n in enumerate(("sabbia", "cymodocea", "posidonia", "roccia"))},
    )
    print(
        "praterie: punti",
        len(p),
        "| celle senza dato vicino",
        lontani,
        "| ettari in laguna:",
        dict(zip(("sabbia", "cymodocea", "posidonia", "roccia"), ha.round().astype(int))),
    )


def vento():
    b = pd.read_csv(QUI / "ingressi/vento_birgi.csv", parse_dates=["utc"]).set_index("utc")
    r = np.radians(b.drct)
    calma = b.vento_ms.fillna(-1).between(0, 0.6)
    e, n = -b.vento_ms * np.sin(r), -b.vento_ms * np.cos(r)
    e[calma] = n[calma] = 0.0  # direzione variabile o calma
    B = pd.DataFrame(dict(est=e, nord=n)).dropna()
    B = B.resample("1h").mean()
    vuoti = B.est.isna().mean()
    m = pd.read_csv(QUI / "ingressi/meteo_ecmwf.csv", parse_dates=["utc"]).set_index("utc")
    r = np.radians(m.wind_direction_10m)
    M = pd.DataFrame(dict(est=-m.wind_speed_10m * np.sin(r), nord=-m.wind_speed_10m * np.cos(r)))
    B = B.reindex(M.index).interpolate(limit=3)
    print("Birgi: ore senza dato %.1f%%, riempite con ECMWF" % (100 * B.est.isna().mean()))
    B = B.where(B.notna(), M)
    B.index.name = "utc"
    B.to_csv(QUI / "ingressi/vento_birgi_ore.csv", float_format="%.3f")
    a = pd.read_csv(PAL / "wind_AE_10min_UTC.csv", parse_dates=["datetime_utc"]).set_index("datetime_utc")
    r = np.radians(a.dir_deg)
    A = (
        pd.DataFrame(dict(est=-a.speed_10m * np.sin(r), nord=-a.speed_10m * np.cos(r)))
        .resample("1h")
        .mean()
        .dropna()
    )
    A.index.name = "utc"
    A.to_csv(QUI / "ingressi/vento_misurato_ore.csv", float_format="%.3f")
    # il vento in laguna e' una combinazione dei due, con i pesi che meglio rifanno la misura del luglio 2025. Ogni errore e' calcolato su un giorno mai usato per i pesi
    k = A.index.intersection(B.index)
    c = lambda v: (v.est + 1j * v.nord).to_numpy()
    o, g = c(A.loc[k]), np.arange(len(k)) // 24
    for nome, X in (
        ("Birgi", c(B.loc[k])[:, None]),
        ("ECMWF", c(M.loc[k])[:, None]),
        ("insieme", np.c_[c(B.loc[k]), c(M.loc[k])]),
    ):
        q = lambda s: np.linalg.lstsq(X[s], o[s], rcond=None)[0]
        e = np.concatenate([abs(o[g == d] - X[g == d] @ q(g != d)) ** 2 for d in range(g.max() + 1)])
        z = q(g >= 0)
        energia = (abs(X @ z) ** 2).mean() / (abs(o) ** 2).mean()
        print(
            f"{nome}: errore {np.sqrt(e.mean()):.2f} m/s | pesi",
            [f"{abs(w):.2f} girato di {-np.degrees(np.angle(w)):+.0f} gradi" for w in z],
            f"| energia del vento rispetto al vero {energia:.2f}",
        )
    v = (np.c_[c(B), c(M)] @ z) / np.sqrt(energia)
    V = pd.DataFrame(dict(est=v.real, nord=v.imag), index=B.index)
    V.index.name = "utc"
    V.to_csv(QUI / "ingressi/vento_laguna_ore.csv", float_format="%.3f")
    s = np.hypot(V.est, V.nord)
    print(
        "vento in laguna: media 2024 %.1f m/s, luglio-agosto 2024 %.1f, luglio 2025 %.1f"
        % (s["2024"].mean(), s["2024-07":"2024-08"].mean(), s["2025-07"].mean())
    )


def pioggia():
    """La pioggia misurata all'aeroporto ogni 12 ore, divisa fra le ore come dice ECMWF. ECMWF da solo ne mette il doppio. Dove manca la misura si usa ECMWF ridotto dello stesso fattore."""
    m = pd.read_csv(QUI / "ingressi/meteo_ecmwf.csv", parse_dates=["utc"]).set_index("utc").precipitation
    b = pd.read_csv(QUI / "ingressi/pioggia_birgi_12h.csv", parse_dates=["utc"]).set_index("utc").pioggia_mm
    T = m.index
    tot = [m[(T > t - pd.Timedelta(hours=12)) & (T <= t)].sum() for t in b.index]
    f = b.sum() / sum(tot)
    out = m * f
    misurate = 0
    for (t, v), e in zip(b.items(), tot):
        k = (T > t - pd.Timedelta(hours=12)) & (T <= t)
        out[k] = m[k] * v / e if e > 0.2 else v / 12
        misurate += k.sum()
    out.rename("pioggia_mm").to_csv(QUI / "ingressi/pioggia_ore.csv", float_format="%.4f")
    print(
        "pioggia: Birgi su ECMWF %.2f; ore coperte da una misura %.0f%%; 2024: %.0f mm (ECMWF %.0f)"
        % (f, 100 * misurate / len(m), out.loc["2024"].sum(), m.loc["2024"].sum())
    )
    print("per mese 2024:", out.loc["2024"].resample("1MS").sum().round(0).astype(int).tolist())


if __name__ == "__main__":
    for n in sys.argv[1:] or ("livello", "praterie", "vento", "pioggia"):
        globals()[n]()
