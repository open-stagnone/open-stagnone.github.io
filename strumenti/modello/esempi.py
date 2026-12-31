"""I numeri della scheda di metodo su correnti ed eta' dell'acqua: esempi svolti sulle uscite vere del modello, con le ipotesi di riferimento.

    livelli    livello calcolato e misurato ad Altavilla Est, 2-9 luglio 2025
    forze      vento, pendenza e attrito in una cella, nell'ora di vento piu' forte del maestrale del 2 luglio 2024
    canale     portata del canale di Altavilla nel giorno di brezza, 27 luglio 2024
    sale       da marzo ad agosto 2024, per l'evaporazione di luglio e agosto: lega i giorni passati in laguna al sale
    ipotesi    eta' dell'acqua e scambi alle bocche, un'ipotesi alla volta

La cella delle forze e' quella del punto SM05 di ARPA, lo stesso della scheda sulla temperatura. Ogni pezzo si confronta con i file gia' pubblicati e si ferma se non torna.
Uso: python esempi.py [pezzi]   Scrive dati/metodi/correnti.json; il pezzo "sale" chiede qualche minuto.
"""

import importlib.util, json, sys
from pathlib import Path

import numpy as np, pandas as pd

import stagnone2d as M

QUI = Path(__file__).resolve().parent
SITO = QUI.parents[1]
ANNO = QUI / "risultati/anno"
FILE = SITO / "dati/metodi/correnti.json"
SM05 = (276956.0, 4194638.0)
ALTAVILLA = dict(x=275415.0, y=4196501.0, lungo=1150.0, largo=30.0, fondo=1.0)
ZONE = ("laguna", "bocca_nord", "nord", "centro", "soglia", "sud")
NOMI = {
    "base": "Riferimento: attrito uguale ovunque, Bocca Nord a 30 cm",
    "attrito_medio": "Attrito più forte nei bassifondi, Bocca Nord a 45 cm",
    "attrito_uguale": "Attrito uguale ovunque, Bocca Nord a 45 cm",
    "attrito_variabile": "Attrito molto più forte nei bassifondi, Bocca Nord a 45 cm",
    "fondale_palermo": "Fondale dell'Università di Palermo ovunque",
    "sud_meno_1": "Mare un centimetro più basso a sud che a nord",
    "mescola_3": "Mescolamento tre volte più forte",
    "evapora_meno": "Evaporazione più bassa",
}
sito = lambda f: json.loads((SITO / "dati" / f).read_text(encoding="utf-8"))
tondo = lambda x, n=3: round(float(x), n)


def altro(nome):
    s = importlib.util.spec_from_file_location("altro", QUI / nome)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def zone():
    g = np.load(QUI / "ingressi/griglia_50m.npz")
    return {z: g[f"s_{z}"].astype(bool) for z in ZONE}


def livelli():
    L = altro("livelli.py")
    r, c = L.corsa(dict(attrito="uniforme", Ks=10.0, cd=0.0025, soglia_nord=0.67), tutto=True)
    o = L.misure().altavilla.reindex(c.index)
    t = slice("2025-07-02", "2025-07-09")
    o, c = o[t], c[t]
    vero = sito("correnti/ricambio.json")["verifica"]["livelli"]
    assert (
        abs(r["tar_errore_cm"] - vero["taratura"]) < 0.06
        and abs(r["ver_errore_cm"] - vero["verifica"]) < 0.06
    )
    prove = pd.read_csv(QUI / "risultati/taratura_livelli.csv")
    leggi = {
        a: dict(
            prove=len(q),
            errore=tondo(q.tar_errore_cm.min(), 1),
            ritardo=int(q.sort_values("tar_errore_cm").iloc[0].tar_ritardo_min),
        )
        for a, q in prove.groupby("attrito")
    }
    return dict(
        errore={k: tondo(v, 2) for k, v in r.items() if k[:4] in ("tar_", "ver_")},
        prove=len(prove),
        leggi=leggi,
        ore=[t.strftime("%Y-%m-%dT%H:%M") for t in o.index[::3]],
        misurato=[tondo(100 * v, 1) for v in (o - o.mean())[::3]],
        calcolato=[tondo(100 * v, 1) for v in (c - c.mean())[::3]],
    )


def forze():
    """Le tre forze per metro quadrato di fondo, medie di un'ora: quello che manca a zero e' l'acqua che accelera."""
    ora = 15  # italiana: la piu' ventosa del giorno, vedi giorni.json
    giorno = sito("correnti/giorni.json")["giorni"][1]
    venti = [v for v, _ in giorno["vento"]]
    assert giorno["id"] == "maestrale" and ora == int(np.argmax(venti))
    m = M.Stagnone(inizio="2024-06-28 22:00", giorni=5)
    m.avanza(3 * 1440 + 60 * ora - 30)
    i, j = (k + 1 for k in m.cella_di(*SM05))
    S = {k: np.zeros(2) for k in ("vento", "pendenza", "attrito", "velocita")}
    h, livello, W = 0.0, 0.0, 0.0
    primo = None
    for _ in range(60):
        m.avanza(1)
        p, met = m.par, m.met[(m.t - 1) // 5]
        w = float(np.hypot(met[2], met[3]))
        W += w / 60
        S["vento"] += 1.2 * p["cd"] * w * np.array([met[2], met[3]]) / 60
        for asse, (q, k, di, dj, segno) in enumerate(((m.qx, m.kx, 0, 1, 1), (m.qy, m.ky, 1, 0, -1))):
            r = m.qy if asse == 0 else m.qx
            for a, b in ((i, j), (i + di, j + dj)):  # i due lati della cella
                a0, b0 = a - di, b - dj
                hf = 0.5 * (m.D[a, b] + m.D[a0, b0] + m.eta[a, b] + m.eta[a0, b0])
                di_lato = 0.25 * (
                    r[a, b]
                    + r[a0, b0]
                    + (r[a, b + 1] + r[a0, b0 + 1] if asse else r[a + 1, b] + r[a0 + 1, b0])
                )
                S["pendenza"][asse] += -segno * M.RHO * M.G * hf * (m.eta[a, b] - m.eta[a0, b0]) / m.dx / 120
                S["attrito"][asse] += -segno * M.RHO * k[a, b] * q[a, b] * np.hypot(q[a, b], di_lato) / 120
        e, n = m.velocita()
        S["velocita"] += np.array([e[i - 1, j - 1], n[i - 1, j - 1]]) / 60
        h += float(m.H[i, j]) / 60
        livello += float(m.eta[i, j]) / 60
        q = np.array([0.5 * (m.qx[i, j] + m.qx[i, j + 1]), -0.5 * (m.qy[i, j] + m.qy[i + 1, j])])
        primo = q if primo is None else primo
    g = np.load(QUI / "risultati/giorni/maestrale.npz", allow_pickle=True)  # la stessa ora com'e' nel sito
    rete = np.array([g["est"][ora, i - 1, j - 1], g["nord"][ora, i - 1, j - 1]])
    assert abs(rete - S["velocita"]).max() < 0.003, (rete, S["velocita"])
    return dict(
        quando="2024-07-02", ora=ora, vento=tondo(W, 1), da=giorno["vento"][ora][1], profondita=tondo(h), livello=tondo(livello),
        K=tondo(np.sqrt(M.G / m.R[i, j]), 1), vento_n=[tondo(v, 4) for v in S["vento"]], pendenza_n=[tondo(v, 4) for v in S["pendenza"]], attrito_n=[tondo(v, 4) for v in S["attrito"]],
        accelera_n=[tondo(v, 4) for v in M.RHO * (q - primo) / 3540], velocita=[tondo(100 * v, 2) for v in S["velocita"]], passo=tondo(60 / m.nh, 1), celle=int(m.interna.sum()),
        acqua_m3=int((m.D[1:-1, 1:-1][m.interna]).sum() * 2500),
    )  # fmt: skip


def canale():
    m = M.Stagnone(inizio="2024-07-23 22:00", giorni=5, apertura=ALTAVILLA)
    m.avanza(3 * 1440)
    R = []
    for _ in range(24 * 60):
        m.avanza(1)
        R.append((m.t, m.can[0], m.liv[1, m.t], m.eta.reshape(-1)[m.sbocco].mean()))
    R = np.array(R, float)
    k = int(np.argmax(R[:, 1]))
    mare, lag = R[k, 2:]
    B, h = ALTAVILLA["largo"], ALTAVILLA["fondo"] + 0.5 * (mare + lag)
    mano = 30 * B * h * (B * h / (B + 2 * h)) ** (2 / 3) * np.sqrt((mare - lag) / m.canale_lungo)
    assert abs(mano - R[k, 1]) < 0.15 * mano, (mano, R[k, 1])
    return dict(
        quando="2024-07-27", ora=f"{(k + 1) // 60:02d}:{(k + 1) % 60:02d}", mare_cm=tondo(100 * mare, 1), laguna_cm=tondo(100 * lag, 1), acqua=tondo(h, 2), lungo=int(round(m.canale_lungo, -1)),
        a_mano=tondo(mano, 1), modello=tondo(R[k, 1], 1), entra_m3=int(np.maximum(R[:, 1], 0).sum() * 60), esce_m3=int(np.maximum(-R[:, 1], 0).sum() * 60),
    )  # fmt: skip


def sale():
    """Rifa' il 2024 da marzo ad agosto, ripartendo dallo stato salvato, e tiene i conti dell'evaporazione."""
    m = M.Stagnone(inizio="2024-03-01", giorni=185)
    z = np.load(ANNO / "base_stato.npz")
    m.C[:], m.Tb[:], m.qx[:], m.qy[:] = z["C"], z["Tb"], z["qx"], z["qy"]
    m.eta[:] = np.where(m.A, z["eta"], 0)
    m.H[:] = np.where(m.A, np.maximum(m.D + m.eta, 0.031), 0.0)
    Z, dentro = zone(), lambda a: a[1:-1, 1:-1]
    m.avanza(122 * 1440)
    assert str(m.ora) == "2024-07-01 00:00:00"
    prima, giorni = m.Ev.copy(), 62
    somma = np.zeros((3, *Z["laguna"].shape))
    for _ in range(giorni * 8):
        m.avanza(180)
        somma += np.stack([m.campo(M.ETA), m.campo(M.S), dentro(m.H)]) / (giorni * 8)
    ev = dentro(m.Ev - prima) * 1000 / giorni  # millimetri al giorno, tolta la pioggia
    r = {}
    pubblicati = {z["id"]: z for z in sito("correnti/ricambio.json")["zone"]}
    for n, k in Z.items():
        eta, s, h, e = (float(v[k].mean()) for v in (*somma, ev))
        assert abs(eta - np.mean(pubblicati[n]["giorni"][6:8])) < 0.6, (n, eta)
        r[n] = dict(
            giorni=tondo(eta, 1),
            sale=tondo(s, 1),
            acqua=tondo(h, 2),
            evapora_mm=tondo(e, 1),
            a_mano=tondo(h * 1000 / e * (1 - 37.8 / s), 1),
        )
    a = pd.read_csv(SITO / "dati/acqua/arpa_2024.csv")
    a = a[a.mese.isin(["2024-07", "2024-08"]) & a.punto.isin(["SM05", "SM06", "SM07", "SM08"])].salinita_psu
    c = r["centro"]
    misura = dict(
        sale=tondo(a.mean(), 1),
        quante=len(a),
        giorni=tondo(c["acqua"] * 1000 / c["evapora_mm"] * (1 - 37.8 / a.mean()), 1),
    )
    return dict(zone=r, misure_centro=misura)


def ipotesi():
    Z, r = zone(), []
    punti = pd.read_csv(QUI / "risultati/punteggi.csv").set_index("prova")
    tutte = json.loads((QUI / "risultati/ipotesi_che_reggono.json").read_text(encoding="utf-8"))
    for n in tutte:
        q = np.load(ANNO / f"{n}_mappe.npz")
        mesi, campi = [str(m) for m in q["mesi"]], [str(c) for c in q["campi"]]
        eta = q["mappe"][[mesi.index("2024-07"), mesi.index("2024-08")], campi.index("eta")].mean(0)
        r.append(
            dict(
                id=n,
                nome=NOMI[n],
                errore=tondo(punti.at[n, "sale_errore"], 1),
                centro=tondo(eta[Z["centro"]].mean(), 0),
                laguna=tondo(eta[Z["laguna"]].mean(), 0),
            )
        )
    assert abs(r[0]["centro"] - sito("correnti/ricambio.json")["oggi"]["giorni"]) < 0.6
    s = pd.read_csv(ANNO / "base_settori.csv.gz", parse_dates=["utc"]).set_index("utc")["2024-07":"2024-08"]
    c = pd.read_csv(QUI / "risultati/confronto_arpa.csv")
    c = c[c.prova.isin(tutte)]
    base = c[c.prova == "base"]
    sm05 = c[c.punto == "SM05"].groupby("mese").sale
    scartate = {
        n: tondo(punti.at[n, "sale_errore"], 1)
        for n in punti.index
        if n not in tutte and n != "soglia_bassa_uguale"
    }
    gal = pd.read_csv(QUI / "risultati/galleggianti_base_misurato.csv")
    return dict(
        ipotesi=[r[0], *sorted(r[1:], key=lambda v: -v["centro"])],
        scartate=scartate,
        bocche={b: dict(entra_m3s=tondo(s[f"q_{b}"].clip(lower=0).mean(), 1), esce_m3s=tondo(-s[f"q_{b}"].clip(upper=0).mean(), 1)) for b in ("nord", "sud")},
        coppie=[[v.punto, v.mese, v.sale_arpa, tondo(v.sale, 1)] for v in base.itertuples()],
        sm05=dict(misurato=base[base.punto == "SM05"].sale_arpa.tolist(), calcolato=[tondo(v, 1) for v in base[base.punto == "SM05"].sale], basso=[tondo(v, 1) for v in sm05.min()], alto=[tondo(v, 1) for v in sm05.max()]),
        galleggianti=[dict(vento=tondo(v.quota_vento, 2), corrente=v.corrente == "si", mediana=int(round(v.mediana_m, -1))) for v in gal.itertuples()],
    )  # fmt: skip


if __name__ == "__main__":
    for n in sys.argv[1:] or ("livelli", "forze", "canale", "ipotesi", "sale"):
        fatto = globals()[n]()
        d = (
            json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
        )  # riletto adesso: due pezzi possono andare insieme
        d[n] = fatto
        print(
            n,
            json.dumps(
                {k: v for k, v in d[n].items() if k not in ("ore", "misurato", "calcolato", "coppie")},
                ensure_ascii=False,
            ),
            flush=True,
        )
        FILE.write_text(
            json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n"
        )
