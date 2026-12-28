"""Le correnti ora per ora di tre giorni veri, scelti perche' somigliano ai casi piu' comuni:
la brezza d'estate (il giorno con vento e marea piu' vicini alla media di luglio e agosto 2024), un maestrale e uno scirocco di forza normale.
Le ore sono quelle italiane d'estate (UTC+2). Scrive risultati/giorni/NOME.npz. Uso: python giorni.py [nome]
"""

import json, sys
from pathlib import Path
import numpy as np, pandas as pd
import stagnone2d as M

QUI = Path(__file__).resolve().parent
OUT = QUI / "risultati/giorni"
OUT.mkdir(parents=True, exist_ok=True)
GIORNI = dict(brezza="2024-07-27", maestrale="2024-07-02", scirocco="2024-07-06")
PAR = dict(attrito="uniforme", Ks=10.0, cd=0.0025, soglia_nord=0.67)


def calcola(nome, par=PAR):
    inizio = pd.Timestamp(GIORNI[nome]) - pd.Timedelta(hours=2)
    m = M.Stagnone(inizio=str(inizio - pd.Timedelta(days=3)), giorni=5, **par)
    m.avanza(3 * 1440 - 30)
    E, N, liv, ven, q = [], [], [], [], []
    for h in range(24):  # media dell'ora intorno a ogni ora esatta
        e, n = np.zeros(m.X.shape), np.zeros(m.X.shape)
        p = []
        for k in range(6):
            m.avanza(10)
            a, b = m.velocita()
            e += a / 6
            n += b / 6
            p.append(m.portate())
            w = m.met[m.t // 5]
        E.append(e)
        N.append(n)
        q.append([np.mean([x[k] for x in p]) for k in ("nord", "sud")])
        t = m.t - 30
        w = m.met[t // 5]
        ven.append((float(np.hypot(w[2], w[3])), float(np.degrees(np.arctan2(-w[2], -w[3])) % 360)))
        liv.append(float(m.liv[0, t]))
    E, N, q = np.array(E), np.array(N), np.array(q)
    v = 100 * np.hypot(E, N)[:, m.interna]
    np.savez_compressed(
        OUT / f"{nome}.npz",
        est=E.astype("f4"),
        nord=N.astype("f4"),
        acqua=m.g["acqua"],
        laguna=m.interna,
        x=m.g["x"],
        y=m.g["y"],
        livello=liv,
        vento=ven,
        portate=q,
        giorno=GIORNI[nome],
        parametri=json.dumps(par),
    )
    print(
        f"{nome} {GIORNI[nome]}: vento {np.mean([a for a, _ in ven]):.1f} m/s | velocita' in laguna: media {v.mean():.1f} cm/s, 95% {np.percentile(v, 95):.1f}, massima {v.max():.0f} | portata netta nord {q[:, 0].mean():+.0f}, sud {q[:, 1].mean():+.0f} m3/s; nord fra {q[:, 0].min():.0f} e {q[:, 0].max():.0f}",
        flush=True,
    )


if __name__ == "__main__":
    for n in sys.argv[1:] or GIORNI:
        calcola(n)
