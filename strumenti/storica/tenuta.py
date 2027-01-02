"""La tendenza tiene se si cambiano le scelte? Ogni riga ne cambia una sola. Scrive risultati/tenuta.csv. Uso: python tenuta.py"""

import importlib, sys, warnings

warnings.filterwarnings("ignore")
from pathlib import Path
import numpy as np, pandas as pd

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI))
S = importlib.import_module("serie")
L5 = "Landsat 5, "


def noaa_meno_cci():
    """Le due serie del mare, NOAA ed europea, non concordano del tutto: la differenza mediana di ogni lustro."""
    c, n = (
        pd.read_csv(QUI / f"ingressi/mare_{k}.csv", parse_dates=["giorno"]).set_index("giorno").gradi
        for k in ("cci", "coraltemp")
    )
    y = pd.concat([c, n], axis=1, keys=["c", "n"]).interpolate(limit=3).dropna()
    d = y.n - y.c
    return d.groupby(d.index.year // 5 * 5).median()


def main():
    T0 = S.leggi()
    q = S.mari(T0)
    tar = S.taratura(q)
    R = []

    def prova(nome, T=T0, t=tar, togli=None):
        T = S.correggi(T, t)
        U = T[(T.tolto == "") & (~togli(T) if togli else True)].reset_index(drop=True)
        r = [S.tendenza(U, U.laguna_ok.to_numpy(float), m, giri=2)[0] for m in (None, [6, 7, 8])]
        R.append(dict(prova=nome, tutto_l_anno=r[0], estate=r[1], passaggi=len(U)))

    ore = lambda k: T0.assign(**{f"ora_{z}": k * T0[f"ora_{z}"] for z in S.Z})
    prova("riferimento")
    prova("scarto dei satelliti uguale in ogni stagione", t=S.taratura(q, False))
    prova("taratura con i soli quattro mari lontani", t=S.taratura(q[q.posto != "Marsala"]))
    prova("taratura con il solo mare di Marsala", t=S.taratura(q[q.posto == "Marsala"]))
    n = noaa_meno_cci()
    k = q.copy()
    k["d"] -= (k.quando.dt.year // 5 * 5).map(n).fillna(0)
    prova("taratura sulla serie NOAA invece di quella europea", t=S.taratura(k))
    prova("senza correggere l'ora", ore(0))
    prova("con il doppio della correzione dell'ora", ore(2))
    prova("senza Landsat 5 del 1988-1999", togli=lambda T: T.gruppo == L5 + "1988-1999")
    prova("senza Landsat 5 del 1984-1987", togli=lambda T: T.gruppo == L5 + "1984-1987")
    prova("senza Landsat 7", togli=lambda T: T.satellite == 7)
    # la temperatura rifatta dalla radiazione con un altro metodo (ricalcolo.py): la taratura si rifa' sul solo mare di Marsala, l'unico ricalcolato
    N = pd.read_csv(QUI / "risultati/ricalcolo.csv").set_index("scena")
    col_n = [c[:-2] for c in N.columns if c.endswith("_n") and f"{c[:-2]}_c" in T0.columns]
    A = T0.assign(**{f"{z}_c": N[f"{z}_n"].reindex(T0.scena).to_numpy() for z in col_n})
    qa = S.mari(A)
    prova("altro metodo per l'atmosfera (Ermida e altri, 2020)", A, S.taratura(qa[qa.posto == "Marsala"]))
    prova("fino al 2023", togli=lambda T: T.anno > 2023)
    prova("fino al 2019", togli=lambda T: T.anno > 2019)
    prova("dal 1990", togli=lambda T: T.anno < 1990)
    prova("dal 2000", togli=lambda T: T.anno < 2000)
    prova("dal 2013, solo Landsat 8 e 9", togli=lambda T: T.satellite < 8)
    U = S.correggi(T0, tar)
    U = U[U.tolto == ""].reset_index(drop=True)
    B = S.base(U)
    y = U.laguna_ok.to_numpy(float)
    a = pd.Series(y - B @ np.linalg.lstsq(B, y, rcond=None)[0]).groupby(U.anno).median()
    x = (a.index - 2005) / 10
    p = [(a.iloc[j] - a.iloc[i]) / (x[j] - x[i]) for i in range(len(a)) for j in range(i + 1, len(a))]
    R.append(
        dict(
            prova="un valore per anno, pendenza di Theil e Sen",
            tutto_l_anno=np.median(p),
            estate=np.nan,
            passaggi=len(U),
        )
    )
    R = pd.DataFrame(R)
    R.round(3).to_csv(QUI / "risultati/tenuta.csv", index=False)
    print(R.round(2).to_string(index=False))
    print("NOAA meno europea:", n.round(2).to_dict())


if __name__ == "__main__":
    main()
