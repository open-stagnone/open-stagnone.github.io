"""Stagnone 2D: livelli, correnti, sale, temperatura ed eta' dell'acqua nella laguna, minuto per minuto.

Che cosa calcola
    Acque basse mediate sulla verticale, in forma di inerzia locale: pendenza del livello, vento e attrito del fondo.
    Coriolis e accelerazione convettiva sono trascurate: in un metro d'acqua con le praterie l'attrito le supera di oltre dieci volte.
    Griglia sfalsata, schema avanti-indietro, attrito implicito. I bassifondi possono asciugarsi.
    Sale, calore, eta' e origine dell'acqua si spostano con gli stessi volumi del calcolo idraulico: acqua e sale si conservano.
    L'eta' e' il tempo passato dall'ultimo contatto con il mare aperto, che comincia al bordo della griglia, fuori dalle bocche.

Che cosa non calcola
    Il giro verticale dell'acqua sotto vento, le onde, gli scarichi e la pioggia che arriva da terra.

Le celle sono di 50 metri, ma ognuna ricorda i 25 quadrati da 10 metri che contiene: un canale stretto porta comunque la sua acqua.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

QUI = Path(__file__).resolve().parent
G, RHO, CP, SB = 9.81, 1026.0, 3990.0, 5.670374419e-8
S, T, ETA, NORD, CANALE = range(
    5
)  # sale (g/kg), temperatura (C), eta' (giorni), quota entrata da nord, quota entrata dal canale
BLOCCO = 5  # minuti fra un aggiornamento e l'altro di sale, calore e attrito
ASSE_NORD = np.array(
    [(276470, 4198430), (276390, 4198150), (276340, 4197650), (276230, 4197250)], float
)  # la via piu' breve e gia' piu' fonda (EPSG:32633)
MAREE = (
    28.9841042,
    30.0,
    28.4397295,
    30.0821373,
    15.0410686,
    13.9430356,
    14.9589314,
    13.3986609,
)  # gradi l'ora: M2 S2 N2 K2 K1 O1 P1 Q1


# ------------------------------------------------------------------------------------------------ i calcoli pesanti
#
# Le griglie passano come un'unica striscia di numeri, riga dopo riga: la cella a ovest e' k - 1, quella a nord k - W.
# Le portate qx stanno sul lato ovest della cella k, le qy sul lato nord. Intorno c'e' una cornice asciutta.
# Cosi' il processore lavora su otto celle per volta e un anno richiede pochi minuti.

VELOCE = dict(cache=True, fastmath=True, error_model="numpy")


@njit(**VELOCE)
def attrito(eta, D, R, kx, ky, fx, fy, W):
    """Freno del fondo sulle facce bagnate (elenchi fx e fy). R contiene g / K^2 di ogni cella, gia' corretto per i canali stretti."""
    e = -7.0 / 3.0
    for k in fx:
        kx[k] = 0.5 * (R[k - 1] + R[k]) * max(0.5 * (D[k - 1] + D[k] + eta[k - 1] + eta[k]), 0.05) ** e
    for k in fy:
        ky[k] = 0.5 * (R[k - W] + R[k]) * max(0.5 * (D[k - W] + D[k] + eta[k - W] + eta[k]), 0.05) ** e


@njit(**VELOCE)
def coefficienti(eta, D, qx, qy, mx, my, kx, ky, ax, ay, rx, ry, W, dt, c):
    """Per il minuto che comincia: spinta della pendenza (a) e freno implicito (r). Le facce quasi asciutte restano ferme."""
    uno, mezzo, quarto, minimo, zero = (
        np.float32(1),
        np.float32(0.5),
        np.float32(0.25),
        np.float32(0.05),
        np.float32(0),
    )
    N = len(eta)
    d0, d1, e0, e1, m, a = D[: N - 1], D[1:], eta[: N - 1], eta[1:], mx[1:], ax[1:]
    for k in range(N - 1):
        h = mezzo * (d0[k] + d1[k] + e0[k] + e1[k])
        a[k] = c * m[k] * (h if h > minimo else zero)
    v0, v1, v2, v3, q, f, r = (
        qy[: N - W - 1],
        qy[1 : N - W],
        qy[W : N - 1],
        qy[W + 1 :],
        qx[1 : N - W],
        kx[1 : N - W],
        rx[1 : N - W],
    )
    a = ax[1 : N - W]
    for k in range(N - W - 1):
        v = quarto * (v0[k] + v1[k] + v2[k] + v3[k])
        r[k] = (uno if a[k] > zero else zero) / (uno + dt * f[k] * np.sqrt(q[k] * q[k] + v * v))
    d0, d1, e0, e1, m, a = D[: N - W], D[W:], eta[: N - W], eta[W:], my[W:], ay[W:]
    for k in range(N - W):
        h = mezzo * (d0[k] + d1[k] + e0[k] + e1[k])
        a[k] = c * m[k] * (h if h > minimo else zero)
    v0, v1, v2, v3, q, f, r = (
        qx[: N - W - 1],
        qx[W : N - 1],
        qx[1 : N - W],
        qx[W + 1 :],
        qy[W : N - 1],
        ky[W : N - 1],
        ry[W : N - 1],
    )
    for k in range(N - W - 1):
        v = quarto * (v0[k] + v1[k] + v2[k] + v3[k])
        r[k] = (uno if a[k] > zero else zero) / (uno + dt * f[k] * np.sqrt(q[k] * q[k] + v * v))


@njit(**VELOCE)
def passo(eta, D, cella, qx, qy, Vx, Vy, ax, ay, rx, ry, cap, W, dt, r, k4, tx, ty):
    """Un passo di pochi secondi: prima le portate, poi i livelli.

    Da ciascun lato di una cella esce al massimo un quarto dell'acqua che contiene oltre 3 centimetri:
    cosi' un bassofondo si puo' asciugare senza andare in debito. Vx e Vy sommano l'acqua passata, per il trasporto del sale.
    """
    zero, tre, N = np.float32(0), np.float32(0.03), len(eta)
    for k in range(N):
        cap[k] = k4 * max(D[k] + eta[k] - tre, zero)
    q, a, f, e0, e1, c0, c1, V = qx[1:], ax[1:], rx[1:], eta[: N - 1], eta[1:], cap[: N - 1], cap[1:], Vx[1:]
    for k in range(N - 1):
        q[k] = min(max((q[k] - a[k] * (e1[k] - e0[k]) + tx) * f[k], -c1[k]), c0[k])
    for k in range(N - 1):
        V[k] += q[k] * dt
    q, a, f, e0, e1, c0, c1, V = qy[W:], ay[W:], ry[W:], eta[: N - W], eta[W:], cap[: N - W], cap[W:], Vy[W:]
    for k in range(N - W):
        q[k] = min(max((q[k] - a[k] * (e1[k] - e0[k]) + ty) * f[k], -c1[k]), c0[k])
    for k in range(N - W):
        V[k] += q[k] * dt
    x0, x1, y0, y1 = qx[: N - W], qx[1 : N - W + 1], qy[: N - W], qy[W:]
    for k in range(N - W):
        eta[k] += cella[k] * r * (x0[k] - x1[k] + y0[k] - y1[k])


@njit(**VELOCE)
def idraulica(
    minuti,
    nh,
    dx,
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
    bordo,
    lato,
    liv,
    tx,
    ty,
    can,
    sbocco,
):
    """Livelli e portate per alcuni minuti. `can` descrive il canale artificiale, se c'e'; `sbocco` le sue celle in laguna."""
    f, dt = np.float32, 60.0 / nh
    for m in range(minuti):
        coefficienti(eta, D, qx, qy, mx, my, kx, ky, ax, ay, rx, ry, W, f(dt), f(G * dt / dx))
        sorgente = f(0)
        if len(sbocco):  # canale artificiale: formula di Strickler, oppure pompa
            lag = 0.0
            for k in sbocco:
                lag += eta[k] / len(sbocco)
            mare = liv[1, m]
            dn, h = mare - lag, max(can[2] + 0.5 * (mare + lag), 0.1)
            q = (
                can[5]
                if can[6]
                else np.sign(dn)
                * can[4]
                * can[1]
                * h
                * (can[1] * h / (can[1] + 2 * h)) ** (2.0 / 3.0)
                * np.sqrt(abs(dn) / can[3])
            )
            can[0] += 0.2 * (q - can[0])
            poca = 1e9  # il canale non puo' tirare dalla laguna acqua che non c'e': al massimo un quinto al minuto di quella sopra i 15 cm
            for k in sbocco:
                poca = min(poca, max(D[k] + eta[k] - 0.15, 0.0))
            can[0] = max(can[0], -0.2 * poca * dx * dx * len(sbocco) / 60.0)
            can[7] += can[0] * 60.0
            sorgente = f(can[0] * dt / (dx * dx * len(sbocco)))
        for p in range(nh):
            w = (p + 1) / nh
            for b in range(len(bordo)):
                eta[bordo[b]] = liv[lato[b], m] * (1 - w) + liv[lato[b], m + 1] * w
            passo(
                eta,
                D,
                cella,
                qx,
                qy,
                Vx,
                Vy,
                ax,
                ay,
                rx,
                ry,
                cap,
                W,
                f(dt),
                f(dt / dx),
                f(0.25 * dx / dt),
                f(tx * dt),
                f(ty * dt),
            )
            for k in sbocco:
                eta[k] += sorgente


@njit(**VELOCE)
def trasporta(
    C,
    H,
    Hn,
    Vx,
    Vy,
    eta,
    D,
    mx,
    my,
    cella,
    W,
    bordo,
    valori_b,
    dx,
    secondi,
    Kd,
    apporto,
    sbocco,
    conc,
    mix,
    miy,
    fx,
    fy,
):
    """Sposta i traccianti con l'acqua, controcorrente, e li mescola un poco. Restituisce il numero di sottopassi:
    li sceglie da solo, perche' nessuna cella ceda in una volta piu' del 90% della propria acqua."""
    N, r, w = len(H), 1.0 / dx, Kd * secondi / (dx * dx)
    for k in range(1, N):
        mix[k] = w * mx[k] * max(0.5 * (D[k - 1] + D[k] + eta[k - 1] + eta[k]), 0.0)
    for k in range(W, N):
        miy[k] = w * my[k] * max(0.5 * (D[k - W] + D[k] + eta[k - W] + eta[k]), 0.0)
    peggio = 0.0
    for k in range(N - W):
        esce = r * (max(-Vx[k], 0.0) + max(Vx[k + 1], 0.0) + max(-Vy[k], 0.0) + max(Vy[k + W], 0.0))
        fine = H[k] + (r * Vx[k] - r * Vx[k + 1] + r * Vy[k] - r * Vy[k + W])
        peggio = max(
            peggio, cella[k] * (esce + mix[k] + mix[k + 1] + miy[k] + miy[k + W]) / max(min(H[k], fine), 0.02)
        )
    ns = min(max(1, int(np.ceil(peggio / 0.9))), 60)
    r, u, piu = r / ns, 1.0 / ns, apporto / ns
    for b in range(len(bordo)):
        for t in range(C.shape[0]):
            C[t, bordo[b]] = valori_b[t, b]
    for p in range(ns):
        for k in range(N - W):
            Hn[k] = H[k] + (
                r * Vx[k] - r * Vx[k + 1] + r * Vy[k] - r * Vy[k + W]
            )  # ogni prodotto a 64 bit, come nei traccianti
        for k in sbocco:
            Hn[k] += piu
        for t in range(C.shape[0]):
            c = C[t]
            c0, c1, F, d, o = c[: N - 1], c[1:], Vx[1:], mix[1:], fx[1:]
            for k in range(N - 1):
                o[k] = F[k] * r * (c0[k] if F[k] > 0 else c1[k]) - u * d[k] * (c1[k] - c0[k])
            c0, c1, F, d, o = c[: N - W], c[W:], Vy[W:], miy[W:], fy[W:]
            for k in range(N - W):
                o[k] = F[k] * r * (c0[k] if F[k] > 0 else c1[k]) - u * d[k] * (c1[k] - c0[k])
            x0, x1, y0, y1 = fx[: N - W], fx[1 : N - W + 1], fy[: N - W], fy[W:]
            for k in range(N - W):
                nuovo = (c[k] * H[k] + x0[k] - x1[k] + y0[k] - y1[k]) / max(Hn[k], 0.02)
                c[k] = nuovo if (cella[k] > 0) & (Hn[k] > 0.02) else c[k]
            for k in sbocco:  # l'acqua che arriva dal canale, o che ci va
                c[k] += piu * conc[t] / max(Hn[k], 0.02)
        for k in range(N - W):
            H[k] = Hn[k] if cella[k] > 0 else H[k]
    Vx[:] = 0
    Vy[:] = 0
    return ns


@njit(**VELOCE)
def superficie(
    C, H, Tb, Ev, celle, secondi, aria, umidita, vento, sole, nubi, pioggia, pressione, assorbe, kt, kb, Cb
):
    """Sole, aria e fondo scaldano o raffreddano l'acqua; l'evaporazione porta via acqua e lascia il sale."""
    ea = umidita * 0.01 * 6.112 * np.exp(17.67 * aria / (aria + 243.5))
    Ta = aria + 273.15
    qa = 0.622 * ea / (pressione - 0.378 * ea)
    cielo = min(1.0, (1 - 0.01 * nubi) * 1.24 * (ea / Ta) ** (1.0 / 7.0) + 0.01 * nubi)
    v, L = max(0.5, vento), 0.96 * SB * cielo * Ta**4
    for k in celle:
        t = C[T, k]
        e = (1 - 0.000537 * C[S, k]) * 6.112 * np.exp(17.67 * t / (t + 243.5))
        latente = 1.2 * 2.45e6 * 0.0012 * kt * v * (qa - 0.622 * e / (pressione - 0.378 * e))
        sensibile = 1.2 * 1005.0 * 0.0012 * kt * v * (aria - t)
        fondo = kb * (Tb[k] - t)
        C[T, k] = t + secondi * (
            assorbe * sole + L - 0.96 * SB * (t + 273.15) ** 4 + latente + sensibile + fondo
        ) / (RHO * CP * max(H[k], 0.10))
        Tb[k] -= secondi * fondo / Cb
        w = (latente / 2.45e9 + pioggia) * secondi  # metri d'acqua: negativi se evapora
        if H[k] + w > 0.05:
            f = H[k] / (H[k] + w)
            C[S, k] *= f
            if w > 0:  # la pioggia e' acqua nuova: diluisce anche eta' e origine
                for t_ in range(ETA, C.shape[0]):
                    C[t_, k] *= f
            H[k] += w
            Ev[k] -= w
        C[ETA, k] += secondi / 86400.0


# ------------------------------------------------------------------------------------------------ dati in ingresso


def riempi_con_marea(liv, pressione=None):
    """Riempie i vuoti del mareografo con la marea calcolata sui dati presenti e con l'effetto della pressione atmosferica;
    quello che resta, dovuto al vento, si unisce con una retta. La sola retta cancellerebbe la marea."""
    ore = (liv.index - liv.index[0]).total_seconds().to_numpy() / 3600.0
    a = np.radians(np.outer(ore, MAREE))
    B = [np.ones(len(ore)), *np.cos(a).T, *np.sin(a).T]
    if pressione is not None:
        B.append(pressione.reindex(liv.index, method="nearest").to_numpy() - 1013.0)
    B, v = np.column_stack(B), liv.to_numpy()
    si = np.isfinite(v)
    c, *_ = np.linalg.lstsq(B[si], v[si], rcond=None)
    calcolato = B @ c
    return liv.where(
        si,
        pd.Series(calcolato, liv.index)
        + pd.Series(np.where(si, v - calcolato, np.nan), liv.index).interpolate(limit_direction="both"),
    )


def al_minuto(serie, inizio, minuti, passo=1):
    """Porta una serie con il tempo come indice a un valore ogni `passo` minuti, per interpolazione."""
    t = (serie.index - inizio).total_seconds().to_numpy() / 60.0
    return np.interp(np.arange(0, minuti + 1, passo), t, serie.to_numpy(dtype=float))


def leggi(nome, **k):
    return pd.read_csv(QUI / "ingressi" / nome, parse_dates=["utc"], **k).set_index("utc")


# ------------------------------------------------------------------------------------------------ il modello


class Stagnone:
    """Lo stato della laguna. Esempio: m = Stagnone(inizio="2024-01-01", giorni=30); m.avanza(1440); m.C[S]

    attrito     "profondita": coefficiente Ks * h^esp, fra 3 e Ks, perche' nei bassifondi le foglie occupano quasi tutta l'acqua
                "uniforme":   coefficiente Ks ovunque
                "praterie":   formula di Baptist sulla mappa delle praterie di Palermo; `densita` moltiplica il numero di foglie
    cd          quanto il vento trascina l'acqua
    kt          moltiplica evaporazione e scambio di calore con l'aria: 1,3 vale un coefficiente di 0,0016, normale per acque basse
    assorbe     quota di sole che resta nell'acqua e sul fondo
    Kd          mescolamento orizzontale, m2/s
    sud_piu     metri di cui il mare a sud e' piu' alto che a nord
    soglia_nord moltiplica la profondita' della soglia della Bocca Nord: 1 e' la mappa da satellite (45 cm in media nel punto piu' stretto),
                0,67 e' la misura pubblicata da Ingrassia, Nasello e Ciraolo nel 2024 (30 cm)
    scavo_nord  (larghezza, fondo) di un canale scavato nella Bocca Nord
    apertura    canale o pompa attraverso Isola Lunga: dict(x, y, largo, fondo, lungo, portata, tubo)
    """

    def __init__(
        s,
        griglia="griglia_50m",
        inizio="2023-12-01",
        giorni=397,
        attrito="uniforme",
        Ks=10.0,
        esp=1.0,
        densita=1.0,
        cd=0.0025,
        Kd=1.0,
        kt=1.3,
        assorbe=0.92,
        S_mare=37.8,
        sud_piu=0.0,
        vento="laguna",
        pioggia="birgi",
        soglia_nord=0.67,
        scavo_nord=None,
        apertura=None,
        forzanti=None,
    ):
        g = griglia if isinstance(griglia, dict) else dict(np.load(QUI / f"ingressi/{griglia}.npz"))
        s.g, s.dx, s.t0 = g, float(g["passo"]), pd.Timestamp(inizio)
        s.par = dict(Kd=Kd, kt=kt, assorbe=assorbe, S_mare=S_mare, cd=cd)
        A, D, q = (
            g["acqua"].astype(bool),
            g["profondita"].astype(float).copy(),
            g["sotto"].astype(float).copy(),
        )
        s.X, s.Y = np.meshgrid(g["x"], g["y"])
        if soglia_nord != 1:  # sfuma in 150 metri verso il mare e verso la laguna
            w = np.clip(np.minimum((s.Y - 4197450) / 150, (4198350 - s.Y) / 150), 0, 1) * (
                (s.X > 276150) & (s.X < 277500)
            )
            f = 1 - (1 - soglia_nord) * w
            D, q = D * f, q * f[..., None]
        if scavo_nord:
            D, q = s._scava(D, q, *scavo_nord)
        c = s._capacita(
            q, D, attrito, Ks, esp, densita
        )  # quanta acqua passa per metro di larghezza, a parita' di pendenza
        R = np.where(A, G * np.maximum(D, 1e-3) ** (10.0 / 3.0) / np.maximum(c, 1e-6) ** 2, 0.0)

        # tutto con una cornice asciutta di una cella; 32 bit per l'idraulica, 64 per i traccianti
        P = lambda m, tipo="f4": np.pad(m, 1).astype(tipo)
        bordo = (g["bordo_nord"] | g["bordo_sud"]) & A
        s.A, B = P(A, bool), P(bordo, bool)
        s.D, s.R, s.cella = P(D), P(R), P(A & ~bordo)
        s.W = s.A.shape[1]
        for k in ("mx", "my", "qx", "qy", "Vx", "Vy", "kx", "ky", "ax", "ay", "rx", "ry", "cap"):
            setattr(s, k, np.zeros(s.A.shape, "f4"))
        s.mx[:, 1:] = (
            s.A[:, 1:] & s.A[:, :-1] & ~(B[:, 1:] & B[:, :-1])
        )  # facce fra due celle d'acqua, esclusi i tratti dentro il bordo
        s.my[1:] = s.A[1:] & s.A[:-1] & ~(B[1:] & B[:-1])
        s.facce_x, s.facce_y, s.celle, s.bordo = (np.flatnonzero(k) for k in (s.mx, s.my, s.cella, B))
        s.lato = (~P(g["bordo_nord"], bool)).ravel()[s.bordo].astype(np.int64)  # 0 bordo nord, 1 bordo sud
        s.interna = g["laguna"].astype(bool)
        cmax = np.sqrt(G * (D.max() + 0.5))
        s.nh = int(np.ceil(60.0 / (0.62 * s.dx / cmax)))

        s._forzanti(forzanti or {}, vento, pioggia, sud_piu, int(giorni * 1440))
        s.C = np.zeros((5, *s.A.shape))
        s.C[S], s.C[T] = S_mare, s.mareT[1, 0]
        s.eta = np.where(s.A, s.liv[0, 0], 0.0).astype("f4")
        s.H = np.where(s.A, s.D + s.eta, 0.0).astype("f8")
        s.Hn, s.Tb, s.Ev = s.H.copy(), s.C[T].copy(), np.zeros(s.A.shape)
        s.appoggio = [np.zeros(s.A.size) for _ in range(4)]
        s.t, s.sottopassi = 0, 1
        s.can, s.sbocco, s.box = np.zeros(8), np.zeros(0, np.int64), None
        if apertura:
            s._apri(**apertura)

    # -------------------------------------------------------------------------------- preparazione

    def _capacita(s, q, D, legge, Ks, esp, densita):
        ok = np.isfinite(q)
        h = np.where(ok, np.maximum(q, 0.02), 0.02)
        if legge == "uniforme":
            c = Ks * h ** (5 / 3)
        elif legge == "profondita":
            c = np.clip(Ks * np.clip(h, 0.1, 3.0) ** esp, min(3.0, Ks), Ks) * h ** (5 / 3)
        else:  # praterie: per ogni tipo di fondo la formula di Baptist, poi la media pesata sulla quota di fondo che copre
            v = np.load(QUI / "ingressi/praterie_50m.npz")
            c = v["sabbia"][..., None] / 0.020 * h ** (5 / 3) + v["roccia"][..., None] / 0.028 * h ** (5 / 3)
            for tipo, alto, md, cdv in (
                ("cymodocea", 0.15, 3.2, 1.0),
                ("posidonia", 0.50, 5.0, 0.8),
            ):  # altezza e densita' di Palermo (trachytopes.ttd)
                sommersa = np.minimum(h, alto)
                chezy = 1 / np.sqrt(1 / 45.0**2 + cdv * md * densita * sommersa / (2 * G)) + np.where(
                    h > alto, np.sqrt(G) / 0.41 * np.log(np.maximum(h / alto, 1.0)), 0.0
                )
                c = c + v[tipo][..., None] * chezy * h**1.5
        return (c * ok).sum(2) / np.maximum(ok.sum(2), 1)

    def _scava(s, D, q, largo, fondo):
        """Canale lungo l'asse della Bocca Nord: si approfondiscono prima i quadrati gia' piu' bassi."""
        d = np.full(D.shape, np.inf)
        for (x0, y0), (x1, y1) in zip(ASSE_NORD[:-1], ASSE_NORD[1:]):
            u = np.clip(
                ((s.X - x0) * (x1 - x0) + (s.Y - y0) * (y1 - y0)) / ((x1 - x0) ** 2 + (y1 - y0) ** 2), 0, 1
            )
            d = np.minimum(d, np.hypot(s.X - x0 - u * (x1 - x0), s.Y - y0 - u * (y1 - y0)))
        z = (d <= max(largo, s.dx) / 2) & s.g["acqua"]
        s.scavo_m3 = 0.0
        for i, j in zip(*np.where(z)):
            v = np.sort(q[i, j][np.isfinite(q[i, j])])
            u = len(v) - int(round(min(1.0, largo / s.dx) * len(v)))
            s.scavo_m3 += float(np.maximum(fondo - v[u:], 0).sum() * 100.0)
            v[u:] = np.maximum(v[u:], fondo)
            q[i, j] = np.nan
            q[i, j, : len(v)] = v
            D[i, j] = v.mean()
        return D, q

    def _forzanti(s, f, vento, pioggia, sud_piu, minuti):
        """Livelli al minuto per i due bordi, meteo e temperatura del mare ogni blocco di cinque minuti."""
        met = f.get("meteo", None)
        if met is None:
            met = leggi("meteo_ecmwf.csv").interpolate()
            met["pioggia"] = (
                met.precipitation
                if pioggia == "ecmwf"
                else leggi("pioggia_ore.csv").pioggia_mm.reindex(met.index).fillna(0)
            )
        if "vento" in f:
            we, wn = f["vento"]["est"], f["vento"]["nord"]
        elif vento == "ecmwf":
            r = np.radians(met.wind_direction_10m)
            we, wn = -met.wind_speed_10m * np.sin(r), -met.wind_speed_10m * np.cos(r)
        else:
            v = leggi(f"vento_{vento}_ore.csv")
            we, wn = v.est, v.nord
        mezzo = pd.Timedelta(minutes=BLOCCO / 2)
        blocchi = s.t0 + mezzo
        p = lambda serie: al_minuto(serie, blocchi, minuti, BLOCCO)
        ore = np.arange(0, minuti + 1, BLOCCO) // 60 + 1  # sole e pioggia sono medie dell'ora che finisce
        ora = (
            lambda c: met[c].reindex(s.t0 + pd.to_timedelta(ore, "h"), method="nearest").to_numpy(dtype=float)
        )
        s.met = np.column_stack(
            [
                p(met.temperature_2m),
                p(met.relative_humidity_2m),
                p(we),
                p(wn),
                ora("shortwave_radiation"),
                p(met.cloud_cover),
                ora("pioggia") / 3.6e6,
                p(met.surface_pressure),
            ]
        )
        if "livelli" in f:
            nord, sud = f["livelli"]["nord"], f["livelli"]["sud"]
        else:
            nord = sud = leggi("mare_livello.csv").livello_m
        s.liv = np.stack(
            [al_minuto(nord, s.t0, minuti + BLOCCO), al_minuto(sud, s.t0, minuti + BLOCCO) + sud_piu]
        ).astype("f4")
        m = leggi("mare_temperatura.csv").interpolate(limit_direction="both")
        s.mareT = np.stack([p(m.nord_C), p(m.ovest_sud_C)])

    def _apri(s, x, y, largo=10.0, fondo=1.0, lungo=1150.0, portata=None, tubo=False, Kc=30.0):
        """Canale dal mare a ovest fino alla riva in (x, y), oppure pompa se portata e' dato. Con tubo=True l'acqua non si scalda per strada.
        Lungo la riva il fondo e' troppo basso per farlo scorrere: il canale si intende scavato fino alle prime celle con almeno 60 cm d'acqua.
        """
        d = np.where(s.interna & (s.D[1:-1, 1:-1] >= 0.6), np.hypot(s.X - x, s.Y - y), np.inf)
        k = np.argsort(d.ravel(), kind="stable")[:4]
        lungo += float(d.ravel()[k].mean())
        s.canale_lungo = lungo
        s.sbocco = np.sort((k // d.shape[1] + 1) * s.W + k % d.shape[1] + 1)
        s.can[:] = (
            0.0,
            largo,
            fondo,
            lungo,
            Kc,
            portata or 0.0,
            portata is not None,
            0.0,
        )  # portata, larghezza, fondo, lunghezza, Strickler, pompa, se e' pompa, volume passato
        s.tubo = tubo
        s.box = np.repeat(s._dal_mare(float(s.C[T].mean()))[:, None], max(4, int(round(lungo / 100.0))), 1)

    def _dal_mare(s, temperatura):
        """Acqua appena entrata dal mare in un canale: sale, temperatura, eta', quota da nord, quota dal canale."""
        return np.array([s.par["S_mare"], temperatura, 0.0, 0.0, 1.0])

    def _canale(s, volume, secondi, met, Tm):
        """Fa scorrere l'acqua nel canale, tratto per tratto, e restituisce quella che ne esce verso la laguna.
        L'acqua della laguna che entra nel canale e torna indietro senza aver raggiunto il mare conserva eta', sale e origine.
        """
        B, h, L = s.can[1], s.can[2], s.can[3]
        if s.tubo:
            return s._dal_mare(Tm)
        C, n = s.box, s.box.shape[1]
        Vb = B * h * L / n
        parti = max(1, int(np.ceil(abs(volume) / (0.9 * Vb))))
        f, esce, lag = abs(volume) / parti / Vb, np.zeros(5), s.C.reshape(5, -1)[:, s.sbocco].mean(1)
        for _ in range(parti):
            esce += C[:, -1] / parti
            monte = np.c_[s._dal_mare(Tm), C[:, :-1]] if volume >= 0 else np.c_[C[:, 1:], lag]
            C += f * (monte - C)
        superficie(
            C,
            np.full(n, h),
            C[T].copy(),
            np.zeros(n),
            np.arange(n),
            secondi,
            met[0],
            met[1],
            np.hypot(met[2], met[3]),
            *met[4:8],
            s.par["assorbe"],
            s.par["kt"],
            0.0,
            3.75e5,
        )
        return esce

    # -------------------------------------------------------------------------------- calcolo

    def avanza(s, minuti):
        """Fa passare il tempo. I minuti si dividono in blocchi di cinque, o meno se ne restano meno."""
        fine, p, v = s.t + int(minuti), s.par, lambda *nomi: (getattr(s, k).reshape(-1) for k in nomi)
        C = s.C.reshape(5, -1)
        while s.t < fine:
            u = min(BLOCCO - s.t % BLOCCO, fine - s.t)
            b = s.t // BLOCCO
            met, Tn, Ts = s.met[b], s.mareT[0, b], s.mareT[1, b]
            W, sec = float(np.hypot(met[2], met[3])), 60.0 * u
            spinta = 1.2 / RHO * p["cd"] * W
            if s.t % 15 == 0 or s.t == 0:
                attrito(*v("eta", "D", "R", "kx", "ky"), s.facce_x, s.facce_y, s.W)
            s.can[7] = 0.0
            idraulica(
                u,
                s.nh,
                s.dx,
                *v(
                    "eta",
                    "D",
                    "cella",
                    "qx",
                    "qy",
                    "Vx",
                    "Vy",
                    "mx",
                    "my",
                    "kx",
                    "ky",
                    "ax",
                    "ay",
                    "rx",
                    "ry",
                    "cap",
                ),
                s.W,
                s.bordo,
                s.lato,
                s.liv[:, s.t : s.t + u + 1],
                spinta * met[2],
                -spinta * met[3],
                s.can,
                s.sbocco,
            )
            apporto, conc = 0.0, np.zeros(5)
            if s.box is not None:
                esce = s._canale(s.can[7], sec, met, Ts)
                apporto = s.can[7] / (s.dx**2 * len(s.sbocco))
                conc = esce if apporto >= 0 else C[:, s.sbocco].mean(1)
            valori = np.zeros((5, len(s.bordo)))
            valori[S], valori[T], valori[NORD] = p["S_mare"], np.where(s.lato == 0, Tn, Ts), s.lato == 0
            ns = trasporta(
                C,
                *v("H", "Hn", "Vx", "Vy", "eta", "D", "mx", "my", "cella"),
                s.W,
                s.bordo,
                valori,
                s.dx,
                sec,
                p["Kd"],
                apporto,
                s.sbocco,
                conc,
                *s.appoggio,
            )
            s.sottopassi = max(s.sottopassi, ns)
            superficie(
                C,
                *v("H", "Tb", "Ev"),
                s.celle,
                sec,
                met[0],
                met[1],
                W,
                *met[4:8],
                p["assorbe"],
                p["kt"],
                15.0,
                3.75e5,
            )
            s.eta[:] = np.where(
                s.cella > 0, s.H - s.D, s.eta
            )  # il livello segue il volume: cosi' non si sommano arrotondamenti
            s.H[:] = np.where(s.cella > 0, s.H, np.where(s.A, s.D + s.eta, 0.0))
            s.t += u

    # -------------------------------------------------------------------------------- letture

    @property
    def ora(s):
        return s.t0 + pd.Timedelta(minutes=s.t)

    def campo(s, k):
        return s.C[k, 1:-1, 1:-1]

    def cella_di(s, x, y, dove=None):
        """Riga e colonna della cella d'acqua piu' vicina a un punto."""
        d = np.where(s.interna if dove is None else dove, np.hypot(s.X - x, s.Y - y), np.inf)
        return np.unravel_index(int(np.argmin(d)), d.shape)

    def velocita(s):
        """Velocita' media sulla verticale al centro delle celle: verso est e verso nord, m/s."""
        h = np.maximum(s.H, 0.05)
        e = 0.5 * (s.qx + np.roll(s.qx, -1, 1)) / h * s.A
        n = -0.5 * (s.qy + np.roll(s.qy, -1, 0)) / h * s.A
        return e[1:-1, 1:-1], n[1:-1, 1:-1]

    def portate(s):
        """Acqua che entra in laguna dalle due bocche, m3/s, attraverso il confine disegnato della laguna."""
        L = np.pad(s.interna, 1).astype(float)
        fx = s.qx[:, 1:] * (L[:, 1:] - L[:, :-1])
        fy = s.qy[1:] * (L[1:] - L[:-1])
        Y = np.pad(s.Y, 1, mode="edge")
        nx, ny = Y[:, 1:] > 4195000, Y[1:] > 4195000
        return dict(
            nord=float((fx * nx).sum() + (fy * ny).sum()) * s.dx,
            sud=float((fx * ~nx).sum() + (fy * ~ny).sum()) * s.dx,
        )
