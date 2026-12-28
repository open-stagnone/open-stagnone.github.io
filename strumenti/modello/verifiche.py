"""Altre due verifiche, con misure pubblicate dall'Universita' di Palermo (Zenodo 10.5281/zenodo.25524111, CC BY 4.0).

    livelli        il modello intero, spinto solo dal mareografo di Marettimo e dal vento, contro i livelli misurati alle tre stazioni nel luglio 2025
    galleggianti   35 galleggianti seguiti l'8 e 9 luglio 2025, contro quelli che il modello trascina con la corrente e una piccola quota di vento
Uso: python verifiche.py livelli|galleggianti NOME ['{"Ks":9}'] [vento]
"""

import importlib.util, json, sys
from pathlib import Path
import numpy as np, pandas as pd
import stagnone2d as M

QUI = Path(__file__).resolve().parent
PAL = QUI / "ingressi/palermo"
OUT = QUI / "risultati"
s = importlib.util.spec_from_file_location("livelli", QUI / "livelli.py")
L = importlib.util.module_from_spec(s)
s.loader.exec_module(L)


def livelli(nome, par):
    P, O = L.stazioni(), L.misure()
    m = M.Stagnone(inizio="2025-06-26", giorni=15, **par)
    c = {k: m.cella_di(*v, dove=m.g["acqua"].astype(bool)) for k, v in P.items()}
    m.avanza(5 * 1440 - 60)
    R = []
    for _ in range(9 * 144):
        m.avanza(10)
        R.append(dict(utc=m.ora, mare=m.liv[0, m.t], **{k: m.eta[i + 1, j + 1] for k, (i, j) in c.items()}))
    R = pd.DataFrame(R).set_index("utc")
    R.to_csv(OUT / f"livelli_{nome}.csv", float_format="%.4f")
    righe = []
    for k in c:
        righe.append(dict(prova=nome, stazione=k, **L.valuta(O[k].reindex(R.index), R[k])))
        righe.append(dict(prova="solo Marettimo", stazione=k, **L.valuta(O[k].reindex(R.index), R.mare)))
    print(pd.DataFrame(righe).round(2).to_string(index=False), flush=True)


def galleggianti(nome, par, vento="misurato"):
    """Livelli misurati alle bocche e vento a scelta: cosi' si giudicano le correnti, non le forzanti. Punteggi come nello studio di Palermo."""
    P, O = L.stazioni(), L.misure()
    W = M.leggi(f"vento_{vento}_ore.csv")
    d = O.sud - (O.sud.mean() - O.nord.mean())
    m = M.Stagnone(
        griglia=L.griglia_corta(P),
        inizio="2025-07-01",
        giorni=9,
        forzanti=dict(vento=W, livelli=dict(nord=O.nord, sud=d)),
        **par,
    )
    a, b = pd.Timestamp("2025-07-08 07:00"), pd.Timestamp("2025-07-09 20:00")
    m.avanza((a - m.t0).total_seconds() / 60)
    E, N, V = [], [], []
    n = int((b - a).total_seconds() / 600)
    for _ in range(n):
        e, v = m.velocita()
        E.append(e.astype("f4"))
        N.append(v.astype("f4"))
        w = m.met[m.t // 5]
        V.append((w[2], w[3]))
        m.avanza(10)
    E, N, V = map(np.array, (E, N, V))
    X, Y, A = m.g["x"], m.g["y"], m.g["acqua"].astype(bool)

    def campo(F, k, x, y):
        j, i = (x - X[0]) / 50, (Y[0] - y) / 50
        j0, i0 = int(np.floor(j)), int(np.floor(i))
        q = p = 0.0
        for r in (i0, i0 + 1):
            for c in (j0, j0 + 1):
                if 0 <= r < A.shape[0] and 0 <= c < A.shape[1] and A[r, c]:
                    w = (1 - abs(i - r)) * (1 - abs(j - c))
                    q += w * F[k, r, c]
                    p += w
        return q / p if p > 0 else 0.0

    R = pd.read_csv(PAL / "drifter_releases_Jul2025.csv", parse_dates=["t0"])
    T = pd.read_csv(PAL / "drifter_tracks_Jul2025.csv", parse_dates=["time"])
    tab = []
    for quota, corrente in ((0.02, 1), (0.03, 1), (0.02, 0), (0.03, 0), (0.0, 1)):
        out = []
        for _, r in R.iterrows():
            o = T[(T.deploy == r.deploy) & (T.source == r.drifter_id)].sort_values("time")
            if len(o) < 3:
                continue
            x, y, t, fin, S = o.x_utm.iloc[0], o.y_utm.iloc[0], r.t0, o.time.max(), []
            while t <= fin:
                S.append((t, x, y))
                f = (t - a).total_seconds() / 600
                k = min(int(f), n - 2)
                g = f - k
                w = V[k] * (1 - g) + V[k + 1] * g
                ue, un = (
                    corrente * (campo(F, k, x, y) * (1 - g) + campo(F, k + 1, x, y) * g) for F in (E, N)
                )
                x1, y1 = x + 60 * (ue + quota * w[0]), y + 60 * (un + quota * w[1])
                i, j = int(round((Y[0] - y1) / 50)), int(round((x1 - X[0]) / 50))
                if 0 <= i < A.shape[0] and 0 <= j < A.shape[1] and A[i, j]:
                    x, y = x1, y1
                t += pd.Timedelta(minutes=1)
            S = pd.DataFrame(S, columns=["t", "x", "y"]).iloc[::10]
            ts, to = (v.values.astype("datetime64[s]").astype(float) for v in (S.t, o.time))
            ox, oy = np.interp(ts, to, o.x_utm), np.interp(ts, to, o.y_utm)
            if len(S) < 3:
                continue
            d_ = np.hypot(ox - S.x, oy - S.y).values
            st = np.hypot(np.diff(ox), np.diff(oy))
            Lc = np.cumsum(np.r_[0, st])
            v = Lc > 0
            out.append(
                dict(
                    fine=d_[-1],
                    punteggio=max(0.0, 1 - (d_[v] / Lc[v]).mean()),
                    strada=np.hypot(np.diff(S.x), np.diff(S.y)).sum() / st.sum(),
                )
            )
        q = pd.DataFrame(out)
        tab.append(
            dict(
                prova=nome,
                vento=vento,
                quota_vento=quota,
                corrente="si" if corrente else "no",
                galleggianti=len(q),
                distanza_finale_m=q.fine.mean(),
                mediana_m=q.fine.median(),
                punteggio=q.punteggio.mean(),
                strada=q.strada.mean(),
            )
        )
    q = pd.DataFrame(tab)
    q.to_csv(OUT / f"galleggianti_{nome}_{vento}.csv", index=False, float_format="%.3f")
    print(q.round(2).to_string(index=False), flush=True)


if __name__ == "__main__":
    a = sys.argv
    par = json.loads(a[3]) if len(a) > 3 else dict(attrito="uniforme", Ks=10.0, cd=0.0025, soglia_nord=0.67)
    livelli(a[2], par) if a[1] == "livelli" else galleggianti(a[2], par, a[4] if len(a) > 4 else "misurato")
