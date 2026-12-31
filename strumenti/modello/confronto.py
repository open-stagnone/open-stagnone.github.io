"""Il modello contro le misure del 2024, mai usate per tararlo: sale e temperatura di ARPA in sei punti ogni mese, temperatura di Landsat nei cinque settori.

Di ARPA si conosce il mese e non il giorno: il valore misurato si confronta con la media del mese calcolata, e si guarda se cade fra il minimo e il massimo del mese.
Scrive risultati/confronto_arpa.csv e risultati/punteggi.csv. Uso: python confronto.py [nomi]
"""

import json, sys
from pathlib import Path
import numpy as np, pandas as pd

QUI = Path(__file__).resolve().parent
SITO = QUI.parents[1]
OUT = QUI / "risultati/anno"
SP = ["SM01", "SM02", "SM05", "SM06", "SM07", "SM08"]
arpa = pd.read_csv(SITO / "dati/acqua/arpa_2024.csv").set_index(["mese", "punto"])
rms = lambda v: float(np.sqrt(np.nanmean(np.square(np.asarray(v, float)))))


def landsat(nome):
    """Temperatura calcolata all'ora di ogni passaggio Landsat, contro la mediana del settore vista dal satellite."""
    d = json.loads((SITO / "dati/temperatura/serie.json").read_text(encoding="utf-8"))
    q = pd.to_datetime(d["quando"]) + pd.Timedelta(hours=10 if len(d["quando"][0]) <= 10 else 0)
    s = pd.read_csv(OUT / f"{nome}_settori.csv.gz", parse_dates=["utc"]).set_index("utc")
    e = []
    for z in ("bocca_nord", "nord", "centro", "soglia", "sud"):
        for u, v in zip(q, d["valori"][z]):
            k = u.round("1h")
            if v is not None and k in s.index:
                e.append((z, u, v, s.at[k, f"temp_{z}"]))
    return pd.DataFrame(e, columns=["settore", "utc", "landsat", "modello"])


def voti(nome):
    p = pd.read_csv(OUT / f"{nome}_punti.csv.gz", parse_dates=["utc"])
    p["mese"] = (p.utc - pd.Timedelta(hours=1)).dt.strftime("%Y-%m")
    giorno = p[p.utc.dt.hour.between(6, 15)]
    R = []
    for (m, s), o in arpa.iterrows():
        q, g = p[p.mese == m], giorno[giorno.mese == m]
        if len(q) < 100:
            continue
        R.append(
            dict(
                prova=nome,
                mese=m,
                punto=s,
                sale_arpa=o.salinita_psu,
                sale=q[f"sale_{s}"].mean(),
                sale_min=q[f"sale_{s}"].min(),
                sale_max=q[f"sale_{s}"].max(),
                temp_arpa=o.temperatura_c,
                temp=g[f"temp_{s}"].mean(),
                temp_min=g[f"temp_{s}"].min(),
                temp_max=g[f"temp_{s}"].max(),
                eta=q[f"eta_{s}"].mean(),
            )
        )
    return pd.DataFrame(R)


def giorno_ignoto(nome, sigma=1.0):
    """Le sonde di un mese scendono di solito nello stesso giorno, che pero' non si conosce. Per ogni giorno del mese si confrontano insieme i sei punti:
    `verosimile` e' la probabilita' media su tutti i giorni possibili (piu' alta e' meglio), `giorno_buono` l'errore nel giorno che torna meglio.
    """
    p = pd.read_csv(OUT / f"{nome}_punti.csv.gz", parse_dates=["utc"])
    p = p[p.utc.dt.hour.between(6, 15)]
    d = p.groupby(p.utc.dt.date)[[f"sale_{s}" for s in SP]].mean()
    d.index = pd.to_datetime(d.index)
    L, B = [], []
    for m in range(1, 13):
        q = d[(d.index.year == 2024) & (d.index.month == m)]
        if len(q) < 20:
            continue
        o = np.array([arpa.loc[(f"2024-{m:02d}", s), "salinita_psu"] for s in SP])
        e = ((q.to_numpy() - o) ** 2).sum(1)
        L.append(float(np.log(np.mean(np.exp(-(e - e.min()) / (2 * sigma**2)))) - e.min() / (2 * sigma**2)))
        B.append(np.sqrt(e.min() / 6))
    return dict(verosimile=float(np.mean(L)), giorno_buono=float(np.sqrt(np.mean(np.square(B)))))


def riassumi(R):
    d = R.sale - R.sale_arpa
    e = R.temp - R.temp_arpa
    caldo = R.mese.between("2024-05", "2024-09")
    pm = R[caldo].groupby("punto")[["sale", "sale_arpa"]].mean()
    mm = R.groupby("mese")[["sale", "sale_arpa"]].mean()
    fuori = np.maximum(0, np.maximum(R.sale_min - R.sale_arpa, R.sale_arpa - R.sale_max))
    ls = landsat(R.prova.iloc[0])
    f = ls.modello - ls.landsat
    return dict(
        mesi=R.mese.nunique(),
        sale_errore=rms(d),
        sale_scarto=d.mean(),
        sale_corr=np.corrcoef(R.sale, R.sale_arpa)[0, 1],
        estate_errore=rms(d[caldo]),
        estate_scarto=d[caldo].mean(),
        fra_i_punti=rms(pm.sale - pm.sale_arpa - (pm.sale - pm.sale_arpa).mean()),
        corr_punti=np.corrcoef(pm.sale, pm.sale_arpa)[0, 1],
        fra_i_mesi=rms(mm.sale - mm.sale_arpa),
        dentro_perc=100 * (fuori == 0).mean(),
        fuori_di=fuori[fuori > 0].mean(),
        temp_errore=rms(e),
        temp_scarto=e.mean(),
        landsat_n=len(ls),
        landsat_errore=rms(f),
        landsat_scarto=f.mean(),
        **giorno_ignoto(R.prova.iloc[0]),
    )


def scelta_incrociata(T, giri=4000):
    """Il sale e' servito anche a scegliere fra le ipotesi. Quanto migliora solo per questo? Si sceglie su sei mesi presi a caso e si prova sugli altri sei."""
    D = T.assign(d=(T.sale - T.sale_arpa) ** 2).pivot_table(index="prova", columns="mese", values="d")
    rng = np.random.default_rng(0)
    E = []
    for _ in range(giri):
        a = rng.permutation(12)
        k = D.iloc[:, a[:6]].mean(axis=1).idxmin()
        E.append((D.loc[k].iloc[a[6:]].mean() ** 0.5, D.loc[k].iloc[a[:6]].mean() ** 0.5))
    E = np.array(E)
    fisso = float(np.sqrt(((T.sale_arpa - T.sale_arpa.mean()) ** 2).mean()))
    q = dict(
        mesi_mai_visti=round(float(E[:, 0].mean()), 2),
        mesi_della_scelta=round(float(E[:, 1].mean()), 2),
        sempre_la_media=round(fisso, 2),
    )
    (QUI / "risultati/scelta_incrociata.json").write_text(json.dumps(q, indent=1))
    return q


if __name__ == "__main__":
    nomi = sys.argv[1:] or [f.stem for f in sorted(OUT.glob("*.json")) if "__" not in f.stem]
    T = {n: voti(n) for n in nomi if (OUT / f"{n}.json").exists()}
    pd.concat(T.values()).to_csv(QUI / "risultati/confronto_arpa.csv", index=False, float_format="%.3f")
    if len(T) > 3:
        print(
            "scelta incrociata:",
            scelta_incrociata(pd.concat([t for n, t in T.items() if n != "soglia_bassa_uguale"])),
        )  # quella ripete quasi il riferimento
    P = pd.DataFrame({n: riassumi(t) for n, t in T.items()}).T
    P.index.name = "prova"
    P.sort_values("sale_errore").to_csv(QUI / "risultati/punteggi.csv", float_format="%.3f")
    if (
        "base" in P.index
    ):  # reggono quelle con meno di 2 psu di errore e meno di 1 di scarto medio; soglia_bassa_uguale ripete quasi il riferimento e si conta una volta sola
        K = [
            n
            for n in P.index
            if P.at[n, "sale_errore"] < 2
            and abs(P.at[n, "sale_scarto"]) < 1
            and n not in ("base", "soglia_bassa_uguale")
        ]
        (QUI / "risultati/ipotesi_che_reggono.json").write_text(json.dumps(["base", *K], indent=1))
        print("reggono:", ["base", *K])
    pd.set_option("display.width", 250)
    print(P.sort_values("sale_errore").round(2).to_string())
