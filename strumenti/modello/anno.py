"""Simula un periodo e salva quello che serve per i confronti. Uso: python anno.py NOME ['{"Ks":20}'] [inizio] [fine] [ripresa]

In risultati/anno/ scrive, per ogni prova:
    NOME_punti.csv.gz    sale, temperatura ed eta' ogni 3 ore nei sei punti di ARPA
    NOME_settori.csv.gz  gli stessi valori, piu' origine dell'acqua e portate alle bocche, medie orarie dei cinque settori del sito
    NOME_mappe.npz       medie di ogni mese su tutta la griglia
    NOME.json            impostazioni e tempi
Con "ripresa" si parte dallo stato salvato da un'altra prova (NOME_stato.npz) invece che da una laguna piena di mare.
"""

import json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
import stagnone2d as M

QUI = Path(__file__).resolve().parent
OUT = QUI / "risultati/anno"
OUT.mkdir(parents=True, exist_ok=True)
SETTORI = ("bocca_nord", "nord", "centro", "soglia", "sud")
CAMPI = {"sale": M.S, "temp": M.T, "eta": M.ETA, "da_nord": M.NORD, "da_canale": M.CANALE}
PUNTI = {
    "SM01": (276321.0, 4197371.0),
    "SM02": (276895.0, 4196892.0),
    "SM05": (276956.0, 4194638.0),
    "SM06": (277630.0, 4193356.0),
    "SM07": (276212.0, 4193363.0),
    "SM08": (276239.0, 4191665.0),
}  # stazioni ARPA, EPSG:32633


def simula(nome, par=None, inizio="2023-12-01", fine="2025-01-01", ripresa=None, stato=None):
    par = dict(par or {})
    t0 = time.time()
    a, b = pd.Timestamp(inizio), pd.Timestamp(fine)
    m = M.Stagnone(inizio=inizio, giorni=(b - a).days + 1, **par)
    if ripresa:
        z = np.load(OUT / f"{ripresa}_stato.npz")
        m.C[:] = z["C"]
        m.Tb[:] = z["Tb"]
        m.eta[:] = np.where(m.A, z["eta"], 0)
        m.qx[:], m.qy[:] = z["qx"], z["qy"]
        m.H[:] = np.where(m.A, np.maximum(m.D + m.eta, 0.031), 0.0)
        assert str(z["ora"]) == str(a), "lo stato salvato e' di un altro momento"
    Z = {k: m.g[f"s_{k}"] for k in SETTORI}
    c = {k: m.cella_di(*v) for k, v in PUNTI.items()}
    P, R, mesi, acc, n = [], [], [], None, 0
    I = m.g["acqua"].astype(bool)
    ore = int((b - a).total_seconds() // 3600)
    for k in range(ore):
        m.avanza(60)
        u = m.ora
        F = {q: m.campo(j) for q, j in CAMPI.items()}
        p = m.portate()
        r = dict(
            utc=u,
            q_nord=p["nord"],
            q_sud=p["sud"],
            q_canale=m.can[0],
            mare_nord=float(m.liv[0, m.t]),
            mare_sud=float(m.liv[1, m.t]),
        )
        for q in F:
            for z in Z:
                r[f"{q}_{z}"] = F[q][Z[z]].mean()
        R.append(r)
        if u.hour % 3 == 0:
            P.append(dict(utc=u, **{f"{q}_{s}": F[q][c[s]] for q in ("sale", "temp", "eta") for s in c}))
        e, v = m.velocita()
        q = [*F.values(), np.hypot(e, v), e, v, m.eta[1:-1, 1:-1].astype(float)]
        acc = [x * 1.0 for x in q] if acc is None else [x + y for x, y in zip(acc, q)]
        n += 1
        dopo = u + pd.Timedelta(hours=1)
        if u.hour == 0 and not (np.isfinite(m.C).all() and m.C[M.S][m.cella > 0].min() > 25):
            raise FloatingPointError(f"calcolo saltato il {u}")
        if dopo.month != u.month or k == ore - 1:
            mesi.append((u.strftime("%Y-%m"), np.stack([x / n for x in acc]).astype("f4")))
            acc, n = None, 0
        if stato and str(u) == str(pd.Timestamp(stato)):
            np.savez_compressed(
                OUT / f"{nome}_stato.npz", C=m.C, Tb=m.Tb, eta=m.eta, qx=m.qx, qy=m.qy, ora=str(u)
            )
    pd.DataFrame(P).to_csv(OUT / f"{nome}_punti.csv.gz", index=False, float_format="%.3f")
    pd.DataFrame(R).to_csv(OUT / f"{nome}_settori.csv.gz", index=False, float_format="%.4f")
    np.savez_compressed(
        OUT / f"{nome}_mappe.npz",
        mesi=np.array([k for k, _ in mesi]),
        campi=np.array([*CAMPI, "velocita", "est", "nord", "livello"]),
        mappe=np.stack([v for _, v in mesi]),
        acqua=I,
        laguna=m.interna,
        x=m.g["x"],
        y=m.g["y"],
    )
    (OUT / f"{nome}.json").write_text(
        json.dumps(
            dict(
                nome=nome,
                parametri=par,
                inizio=inizio,
                fine=fine,
                ripresa=ripresa,
                secondi=round(time.time() - t0),
                evaporazione_netta_mm=round(float(m.Ev[m.cella > 0].mean() * 1000), 1),
                scavo_m3=round(getattr(m, "scavo_m3", 0)),
            ),
            indent=1,
        )
    )
    print(nome, "finito in", round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    simula(
        a[0],
        json.loads(a[1]) if len(a) > 1 else None,
        *(a[2:4] or ("2023-12-01", "2025-01-01")),
        ripresa=a[4] if len(a) > 4 and a[4] != "-" else None,
        stato=a[5] if len(a) > 5 else None,
    )
