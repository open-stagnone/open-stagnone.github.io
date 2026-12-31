"""La serie dal 1984, corretta. A ogni passaggio di Landsat 5 e 7 si aggiungono due cose:

    ora        i gradi che mancano per arrivare alle 9:50 UTC, l'ora di Landsat 8 e 9: dal modello delle correnti, mese per mese e settore per settore
    satellite  lo scarto del suo periodo dalla serie europea del mare, trovato su cinque mari (altri_mari.py), rispetto a quello di Landsat 8 e 9. Cambia un poco con la stagione

I valori di Landsat 8 e 9 restano quelli gia' pubblicati. Si tolgono i passaggi piu' di un'ora e dieci in anticipo e quelli con nubi sottili sfuggite alla maschera: il mare oltre 2,5 gradi sotto il suo solito scarto.
Scrive in risultati/: serie_1984.csv, celle_corrette.npz, taratura.json e tendenze.csv. Uso: python serie.py
"""

import json, sys, warnings

warnings.filterwarnings("ignore")
from pathlib import Path
import numpy as np, pandas as pd, shapely

QUI = Path(__file__).resolve().parent
SITO = QUI.parents[1]
sys.path.insert(0, str(QUI.parent))
import prepara_temperatura as P

# Le zone su cui e' tarata la correzione dell'ora: sono i settori che il sito usava fino alla 0.21. Quelli nuovi raggruppano le celle gia' corrette.
ZONE_ORA = ["nord", "atolli", "est", "centro", "sud"]
Z = ["laguna"] + ZONE_ORA
# Landsat 5 legge circa due gradi in meno dal gennaio 1988 all'ottobre 1999, poi l'errore si riduce: le date sono quelle che spiegano meglio i cinque mari. Fra il 1999 e il 2002 lo stesso calo e' stato misurato con le boe del lago Tahoe (Hook e altri, 2004, https://doi.org/10.1109/TGRS.2004.839092)
TAGLI = [pd.Timestamp(d) for d in ("1988-01-06", "1999-10-12", "2003-01-01")]
GRUPPI = [
    "Landsat 5, 1984-1987",
    "Landsat 5, 1988-1999",
    "Landsat 5, 1999-2002",
    "Landsat 5, 2003-2011",
    "Landsat 7",
    "Landsat 8 e 9",
]
NUOVI = GRUPPI[-1]
PRESTO, VELO = 8 + 40 / 60, -2.5  # ore UTC; gradi
STAGIONI = {
    "tutto l'anno": None,
    "inverno (dic-feb)": [12, 1, 2],
    "primavera (mar-mag)": [3, 4, 5],
    "estate (giu-ago)": [6, 7, 8],
    "autunno (set-nov)": [9, 10, 11],
    "luglio e agosto": [7, 8],
}


def gruppo(satellite, quando):
    c = satellite <= 5
    return np.select(
        [c & (quando < TAGLI[0]), c & (quando < TAGLI[1]), c & (quando < TAGLI[2]), c, satellite == 7],
        GRUPPI[:5],
        NUOVI,
    )


def onda(quando):
    return quando.dt.dayofyear.to_numpy() * 2 * np.pi / 365.25


def robusta(X, y, giri=25):
    """Minimi quadrati che danno poco peso ai valori lontani (Huber): una nube sfuggita non sposta il risultato."""
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    for _ in range(giri):
        r = y - X @ b
        s = 1.4826 * np.median(np.abs(r - np.median(r)))
        w = np.sqrt(1 / np.maximum(1, np.abs(r) / (1.345 * s)))
        b = np.linalg.lstsq(X * w[:, None], y * w, rcond=None)[0]
    return b


def leggi():
    """Tutti i passaggi, con il gruppo di taratura e il bilancio di calore di quell'ora (bilancio.py), che serve solo da confronto."""
    T = pd.read_csv(QUI / "risultati/tutti.csv", parse_dates=["data_utc"])
    t = T.data_utc
    T["anno"] = t.dt.year
    T["gruppo"] = gruppo(T.satellite, t)
    T["dec"] = (t - pd.Timestamp("2005-01-01")).dt.total_seconds() / 86400 / 3652.5
    c = pd.read_csv(QUI / "risultati/colonna_ore.csv.gz", parse_dates=["utc"]).set_index("utc")
    W = dict(zip(ZONE_ORA, [357, 351, 310, 429, 597]))
    c["laguna"] = sum(c[z] * W[z] for z in W) / sum(W.values())
    T["bilancio"] = c.laguna.reindex(t.dt.round("1h")).to_numpy()
    return T


def mari(T):
    """Landsat meno serie europea nei cinque mari: i quattro lontani e quello davanti a Isola Lunga."""
    q = pd.concat(
        [pd.read_csv(QUI / f"risultati/altri_mari_{k}.csv", parse_dates=["quando"]) for k in ("5", "789")]
    )
    m = T.dropna(subset=["mare_c", "cci"])
    q = (
        pd.concat(
            [
                q,
                pd.DataFrame(
                    dict(
                        posto="Marsala",
                        quando=m.data_utc,
                        satellite=m.satellite,
                        landsat=m.mare_c,
                        europeo=m.cci,
                    )
                ),
            ]
        )
        .dropna()
        .reset_index(drop=True)
    )
    q["d"] = q.landsat - q.europeo
    q["g"] = gruppo(q.satellite, q.quando)
    return q


def taratura(q, stagionale=True):
    """Landsat meno serie europea = scarto del gruppo + scarto del mare + un'onda annuale, diversa per i satelliti vecchi e nuovi. Restituisce lo scarto di ogni gruppo da Landsat 8 e 9 e l'onda dei vecchi meno quella dei nuovi."""
    posti = sorted(q.posto.unique())
    w = onda(q.quando)
    v = (q.g != NUOVI).to_numpy(float)
    X = [(q.g == g).to_numpy(float) for g in GRUPPI] + [
        (q.posto == p).to_numpy(float) - (q.posto == posti[-1]).to_numpy(float) for p in posti[:-1]
    ]
    if stagionale:
        X += [v * np.cos(w), v * np.sin(w), (1 - v) * np.cos(w), (1 - v) * np.sin(w)]
    b = robusta(np.array(X).T, q.d.to_numpy())
    o = b[-4:] if stagionale else np.zeros(4)
    return dict(zip(GRUPPI, b[:6] - b[5])), (o[0] - o[2], o[1] - o[3])


def scarto(tar, T):
    m, (c, s) = tar
    w = onda(T.data_utc)
    return T.gruppo.map(m).to_numpy(float) + (T.satellite < 8).to_numpy() * (c * np.cos(w) + s * np.sin(w))


def pesca(q, rng):
    return q.iloc[np.concatenate([rng.choice(d, len(d)) for d in q.groupby(["posto", "g"]).indices.values()])]


def correggi(T, tar):
    """Le mediane dei settori corrette, e il motivo per cui un passaggio si toglie."""
    T = T.copy()
    vecchi = T.satellite < 8
    T["scarto"] = scarto(tar, T).round(3)
    e = T.mare_c - T.cci - T.scarto
    T["velo"] = e - e[~vecchi].median()
    T["tolto"] = np.select(
        [vecchi & (T.ora < PRESTO), vecchi & (T.velo < VELO)], ["troppo presto", "velo di nubi"], ""
    )
    T["laguna_ok"] = np.where(vecchi, T.laguna_c + T.ora_laguna - T.scarto, T.laguna_c).round(2)
    for z in P.DENTRO:
        T[f"{z}_ok"] = T[f"{z}_c"].where(
            ~vecchi
        )  # per i vecchi si calcolano dopo, dalle celle: ognuna ha la correzione dell'ora della sua zona
    for z in ("mare", *P.FUORI):
        T[f"{z}_ok"] = np.where(vecchi, T[f"{z}_c"] - T.scarto, T[f"{z}_c"]).round(2)
    return T


def zone_ora(g):
    """I vecchi settori: fasce fra la linea della barriera di Posidonia e tre linee dritte."""
    from shapely.geometry import Polygon, box
    import geopandas as gpd

    a, b = gpd.GeoSeries(gpd.points_from_xy(*zip(*P.BARRIERA)), crs=4326).to_crs(P.UTM)
    k = (b.y - a.y) / (b.x - a.x)
    laguna = g.forme["laguna"]
    basso = Polygon(
        [(x, a.y + k * (x - a.x)) for x in (270000, 282000)] + [(282000, 4180000), (270000, 4180000)]
    )
    alto = laguna.difference(basso)
    mezzo = alto.intersection(box(0, 4193550, 1e6, 4196050))
    return {
        "nord": alto.intersection(box(0, 4196050, 1e6, 5e6)),
        "atolli": mezzo.intersection(box(0, 0, 277200, 5e6)),
        "est": mezzo.intersection(box(277200, 0, 1e6, 5e6)),
        "centro": alto.intersection(box(0, 0, 1e6, 4193550)),
        "sud": laguna.intersection(basso),
    }


def settore_delle_celle(g):
    """Per ogni cella d'acqua il numero della zona che dice quanto correggere l'ora; -1 sul mare. Le celle a cavallo di un confine vanno alla zona piu' vicina."""
    r, c = np.nonzero(g.piene)
    p = shapely.points(P.X0 + P.CELLA * (c + 0.5), P.Y1 - P.CELLA * (r + 0.5))
    zone = zone_ora(g)
    d = np.array([shapely.distance(p, zone[z]) for z in ZONE_ORA])
    return np.where(g.in_laguna, d.argmin(0), -1)


def celle(U, g):
    """Le celle dei passaggi vecchi, corrette, in centesimi di grado: la correzione dell'ora e' quella del settore di ogni cella."""
    z = np.load(QUI / "risultati/celle_storiche.npz")
    posto = {k: i for i, k in enumerate(z["scene"])}
    V = z["valori"][[posto[k] for k in U.scena]]
    s = settore_delle_celle(g)
    ora = np.c_[U[[f"ora_{k}" for k in ZONE_ORA]].to_numpy(), np.zeros(len(U))].round(3)
    return np.where(V == P.VUOTO, np.nan, V + np.round(100 * (ora[:, s] - U.scarto.to_numpy()[:, None]))), s


def base(T):
    w = onda(T.data_utc)
    return np.c_[np.ones(len(T)), np.cos(w), np.sin(w), np.cos(2 * w), np.sin(2 * w)]


def tendenza(T, y, mesi=None, tiri=None, giri=1000):
    """Gradi per decennio, con l'anno tolto da due onde. L'intervallo pesca a caso gli anni interi e, se ci sono i tiri della taratura, anche quelli."""
    k = np.isfinite(y) & (T.data_utc.dt.month.isin(mesi).to_numpy() if mesi else True)
    T, y = T[k].reset_index(drop=True), y[k]
    B, d = base(T), T.dec.to_numpy()
    f = lambda i, v: np.linalg.lstsq(np.c_[B[i], d[i]], v[i], rcond=None)[0][-1]
    posti = list(T.groupby("anno").indices.values())
    rng = np.random.default_rng(11)
    S = [scarto(t, T) for t in tiri] if tiri else None
    R = []
    for n in range(giri):
        i = np.concatenate([posti[a] for a in rng.integers(0, len(posti), len(posti))])
        R.append(f(i, y - S[n % len(S)] if S else y))
    return f(np.arange(len(T)), y), *np.percentile(R, [2.5, 97.5]), len(T)


def main():
    T = leggi()
    q = mari(T)
    tar = taratura(q)
    rng = np.random.default_rng(5)
    tiri = [taratura(pesca(q, rng)) for _ in range(120)]
    T = correggi(T, tar)
    errore = {g: np.std([t[0][g] for t in tiri]) for g in GRUPPI}
    g = P.griglia()
    v = (T.satellite < 8) & (T.tolto == "")
    cubo, dove = celle(T[v], g)
    m = P.mediane(cubo, g)
    prima = T.loc[v, "laguna_ok"].to_numpy()
    for z in P.DALLE_CELLE:
        T.loc[v, f"{z}_ok"] = np.array(m[z], float)
    print(
        "scarti da Landsat 8 e 9:",
        {k: f"{tar[0][k]:.2f} ± {errore[k]:.2f}" for k in GRUPPI[:-1]},
        "| onda dell'anno: %.2f cos %+.2f sen (± %.2f, %.2f)"
        % (*tar[1], *np.std([t[1] for t in tiri], axis=0)),
    )
    print(
        "tolti:",
        T.tolto[T.tolto != ""].value_counts().to_dict(),
        "| vecchi",
        int(v.sum()),
        "| laguna dalle celle meno laguna dai settori: %.3f" % np.nanmean(m["laguna"] - prima),
    )
    T.to_csv(QUI / "risultati/serie_1984.csv", index=False)
    np.savez_compressed(
        QUI / "risultati/celle_corrette.npz",
        scene=T.scena[v].to_numpy(str),
        valori=np.where(np.isfinite(cubo), cubo, P.VUOTO).astype("i2"),
        settore=dove.astype("i1"),
    )
    E = [
        [t[0][k] - tar[0][k] for k in GRUPPI[:-1]] + [t[1][0] - tar[1][0], t[1][1] - tar[1][1]] for t in tiri
    ]
    (QUI / "risultati/taratura.json").write_text(
        json.dumps(
            dict(
                gruppi={k: [round(tar[0][k], 3), round(errore[k], 3)] for k in GRUPPI},
                onda=[round(x, 3) for x in tar[1]],
                errori=[[round(float(x), 3) for x in e] for e in E],
            ),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    D = [(dict(zip(GRUPPI, e[:5] + [0.0])), e[5:]) for e in E]
    U = T[T.tolto == ""].reset_index(drop=True)
    R = []
    voce = lambda dove, quando, x: R.append(
        dict(dove=dove, quando=quando, per_decennio=x[0], basso=x[1], alto=x[2], passaggi=x[3])
    )
    for z in (*P.DALLE_CELLE, *P.FUORI):
        for n, mesi in STAGIONI.items():
            if z in ("laguna", "mare", "atolli", *P.FUORI) or not mesi:
                voce(z, n, tendenza(U, U[f"{z}_ok"].to_numpy(float), mesi, D, 600))
    voce(
        "laguna meno mare delle Egadi",
        "tutto l'anno",
        tendenza(U, (U.laguna_ok - U.egadi_ok).to_numpy(float)),
    )
    for n, mesi in STAGIONI.items():
        voce("bilancio di calore, stessi giorni", n, tendenza(U, U.bilancio.to_numpy(float), mesi, giri=300))
    R = pd.DataFrame(R)
    R.round(3).to_csv(QUI / "risultati/tendenze.csv", index=False)
    print(R.round(2).to_string(index=False))
    B = base(U)
    r = lambda y: y - B @ np.linalg.lstsq(B[np.isfinite(y)], y[np.isfinite(y)], rcond=None)[0]
    a, c = r(U.laguna_ok.to_numpy(float)), r(U.bilancio.to_numpy(float))
    print(
        "serie corretta meno bilancio di calore, per gruppo:",
        pd.Series(a - c).groupby(U.gruppo).median().round(2).to_dict(),
    )
    y = pd.DataFrame(dict(a=a, c=c)).groupby(U.anno).median()
    print(
        "mediane annuali contro bilancio di calore: correlazione %.2f" % y.corr().iloc[0, 1],
        "| scarto per decennio:",
        pd.Series(a).groupby(U.anno // 10 * 10).median().round(2).to_dict(),
    )


if __name__ == "__main__":
    main()
