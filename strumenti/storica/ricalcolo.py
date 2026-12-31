"""La temperatura rifatta dalla radiazione, con lo stesso metodo e la stessa atmosfera per tutti i 43 anni.

L'archivio Landsat corregge l'atmosfera con dati diversi prima e dopo il 2000, e sul mare si vede: prima del 2000 Landsat 5 legge 1-3 gradi in meno del vero.
Qui si parte dalla radiazione misurata dal satellite (ST_TRAD) e si usa il metodo di Ermida e altri, 2020 (https://doi.org/10.3390/rs12091471), con i loro coefficienti per ogni Landsat
e il vapore d'acqua di ERA5 all'ora del passaggio. L'emissivita' dell'acqua e' 0,99 ovunque.
Scrive risultati/ricalcolo.csv: per ogni passaggio, mare e settori con il metodo dell'archivio (_c) e con quello nuovo (_n). Uso: python ricalcolo.py
"""

import re, sys, warnings

warnings.filterwarnings("ignore")
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

QUI = Path(__file__).resolve().parent
SITO = QUI.parents[1]
sys.path.insert(0, str(QUI.parent))
import numpy as np, pandas as pd, prepara_temperatura as P

K = {
    4: (671.62, 1284.30),
    5: (607.76, 1260.56),
    7: (666.09, 1282.71),
    8: (774.8853, 1321.0789),
    9: (799.0284, 1329.2405),
}
EMISSIVITA = 0.99
SMW = {
    4: [
        (0.9755, -205.2767, 212.0051),
        (1.0155, -233.8902, 230.4049),
        (1.0672, -257.1884, 239.3072),
        (1.1499, -286.2166, 244.8497),
        (1.2277, -316.7643, 253.0033),
        (1.3649, -361.8276, 258.5471),
        (1.5085, -410.1157, 265.1131),
        (1.7045, -472.4909, 270.7000),
        (1.5886, -442.9489, 277.1511),
        (2.0215, -571.8563, 279.9854),
    ],
    5: [
        (0.9765, -204.6584, 211.1321),
        (1.0229, -235.5384, 230.0619),
        (1.0817, -261.3886, 239.5256),
        (1.1738, -293.6128, 245.6042),
        (1.2605, -327.1417, 254.2301),
        (1.4166, -377.7741, 259.9711),
        (1.5727, -430.0388, 266.9520),
        (1.7879, -498.1947, 272.8413),
        (1.6347, -457.8183, 279.6160),
        (2.1168, -600.7079, 282.4583),
    ],
    7: [
        (0.9764, -205.3511, 211.8507),
        (1.0201, -235.2416, 230.5468),
        (1.0750, -259.6560, 239.6619),
        (1.1612, -289.8190, 245.3286),
        (1.2425, -321.4658, 253.6144),
        (1.3864, -368.4078, 259.1390),
        (1.5336, -417.7796, 265.7486),
        (1.7345, -481.5714, 271.3659),
        (1.6066, -448.5071, 277.9058),
        (2.0533, -581.2619, 280.6800),
    ],
    8: [
        (0.9751, -205.8929, 212.7173),
        (1.0090, -232.2750, 230.5698),
        (1.0541, -253.1943, 238.9548),
        (1.1282, -279.4212, 244.0772),
        (1.1987, -307.4497, 251.8341),
        (1.3205, -348.0228, 257.2740),
        (1.4540, -393.1718, 263.5599),
        (1.6350, -451.0790, 268.9405),
        (1.5468, -429.5095, 275.0895),
        (1.9403, -547.2681, 277.9953),
    ],
    9: [
        (0.9751, -206.2187, 213.0526),
        (1.0093, -232.7408, 230.9401),
        (1.0539, -253.4430, 239.2572),
        (1.1267, -279.1685, 244.2379),
        (1.1961, -306.7961, 251.8873),
        (1.3155, -346.5312, 257.2174),
        (1.4463, -390.7794, 263.3479),
        (1.6229, -447.2745, 268.5970),
        (1.5396, -427.0904, 274.6380),
        (1.9223, -541.7084, 277.4964),
    ],
}
CENTRI = (
    np.arange(10) * 6 + 3.0
)  # classi di vapore larghe 6 mm: fra un centro e l'altro si interpola, cosi' non ci sono gradini


def temperatura(L, sat, vapore):
    """Dalla radiazione (W/m2/sr/um) ai gradi."""
    k1, k2 = K[sat]
    Tb = k2 / np.log(k1 / L + 1)
    a, b, c = (np.interp(vapore, CENTRI, [q[i] for q in SMW[sat]]) for i in range(3))
    return a * Tb / EMISSIVITA + b / EMISSIVITA + c - 273.15


def main():
    g = P.griglia()
    reg, nuove, _ = P.pubblicata(g)
    z = np.load(QUI / "risultati/celle_storiche.npz")
    vecchie = {k: np.where(v == P.VUOTO, np.nan, v) for k, v in zip(z["scene"], z["valori"])}
    celle = {**vecchie, **nuove}
    v = pd.read_csv(QUI / "ingressi/era5_vapore.csv.gz", parse_dates=["utc"]).set_index("utc").vapore_mm
    T = pd.read_csv(QUI / "risultati/tutti.csv", parse_dates=["data_utc"])
    T = T[[(QUI / f"ingressi/radianza/{k}.npz").exists() for k in T.scena]].reset_index(drop=True)
    t = T.data_utc
    ore = t.dt.floor("1h")
    f = (t - ore).dt.total_seconds() / 3600
    T["vapore"] = v.reindex(ore).to_numpy() * (1 - f) + v.reindex(ore + pd.Timedelta(hours=1)).to_numpy() * f

    def uno(r):
        d = np.load(QUI / f"ingressi/radianza/{r.scena}.npz")
        buone = np.isfinite(celle[r.scena])
        out = {}
        for b, s in (("trad", 0.001), ("atran", 0.0001), ("urad", 0.001), ("drad", 0.001)):
            w = d[b].astype(float)
            c = P.a_blocchi(w * s, g.acqua & (w > 0))[g.piene]
            c[~buone] = np.nan
            out[b] = c
        n = temperatura(out["trad"], int(r.satellite), r.vapore)
        q = {f"{k}_n": P.mediana(n[m]) for k, m in g.zone.items()}
        q.update({f"mare_{b}": P.mediana(out[b][g.zone["mare"]]) for b in out})
        return q

    with ThreadPoolExecutor(8) as e:
        Q = pd.DataFrame(list(e.map(uno, T.itertuples())))
    for k in P.DALLE_CELLE:
        Q.loc[T[f"{k}_c"].isna().to_numpy(), f"{k}_n"] = np.nan
    T = pd.concat([T, Q], axis=1)
    T.round(4).to_csv(QUI / "risultati/ricalcolo.csv", index=False)
    T["anno"] = T.data_utc.dt.year
    T["sat"] = T.satellite.map({5: "5", 7: "7", 8: "8 e 9", 9: "8 e 9"})
    T["dc"], T["dn"] = T.mare_c - T.cci, T.mare_n - T.cci
    q = T.dropna(subset=["dc", "dn"])
    q["periodo"] = np.select(
        [q.anno < 1988, q.anno < 2000, q.anno < 2004], ["84-87", "88-99", "00-03"], "04-"
    )
    print("passaggi", len(T), "| vapore mancante", int(T.vapore.isna().sum()))
    print("scarto dalla serie europea sul mare: archivio / ricalcolo")
    print(
        q.groupby(["sat", "periodo"])
        .agg(
            n=("dc", "size"),
            archivio=("dc", "median"),
            archivio_sparso=("dc", lambda v: 1.4826 * (v - v.median()).abs().median()),
            nuovo=("dn", "median"),
            nuovo_sparso=("dn", lambda v: 1.4826 * (v - v.median()).abs().median()),
        )
        .round(2)
        .to_string()
    )
    a = q[q.satellite == 5].groupby("anno")[["dc", "dn"]].median().round(1)
    print("\nLandsat 5 anno per anno")
    print(a.T.to_string())
    q["tau_era"] = q.mare_atran
    print("\ntrasmissione dell'archivio a parita' di vapore (15-25 mm):")
    w = q[q.vapore.between(15, 25)]
    print(
        w.groupby(["sat", "periodo"])
        .agg(
            n=("vapore", "size"),
            vapore=("vapore", "mean"),
            trasmissione=("mare_atran", "mean"),
            radiazione_su=("mare_urad", "mean"),
        )
        .round(3)
        .to_string()
    )


if __name__ == "__main__":
    main()
