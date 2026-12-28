"""Prove con soluzione nota. Il programma si ferma con un errore se una non torna. Uso: python prove_note.py [numeri delle prove]"""

import sys
import numpy as np, pandas as pd
import stagnone2d as M

G = M.G
quali = [int(k) for k in sys.argv[1:]] or list(range(1, 12))
fallite = []
CANALE = dict(x=275415.0, y=4196501.0, largo=30.0, fondo=1.0, lungo=1150.0)


def esito(k, bene, testo):
    print(f"{'ok ' if bene else 'NO '} {k:2d}. {testo}", flush=True)
    if not bene:
        fallite.append(k)


def bacino(n, m, h, vento=0.0, pendenza=0.0, ore=30, Ks=20.0):
    """Vasca rettangolare a fondo piatto, chiusa. Con `pendenza` il livello resta fermo e l'acqua scorre in un canale uniforme."""
    A = np.zeros((n, m), bool)
    A[1:-1, 1:-1] = True
    D = np.where(A, h, 0.0).astype("f4")
    W, Z = m, lambda: np.zeros(n * m, "f4")
    mx = np.zeros((n, m), "f4")
    my = mx.copy()
    mx[:, 1:] = A[:, 1:] & A[:, :-1]
    my[1:] = A[1:] & A[:-1]
    R = np.where(A, G / Ks**2, 0.0).astype("f4").ravel()
    D, mx, my = D.ravel(), mx.ravel(), my.ravel()
    eta, qx, qy, Vx, Vy, kx, ky, ax, ay, rx, ry, cap = (Z() for _ in range(12))
    vuoto = np.zeros(0, np.int64)
    cella = (A.ravel() * (0.0 if pendenza else 1.0)).astype("f4")
    for _ in range(int(ore * 4)):
        M.attrito(eta, D, R, kx, ky, np.flatnonzero(mx), np.flatnonzero(my), W)
        M.idraulica(
            15,
            13,
            50.0,
            eta,
            D,
            cella,
            qx,
            qy,
            Vx,
            Vy,
            mx,
            my,
            kx,
            ky,
            ax,
            ay,
            rx,
            ry,
            cap,
            W,
            vuoto,
            vuoto,
            np.zeros((2, 16), "f4"),
            vento + G * h * pendenza,
            0.0,
            np.zeros(8),
            vuoto,
        )
    return eta.reshape(n, m)[1:-1, 1:-1], qx.reshape(n, m)[1:-1, 1:-1]


if 1 in quali:
    tau = 1.2 * 0.0013 * 8**2 / M.RHO
    e, _ = bacino(8, 102, 1.0, vento=tau)
    att = tau / G * 99 * 50
    v = e[3, -1] - e[3, 0]
    esito(
        1,
        abs(v / att - 1) < 0.02,
        f"vento di 8 m/s su 5 km chiusi, fondo 1 m: dislivello {100 * v:.2f} cm, atteso {100 * att:.2f}",
    )
if 2 in quali:
    _, q = bacino(8, 42, 1.0, pendenza=2e-5, ore=12)
    f = 20 * np.sqrt(2e-5)
    esito(
        2,
        abs(q[3, 20] / f - 1) < 0.01,
        f"corrente uniforme, pendenza 2 cm al km: {q[3, 20]:.4f} m/s, formula di Strickler {f:.4f}",
    )
nuova = lambda **k: M.Stagnone(**{**dict(inizio="2024-05-15", giorni=5, vento="ecmwf"), **k})


def senza_aria(f):
    a = M.superficie
    M.superficie = lambda *k: None
    try:
        return f()
    finally:
        M.superficie = a


if 3 in quali:
    m = nuova()
    m.C[M.NORD][m.cella > 0] = 1.0
    m.avanza(720)
    c = m.C[M.NORD][m.cella > 0]
    s = np.abs(m.H - m.D - m.eta)[m.cella > 0].max()
    esito(
        3,
        c.min() > -1e-9 and c.max() < 1 + 1e-9 and s < 1e-6,
        f"dopo 12 ore la quota d'acqua resta fra {c.min():.3f} e {c.max():.3f}; livello e volume coerenti entro {s:.0e} m",
    )
if 4 in quali:
    m = nuova()
    senza_aria(lambda: m.avanza(1440))
    s = np.abs(m.C[M.S][m.cella > 0] - m.par["S_mare"]).max()
    esito(4, s < 1e-6, f"senza evaporazione ne' pioggia il sale resta uniforme: scarto massimo {s:.0e}")
if 5 in quali:  # bilancio dell'acqua: quello che entra dalle bocche meno l'evaporazione deve fare il volume
    m = nuova()
    L = np.pad(m.interna, 1)
    v0 = m.H[L].sum() * 2500.0
    e0 = m.Ev[L].sum() * 2500.0
    q = 0.0
    for _ in range(
        288
    ):  # portata media dei 5 minuti dagli stessi volumi usati dal trasporto: si legge prima che vengano azzerati
        f = M.trasporta
        F = {}

        def spia(C, H, Hn, Vx, Vy, *k):
            F["x"], F["y"] = Vx.copy(), Vy.copy()
            return f(C, H, Hn, Vx, Vy, *k)

        M.trasporta = spia
        m.avanza(5)
        M.trasporta = f
        x, y = F["x"].reshape(L.shape), F["y"].reshape(L.shape)
        l = L.astype(float)
        q += ((x[:, 1:] * (l[:, 1:] - l[:, :-1])).sum() + (y[1:] * (l[1:] - l[:-1])).sum()) * 50.0
    dv = m.H[L].sum() * 2500.0 - v0
    ev = m.Ev[L].sum() * 2500.0 - e0
    esito(
        5,
        abs(dv - (q - ev)) < 1e-6 * v0,
        f"bilancio dell'acqua in un giorno: volume {dv:+.0f} m3, entrati {q:+.0f}, evaporati {ev:.0f}, errore {dv - q + ev:+.1f}",
    )
if 6 in quali:

    def f():
        m = nuova(apertura=dict(CANALE, largo=10.0, portata=1.0))
        v = 0.0
        for _ in range(144):
            n = m.box[M.CANALE, -1]
            m.avanza(5)
            v += m.can[7] * n
        return v, (m.C[M.CANALE] * m.H)[m.cella > 0].sum() * m.dx**2

    v, d = senza_aria(f)
    esito(
        6,
        abs(d / v - 1) < 0.01,
        f"pompa da 1 m3/s per 12 ore: usciti dal canale {v:.0f} m3 d'acqua di mare, ritrovati in laguna {d:.0f}",
    )
if 7 in quali:
    m = nuova(apertura=CANALE)
    q = []
    for _ in range(48):
        m.avanza(30)
        lag = m.eta.ravel()[m.sbocco].mean()
        mare = m.liv[1, m.t]
        h = 1 + 0.5 * (mare + lag)
        q.append(
            (
                m.can[0],
                np.sign(mare - lag)
                * 30
                * 30
                * h
                * (30 * h / (30 + 2 * h)) ** (2 / 3)
                * np.sqrt(abs(mare - lag) / m.canale_lungo),
            )
        )
    q = np.array(q)
    s = np.sqrt(((q[:, 0] - q[:, 1]) ** 2).mean())
    esito(
        7,
        s < 0.15 * np.abs(q[:, 0]).max(),
        f"canale libero di 30 m: portata fra {q[:, 0].min():.1f} e {q[:, 0].max():.1f} m3/s, scarto tipico dalla formula {s:.2f}",
    )
if 8 in quali:  # il mare scende di 60 cm in sei ore: i bassifondi si devono asciugare senza errori
    t = pd.date_range("2024-05-14", periods=600, freq="30min")
    g = pd.Series(np.interp(np.arange(600) / 2.0, [0, 30, 36, 60, 66, 400], [0, 0, -0.6, -0.6, 0.1, 0.1]), t)
    m = nuova(forzanti=dict(livelli=dict(nord=g, sud=g)), scavo_nord=(50, 1.2))
    minimo = 9.0
    asciutte = 0

    def f():
        global minimo, asciutte
        for _ in range(60):
            m.avanza(60)
            h = m.H[m.cella > 0]
            minimo = min(minimo, h.min())
            asciutte = max(asciutte, int((h < 0.05).sum()))

    senza_aria(f)
    c = m.C[M.NORD :, m.cella > 0]
    s = np.abs(m.C[M.S][m.cella > 0] - m.par["S_mare"]).max()
    esito(
        8,
        minimo > 0 and c.min() > -1e-9 and c.max() < 1 + 1e-9 and s < 1e-3,
        f"mare a -60 cm: acqua minima in una cella {minimo:.3f} m, {asciutte} celle quasi asciutte, sale uniforme entro {s:.0e}",
    )
if (
    9 in quali
):  # l'acqua va dalla laguna nel canale per due ore e torna indietro senza aver toccato il mare: deve conservare eta', sale e origine
    m = nuova(apertura=dict(CANALE, portata=-3.0))
    m.C[M.ETA], m.C[M.S], m.C[M.NORD] = 33.0, 45.0, 0.7
    m.can[0] = -3.0
    m.box[:] = m._dal_mare(25.0)[:, None]
    m.avanza(120)
    m.can[0] = m.can[5] = 3.0
    prima = m.box[:, -1].copy()
    m.avanza(5)
    esito(
        9,
        abs(prima[M.ETA] - 33) < 0.5 and abs(prima[M.S] - 45) < 0.5 and prima[M.NORD] > 0.68,
        f"acqua uscita nel canale e tornata: eta' al rientro {prima[M.ETA]:.1f} giorni (era 33), sale {prima[M.S]:.1f} (45), da nord {prima[M.NORD]:.2f} (0,70)",
    )
if 10 in quali:  # evaporazione nota: vasca di sale, stessa massa prima e dopo
    m = nuova()
    m0 = (m.C[M.S] * m.H)[m.cella > 0].sum()
    C = m.C.reshape(5, -1)
    [
        M.superficie(
            C,
            m.H.ravel(),
            m.Tb.ravel(),
            m.Ev.ravel(),
            m.celle,
            300.0,
            28.0,
            50.0,
            6.0,
            600.0,
            0.0,
            0.0,
            1013.0,
            0.85,
            1.0,
            15.0,
            3.75e5,
        )
        for _ in range(288)
    ]
    m1 = (m.C[M.S] * m.H)[m.cella > 0].sum()
    esito(
        10,
        abs(m1 / m0 - 1) < 1e-9,
        f"un giorno di sole pieno: evaporati {1000 * m.Ev[m.cella > 0].mean():.1f} mm, massa di sale invariata entro {abs(m1 / m0 - 1):.0e}",
    )
if (
    11 in quali
):  # il mare scende di 45 cm, piu' che in tutto il 2024, e il canale tira acqua da un bassofondo: non deve prenderne piu' di quella che c'e'
    t = pd.date_range("2024-05-14", periods=600, freq="30min")
    g = pd.Series(
        np.interp(np.arange(600) / 2.0, [0, 30, 36, 90, 96, 400], [0, 0, -0.45, -0.45, 0.1, 0.1]), t
    )
    peggio, q = 9.0, 0.0
    m = nuova(
        griglia="griglia_50m_palermo",
        forzanti=dict(livelli=dict(nord=g, sud=g)),
        apertura=dict(CANALE, largo=60.0),
    )
    for _ in range(80):
        m.avanza(60)
        peggio = min(peggio, float(m.H.ravel()[m.sbocco].min()))
        q = min(q, m.can[0])
    s = m.C[M.S][m.cella > 0]
    esito(
        11,
        peggio > 0.1 and np.isfinite(m.C).all() and s.min() > 37 and s.max() < 45,
        f"mare a -45 cm e canale di 60 m che tira fino a {-q:.0f} m3/s: allo sbocco restano almeno {100 * peggio:.0f} cm d'acqua, sale fra {s.min():.1f} e {s.max():.1f}",
    )
print("PROVE FALLITE: " + ", ".join(map(str, fallite)) if fallite else "tutte le prove superate")
sys.exit(bool(fallite))
