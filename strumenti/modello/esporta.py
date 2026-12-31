"""Porta i risultati nel sito, in dati/correnti. Uso: python esporta.py [giorni] [ricambio] [strati]

giorni     correnti ora per ora di brezza, maestrale e scirocco   -> brezza.bin.gz, maestrale.bin.gz, scirocco.bin.gz, giorni.json
ricambio   giorni in laguna e sale, mese per mese e cella per cella, con la fascia fra le ipotesi; le prove di apertura -> mesi.bin.gz, opere.bin.gz, ricambio.json
strati     la mappa d'estate dei giorni in laguna e quella del sale, per il menu degli strati e i percorsi
"""

import gzip, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ASSE_NORD = np.array(
    [(276470, 4198430), (276390, 4198150), (276340, 4197650), (276230, 4197250)], float
)  # lo stesso di stagnone2d.py, che pero' chiede numba
QUI = Path(__file__).resolve().parent
SITO = QUI.parents[1]
PAL = QUI / "ingressi/palermo"
sys.path.insert(0, str(SITO / "strumenti"))
import raster_web as W

ANNO = QUI / "risultati/anno"
OUT = SITO / "dati/correnti"
OUT.mkdir(exist_ok=True)
ROSA = ["nord", "nord-est", "est", "sud-est", "sud", "sud-ovest", "ovest", "nord-ovest"]


def scrivi(nome, dati):
    (OUT / nome).write_bytes(gzip.compress(dati.tobytes(), 9, mtime=0))
    return f"dati/correnti/{nome}"


def testo(nome, d):
    (OUT / nome).write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("scritto", nome, (OUT / nome).stat().st_size, "byte")


def ritaglio(maschera):
    r, c = np.where(maschera)
    return slice(r.min(), r.max() + 1), slice(c.min(), c.max() + 1)


def griglia(x, y, taglio, passo=50.0):
    r, c = taglio
    nx, ny = int(c.stop - c.start), int(r.stop - r.start)
    q = W.polinomi(float(x[c.start]) - passo / 2, float(y[r.start]) + passo / 2, passo, nx, ny)
    return dict(nx=nx, ny=ny, passo=int(passo), **q)


NOMI = {
    "brezza": (
        "Brezza d'estate",
        "Il giorno con vento e marea più vicini alla media di luglio e agosto 2024.",
    ),
    "maestrale": ("Maestrale", "Vento teso da nord-ovest per tutto il giorno."),
    "scirocco": ("Scirocco", "Vento teso da sud-est per tutto il giorno."),
}


def giorni():
    scala, G, forma = 0.0025, [], None
    for n, (nome, che) in NOMI.items():
        g = np.load(QUI / f"risultati/giorni/{n}.npz", allow_pickle=True)
        A = g["acqua"].astype(bool)
        t = ritaglio(A)
        z = np.stack([g["est"], g["nord"]], 1)[(slice(None), slice(None), *t)]
        q = np.where(A[t], np.clip(np.round(z / scala), -127, 127), -128).astype("i1")
        forma = griglia(g["x"], g["y"], t)
        v = g["vento"]
        e, w = (-v[:, 0] * f(np.radians(v[:, 1])) for f in (np.sin, np.cos))
        da = ROSA[int((np.degrees(np.arctan2(-e.mean(), -w.mean())) % 360 + 22.5) // 45) % 8]
        vel = 100 * np.hypot(g["est"], g["nord"])[:, g["laguna"]].mean()
        d = pd.Timestamp(str(g["giorno"]))
        netto = g["portate"][:, 0].mean()
        G.append(
            dict(
                id=n,
                nome=nome,
                quando=f"{d.day} luglio {d.year}",
                testo=che,
                breve=f"{'Da nord a sud' if netto > 3 else 'Da sud a nord' if netto < -3 else 'Avanti e indietro con la marea, quasi senza ricambio'}",
                da=da,
                velocita=round(float(vel), 1),
                file=scrivi(f"{n}.bin.gz", q),
                vento=[[round(float(a), 1), ROSA[int((b + 22.5) // 45) % 8]] for a, b in v],
                livello=[round(float(a), 3) for a in g["livello"]],
                nord=[round(float(a), 1) for a in g["portate"][:, 0]],
                sud=[round(float(a), 1) for a in g["portate"][:, 1]],
            )
        )
        print(
            n,
            "vento da",
            da,
            "| velocita' %.1f cm/s | netto nord %+.0f m3/s | celle fuori scala %d"
            % (vel, netto, int((np.abs(z) > 127 * scala).sum())),
            (OUT / f"{n}.bin.gz").stat().st_size,
            "byte",
        )
    netcdf()
    testo(
        "giorni.json",
        dict(
            scala=scala,
            nx=forma["nx"],
            ny=forma["ny"],
            passo=forma["passo"],
            lon=forma["lon"],
            lat=forma["lat"],
            giorni=G,
        ),
    )


def netcdf():
    """Le tre giornate in un file solo, per chi vuole analizzarle: componenti est e nord, ora per ora, con vento, livello del mare e portate alle bocche."""
    from netCDF4 import Dataset
    from pyproj import Transformer

    Q = {n: np.load(QUI / f"risultati/giorni/{n}.npz", allow_pickle=True) for n in NOMI}
    g = next(iter(Q.values()))
    A = g["acqua"].astype(bool)
    r, c = ritaglio(A)
    x, y = g["x"][c], g["y"][r]
    X, Y = np.meshgrid(x, y)
    lon, lat = Transformer.from_crs(32633, 4326, always_xy=True).transform(X, Y)
    with Dataset(OUT / "correnti.nc", "w", format="NETCDF4") as d:
        for n, v in (("giorno", 3), ("ora", 24), ("y", len(y)), ("x", len(x))):
            d.createDimension(n, v)

        def metti(nome, tipo, dim, v, unita, lungo, **k):
            q = d.createVariable(nome, tipo, dim, zlib=True, complevel=9, **k)
            q.units = unita
            q.long_name = lungo
            q.set_auto_maskandscale(True)
            q[:] = v

        nomi = d.createVariable("giorno", str, ("giorno",))
        nomi[:] = np.array([f"{n}, {q['giorno']}" for n, q in Q.items()], object)
        metti("ora", "i2", ("ora",), np.arange(24), "ora italiana (UTC+2)", "ora del giorno")
        metti("x", "f8", ("x",), x, "m", "est, EPSG:32633")
        metti("y", "f8", ("y",), y, "m", "nord, EPSG:32633")
        metti("lon", "f4", ("y", "x"), lon, "degrees_east", "longitudine")
        metti("lat", "f4", ("y", "x"), lat, "degrees_north", "latitudine")
        for k, lungo in (
            ("est", "velocita' verso est, media sulla verticale"),
            ("nord", "velocita' verso nord, media sulla verticale"),
        ):
            z = np.stack([q[k] for q in Q.values()])[:, :, r, c]
            v = d.createVariable(
                f"corrente_{k}", "i2", ("giorno", "ora", "y", "x"), zlib=True, complevel=9, fill_value=-32768
            )
            v.scale_factor = 0.001
            v.units = "m s-1"
            v.long_name = lungo
            v[:] = np.ma.masked_array(z, np.broadcast_to(~A[r, c], z.shape))
        metti(
            "vento",
            "f4",
            ("giorno", "ora"),
            np.stack([q["vento"][:, 0] for q in Q.values()]),
            "m s-1",
            "velocita' del vento a 10 metri",
        )
        metti(
            "vento_da",
            "f4",
            ("giorno", "ora"),
            np.stack([q["vento"][:, 1] for q in Q.values()]),
            "gradi",
            "direzione da cui viene il vento",
        )
        metti(
            "livello_mare",
            "f4",
            ("giorno", "ora"),
            np.stack([q["livello"] for q in Q.values()]),
            "m",
            "livello del mare rispetto a quello medio",
        )
        for i, k in enumerate(("nord", "sud")):
            metti(
                f"portata_{k}",
                "f4",
                ("giorno", "ora"),
                np.stack([q["portate"][:, i] for q in Q.values()]),
                "m3 s-1",
                f"acqua che entra dalla Bocca {k.capitalize()}, negativa se esce",
            )
        d.title = "Correnti dello Stagnone di Marsala in tre giorni di luglio 2024"
        d.source = "Modello Open Stagnone, celle di 50 metri"
        d.license = "CC BY 4.0"
        d.references = "https://open-stagnone.github.io/"
    print("scritto correnti.nc", (OUT / "correnti.nc").stat().st_size, "byte")


def verifica():
    """La pagella del modello: quanto sbaglia contro ogni misura vera."""
    r = pd.read_csv(QUI / "risultati/taratura_livelli.csv")
    k = r[
        (r.attrito == "uniforme") & (r.Ks == 10) & (r.cd.round(4) == 0.0025) & (r.soglia_nord == 0.67)
    ].iloc[0]
    L = pd.read_csv(QUI / "risultati/livelli_base.csv", parse_dates=["utc"]).set_index("utc")
    o = (
        pd.read_csv(next(PAL.glob("*wl_AltavilaEst_10min_UTC.csv")), parse_dates=["datetime_utc"])
        .set_index("datetime_utc")
        .wl_m.reindex(L.index)
        .interpolate()
    )
    d = (o - o.mean()) - (L.altavilla - L.altavilla.mean())
    p = pd.read_csv(QUI / "risultati/punteggi.csv").set_index("prova").loc[RIF]
    g = pd.read_csv(QUI / "risultati/galleggianti_base_misurato.csv")
    v = lambda c: g[(g.quota_vento == 0.02) & (g.corrente == c)].iloc[0]
    a, s = v("si"), v("no")
    u = lambda x, n=1: round(float(x), n) + 0.0
    q = dict(
        livelli=dict(
            taratura=u(k.tar_errore_cm), verifica=u(k.ver_errore_cm), intero=u(100 * np.sqrt((d**2).mean()))
        ),
        sale=dict(
            misure=72,
            errore=u(p.sale_errore),
            scarto=u(p.sale_scarto),
            correlazione=u(p.sale_corr, 2),
            dentro=int(round(p.dentro_perc)),
            mai_visti=u(json.loads((QUI / "risultati/scelta_incrociata.json").read_text())["mesi_mai_visti"]),
        ),
        temperatura=dict(errore=u(p.temp_errore), scarto=u(p.temp_scarto), satellite=u(p.landsat_scarto)),
        galleggianti=dict(
            quanti=int(a.galleggianti),
            mediana=int(round(a.mediana_m, -1)),
            solo_vento=int(round(s.mediana_m, -1)),
            punteggio=u(a.punteggio, 2),
            punteggio_vento=u(s.punteggio, 2),
        ),
    )
    (QUI / "risultati/verifica.json").write_text(json.dumps(q, indent=1), encoding="utf-8")
    print(q)
    return q


RIF = "base"
ESTATE = ("2024-07", "2024-08")
ZONE = ("laguna", "bocca_nord", "nord", "centro", "soglia", "sud")
FERMA = "centro"  # dove l'acqua ristagna di piu': li' si misurano le opere


def reggono():
    """Le ipotesi che reggono contro le misure, scelte in confronto.py. La prima e' quella di riferimento."""
    return json.loads((QUI / "risultati/ipotesi_che_reggono.json").read_text(encoding="utf-8"))


def mappe(nome):
    q = np.load(ANNO / f"{nome}_mappe.npz")
    return (
        {c: q["mappe"][:, i] for i, c in enumerate(q["campi"])},
        [str(m) for m in q["mesi"]],
        q["x"],
        q["y"],
    )


def zone():
    g = np.load(QUI / "ingressi/griglia_50m.npz")
    return {z: g[f"s_{z}"].astype(bool) for z in ZONE}, g["laguna"].astype(bool)


def ricambio():
    Z, L = zone()
    I = reggono()
    M = {n: mappe(n) for n in I}
    _, mesi, x, y = M[RIF]
    k = [mesi.index(f"2024-{m:02d}") for m in range(1, 13)]
    t = ritaglio(L)
    G = griglia(x, y, t)
    A = L[t]
    serie = json.loads((SITO / "dati/temperatura/serie.json").read_text(encoding="utf-8"))
    nomi = {s["id"]: s for s in serie["settori"]}
    campi = {"giorni": ("eta", 0.25, 0.0, [0, 50]), "sale": ("sale", 0.1, 30.0, [38, 50])}
    q = np.stack(
        [
            np.where(A, np.clip(np.round((M[RIF][0][c][k][(slice(None), *t)] - zero) / s), 0, 254), 255)
            for c, s, zero, _ in campi.values()
        ]
    ).astype("u1")
    file = scrivi("mesi.bin.gz", q)
    media = lambda n, c, z: [round(float(M[n][0][c][i][Z[z]].mean()), 2) for i in k]
    zz = []
    for z in ZONE:
        d = dict(id=z, nome=nomi[z]["nome"], dove=nomi[z]["dove"])
        for che, (c, *_r) in campi.items():
            v = np.array([media(n, c, z) for n in I])
            d[che] = media(RIF, c, z)
            d[f"{che}_basso"] = v.min(0).round(2).tolist()
            d[f"{che}_alto"] = v.max(0).round(2).tolist()
        zz.append(d)
    a = pd.read_csv(SITO / "dati/acqua/arpa_2024.csv")
    from pyproj import Transformer

    tr = Transformer.from_crs(4326, 32633, always_xy=True)
    mis = {}
    for p, d in a.groupby("punto"):
        px, py = tr.transform(d.lon.iloc[0], d.lat.iloc[0])
        r, c = int(np.argmin(abs(y - py))), int(np.argmin(abs(x - px)))
        z = next(n for n in ZONE[1:] if Z[n][r, c])
        mis.setdefault(z, []).append(dict(punto=p, nome=d.nome.iloc[0], sale=d.salinita_psu.tolist()))
    print("punti ARPA per zona:", {z: [p["punto"] for p in v] for z, v in mis.items()})
    O, om = opere(I, Z, L, t)
    ks = [mesi.index(m) for m in ESTATE]
    oggi = {
        che: round(float(M[RIF][0][c][ks].mean(0)[Z[FERMA]].mean()), 1)
        for che, c in (("giorni", "eta"), ("sale", "sale"))
    }
    testo(
        "ricambio.json",
        dict(
            anno=2024,
            mare=37.8,
            griglia=G,
            mappe=dict(
                file=file,
                campi={
                    n: dict(posto=i, scala=s, zero=zero, intervallo=iv)
                    for i, (n, (_c, s, zero, iv)) in enumerate(campi.items())
                },
                opere=om,
            ),
            zone=zz,
            misure=mis,
            opere=O,
            oggi=oggi,
            ipotesi=len(I),
            verifica=verifica(),
        ),
    )


OPERE = {  # nome, in due parole, descrizione, geometria in EPSG:32633
    "nord_150": (
        "Bocca Nord scavata",
        "150 metri per 1,2 di fondo",
        "Un canale largo 150 metri e profondo 1,2 nella soglia bassa della Bocca Nord.",
        "asse",
    ),
    "nord_50": (
        "Bocca Nord scavata",
        "50 metri per 1,2 di fondo",
        "Un canale largo 50 metri e profondo 1,2 nella soglia bassa della Bocca Nord.",
        "asse",
    ),
    "centro_30": (
        "Passaggio al centro",
        "30 metri per 1 di fondo",
        "Un canale nuovo attraverso il centro di Isola Lunga, lungo circa 1 chilometro fino al primo fondo sufficiente. Oggi lì non c'è nessun passaggio.",
        [(275080, 4194880), (275947, 4194798)],
    ),
    "altavilla_30": (
        "Canale di Altavilla",
        "30 metri per 1 di fondo",
        "Il canale che attraversa il nord di Isola Lunga, oggi chiuso dalla sabbia, riaperto dal mare fino al primo fondo sufficiente: circa 1,3 chilometri. Presa e sbocco sono quelli del decreto regionale 1147 del 2026; larghezza e profondità le abbiamo scelte noi.",
        [(274620, 4195665), (275415, 4196501)],
    ),
    "altavilla_10": (
        "Canale di Altavilla",
        "10 metri per 1 di fondo",
        "Lo stesso canale di Altavilla, ma largo un terzo.",
        [(274620, 4195665), (275415, 4196501)],
    ),
    "pompa_1": (
        "Pompa ad Altavilla",
        "1 metro cubo al secondo",
        "Acqua di mare spinta in laguna giorno e notte, allo sbocco del canale di Altavilla. La portata l'abbiamo scelta noi.",
        [(275415, 4196501)],
    ),
}


def opere(I, Z, L, t):
    from pyproj import Transformer

    tr = Transformer.from_crs(32633, 4326, always_xy=True)
    P = np.load(QUI / "ingressi/praterie_50m.npz") if (QUI / "ingressi/praterie_50m.npz").exists() else None
    R, mm = [], []
    estate = lambda n, c: (lambda q: q[0][c][[q[1].index(m) for m in ESTATE]].mean(0))(mappe(n))
    w = Z[FERMA]
    for o, (nome, breve, che, geo) in OPERE.items():
        v = {
            n: {c: estate(f"{o}__{n}", c) - estate(n, c) for c in ("eta", "sale", "temp")}
            for n in I
            if (ANNO / f"{o}__{n}.json").exists()
        }
        if RIF not in v:
            print("manca", o)
            continue
        d = [float(q["eta"][w].mean()) for q in v.values()]
        j = json.loads((ANNO / f"{o}__{RIF}.json").read_text())
        xy = ASSE_NORD.tolist() if geo == "asse" else geo
        ll = [[round(a, 6) for a in tr.transform(*p)] for p in xy]
        R.append(
            dict(
                id=o,
                nome=nome,
                breve=breve,
                testo=che,
                giorni=round(float(v[RIF]["eta"][w].mean()), 1),
                basso=round(min(d), 1),
                alto=round(max(d), 1),
                sale=round(float(v[RIF]["sale"][w].mean()), 1),
                temperatura=round(float(v[RIF]["temp"][w].mean()), 1) + 0.0,
                scavo=int(round(j["scavo_m3"], -3)) or None,
                dove=(
                    dict(type="LineString", coordinates=ll)
                    if len(ll) > 1
                    else dict(type="Point", coordinates=ll[0])
                ),
            )
        )
        mm.append((float(v[RIF]["eta"][w].mean()), v[RIF]["eta"][t]))
    ordine = np.argsort([m for m, _ in mm])
    massimo = int(np.ceil(np.percentile(np.abs(np.concatenate([m[L[t]] for _, m in mm])), 99) / 5) * 5)
    scala = 0.25
    q = np.stack(
        [np.where(L[t], np.clip(np.round(mm[i][1] / scala), -127, 127), -128) for i in ordine]
    ).astype("i1")
    for i in ordine:
        r = R[i]
        print(
            f"{r['id']:13s} {r['giorni']:+.1f} giorni (da {r['alto']:+.1f} a {r['basso']:+.1f}), sale {r['sale']:+.1f}, temperatura {r['temperatura']:+.1f}, scavo {r['scavo']}"
        )
    return [R[i] for i in ordine], dict(file=scrivi("opere.bin.gz", q), scala=scala, massimo=massimo)


def strati():
    """GeoTIFF da scaricare: le medie di luglio e agosto, e i dodici mesi in un file solo."""
    import rasterio as rio
    from affine import Affine

    Z, L = zone()
    m, mesi, x, y = mappe(RIF)
    r, c = ritaglio(L)
    T = Affine(50, 0, x[c.start] - 25, 0, -50, y[r.start] + 25)
    D = SITO / "dati/geotiff"
    for nome, campo, che in (
        ("giorni_in_laguna", "eta", "Giorni dall'ultimo contatto con il mare"),
        ("sale_calcolato", "sale", "Salinita' calcolata, psu"),
    ):
        estate = m[campo][[mesi.index(k) for k in ESTATE]].mean(0)[None]
        tutti = m[campo][[mesi.index(f"2024-{k:02d}") for k in range(1, 13)]]
        for f, z, etichette in (
            (f"{nome}_estate", estate, ["luglio e agosto 2024"]),
            (f"{nome}_mesi", tutti, [f"2024-{k:02d}" for k in range(1, 13)]),
        ):
            if f == "sale_calcolato_estate":
                continue  # in rete basta il file dei dodici mesi
            z = np.where(L, z, -9999)[:, r, c].astype("f4")
            with rio.open(
                D / f"{f}.tif",
                "w",
                driver="GTiff",
                height=z.shape[1],
                width=z.shape[2],
                count=len(z),
                dtype="float32",
                crs="EPSG:32633",
                transform=T,
                nodata=-9999,
                compress="deflate",
                predictor=3,
            ) as o:
                o.write(z)
                o.update_tags(titolo=che, fonte="Modello Open Stagnone", licenza="CC BY 4.0", anno="2024")
                for i, e in enumerate(etichette):
                    o.set_band_description(i + 1, e)
            print("scritto", f"{f}.tif", (D / f"{f}.tif").stat().st_size, "byte")


if __name__ == "__main__":
    for n in sys.argv[1:] or ("giorni", "ricambio", "strati"):
        globals()[n]()
