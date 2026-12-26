"""Profondita' della laguna misurate dal laser ICESat-2: un punto ogni 10 metri lungo ogni passaggio.

Metodo:
1. dei fotoni che il prodotto ATL24 assegna al fondo si tengono quelli con fiducia di almeno 0,6 e con il codice di
   qualita' normale, ad almeno 20 metri dalla riva. Gli altri codici vanno tolti: quando l'acqua e' a specchio l'eco della
   superficie e' cosi' forte che lo strumento ne vede altre due, sempre a 0,70 e 1,10 metri, che sembrano fondo;
2. si scartano i fotoni piu' fondi di 3,6 metri, che in laguna non esistono, e i passaggi in cui sono la maggioranza: di
   giorno la luce del sole crea falsi fondi;
3. lungo ogni fascio si prende la mediana dei fotoni in tratti da 10 metri, se sono almeno 3;
4. il fondo e' una quota sul geoide EGM2008. La profondita' si riferisce al livello mediano dell'acqua in tutti i
   passaggi, cosi' giorni con l'acqua alta e giorni con l'acqua bassa si possono confrontare.

Prima serve scarica_icesat.py. Scrive in dati/profondita/:
    profondita_laser.csv        tutti i tratti, con quote e livelli dell'acqua, da scaricare
    profondita_laser.geojson    gli stessi per la mappa e per i profili della sezione Analisi
    profili.json                data, ora e livello dell'acqua di ogni profilo, e quanto tornano le misure ripetute
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from prepara_temperatura import BARRIERA, UTM, confini
from scarica_icesat import FASCI, LAVORO

USCITA = Path(__file__).resolve().parents[1] / "dati" / "profondita"
RIVA = 20  # metri
FIDUCIA = 0.6
FONDO = 3.6  # metri: la laguna non e' piu' profonda di cosi'
TRATTO = 10  # metri
FOTONI = 3
VICINI = 15  # metri, per confrontare le misure ripetute
PROFILO = 40  # tratti: sotto, un passaggio e' troppo corto per farne un profilo
PARTI = (  # fino a quale coordinata est, nome breve e nome per esteso
    (275900, "ovest", "lungo Isola Lunga"),
    (277300, "centro", "al centro"),
    (1e6, "est", "lungo la costa est"),
)
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
FONDO_PH, SUPERFICIE_PH = 40, 41
ORIGINE = datetime(2018, 1, 1)  # da qui contano i secondi di ICESat-2


def leggi(file, laguna):
    """I fotoni di fondo e di superficie dentro la laguna, con le coordinate in metri."""
    d = np.load(file)
    if not d.files:
        return None
    q = pd.DataFrame({k: d[k] for k in d.files})
    q = q[q.classe.isin((FONDO_PH, SUPERFICIE_PH))]
    punti = gpd.GeoSeries(gpd.points_from_xy(q.lon, q.lat), crs=4326).to_crs(UTM)
    q["x"], q["y"] = punti.x.to_numpy(), punti.y.to_numpy()
    q = q[punti.within(laguna).to_numpy()]
    _, quando, orbita = file.stem.split("_")[:3]
    q["data"], q["orbita"] = f"{quando[:4]}-{quando[4:6]}-{quando[6:8]}", int(orbita[:4])
    return q


def tratti(q, livello):
    """La mediana del fondo ogni 10 metri lungo ogni fascio, da sud a nord."""
    b = q[(q.classe == FONDO_PH) & (q.fiducia >= FIDUCIA) & (q.qualita == 0)].copy()
    b["profondita"] = b.superficie - b.quota
    if len(b) < 30 or (b.profondita > FONDO).mean() > 0.5:
        return None
    b = b[(b.profondita > 0) & (b.profondita <= FONDO)]
    b["tratto"] = (b.y // TRATTO).astype(int)
    g = b.groupby(["fascio", "tratto"])
    t = g.agg(
        x=("x", "median"),
        y=("y", "median"),
        quota=("quota", "median"),
        fotoni=("quota", "size"),
        basso=("quota", lambda v: np.percentile(v, 10)),
        alto=("quota", lambda v: np.percentile(v, 90)),
    ).reset_index()
    return t[t.fotoni >= FOTONI].assign(livello=livello, data=q.data.iloc[0], orbita=q.orbita.iloc[0])


def ripetizioni(t):
    """Quanto cambia la quota del fondo fra due passaggi di date diverse, dove cadono entro 15 metri uno dall'altro."""
    albero = cKDTree(t[["x", "y"]].to_numpy())
    coppie = albero.query_pairs(VICINI, output_type="ndarray")
    a, b = t.iloc[coppie[:, 0]], t.iloc[coppie[:, 1]]
    altre = a.data.to_numpy() != b.data.to_numpy()
    return (a.quota.to_numpy() - b.quota.to_numpy())[altre]


def dalla_barriera(x, y):
    """Metri a nord della linea fra Punta dello Stagnone e Punta Palermo: negativi nel bacino sud."""
    a, b = gpd.GeoSeries(gpd.points_from_xy(*zip(*BARRIERA)), crs=4326).to_crs(UTM)
    pendenza = (b.y - a.y) / (b.x - a.x)
    return (y - a.y - pendenza * (x - a.x)) * np.cos(np.arctan(pendenza))


def in_lettere(data):
    anno, mese, giorno = data.split("-")
    return f"{int(giorno)} {MESI[int(mese) - 1]} {anno}"


def profili(t):
    """Un profilo per ogni coppia di fasci, che corrono a 90 metri uno dall'altro. Il nome dice da che parte passa."""
    elenco, quale = [], pd.Series(-1, index=t.index)
    for (data, _), g in t.groupby(["data", t.fascio // 2]):
        if len(g) < PROFILO:
            continue
        x = g.x.median()
        breve, parte = next((b, p) for limite, b, p in PARTI if x < limite)
        quale[g.index] = len(elenco)
        elenco.append(
            {
                "id": f"{data}-{breve}",
                "nome": f"{in_lettere(data)}, {parte}",
                "data": data,
                "ora": g.ora.iloc[0],
                "livello": round(float(g.livello.iloc[0]), 2),
                "tratti": len(g),
                "mediana": round(float(g.profondita.median()), 2),
            }
        )
    return elenco, quale


def main():
    laguna = confini()[0]["laguna"].buffer(-RIVA)
    tutti = []
    for file in sorted(LAVORO.glob("ATL24_*[0-9].npz")):
        q = leggi(file, laguna)
        if q is None or (q.classe == SUPERFICIE_PH).sum() < 200:
            continue
        t = tratti(q, float(q.superficie[q.classe == SUPERFICIE_PH].median()))
        if t is not None and len(t) >= 10:
            tutti.append(t.assign(ora=f"{ORIGINE + timedelta(seconds=float(q.tempo.median())):%H:%M}"))
    t = pd.concat(tutti, ignore_index=True)
    medio = float(t.groupby("data").livello.first().median())
    t["profondita"] = medio - t.quota
    t["da"] = dalla_barriera(t.x, t.y)
    gradi = gpd.GeoSeries(gpd.points_from_xy(t.x, t.y), crs=UTM).to_crs(4326)
    t["lon"], t["lat"] = gradi.x.to_numpy(), gradi.y.to_numpy()
    elenco, t["profilo"] = profili(t)
    differenze = np.abs(ripetizioni(t))

    USCITA.mkdir(exist_ok=True)
    tabella = pd.DataFrame(
        {
            "data": t.data,
            "ora_utc": t.ora,
            "orbita": t.orbita,
            "fascio": [FASCI[k] for k in t.fascio],
            "lon": t.lon.round(6),
            "lat": t.lat.round(6),
            "profondita_m": t.profondita.round(2),
            "quota_fondo_m": t.quota.round(2),
            "quota_fondo_p10_m": t.basso.round(2),
            "quota_fondo_p90_m": t.alto.round(2),
            "livello_acqua_m": t.livello.round(2),
            "fotoni": t.fotoni,
            "dalla_barriera_m": t.da.round().astype(int),
        }
    )
    tabella.to_csv(USCITA / "profondita_laser.csv", index=False, encoding="utf-8", lineterminator="\n")
    elementi = [
        {
            "type": "Feature",
            "properties": {
                "k": int(r.profilo),
                "p": round(r.profondita, 2),
                "da": round(r.da),
                "metri": f"{r.profondita:.2f} m".replace(".", ","),
                "data": in_lettere(r.data),
            },
            "geometry": {"type": "Point", "coordinates": [round(r.lon, 5), round(r.lat, 5)]},
        }
        for r in t.itertuples()
    ]
    contenuto = {
        "primo": t.data.min(),
        "ultimo": t.data.max(),
        "date": int(t.data.nunique()),
        "tratti": len(t),
        "livello": round(medio, 2),
        "ripetute": {
            "confronti": len(differenze),
            "mediana_cm": round(float(np.median(differenze)) * 100),
            "p90_cm": round(float(np.percentile(differenze, 90)) * 100),
        },
        "profili": elenco,
    }
    for nome, cosa in (
        ("profondita_laser.geojson", {"type": "FeatureCollection", "features": elementi}),
        ("profili.json", contenuto),
    ):
        testo = json.dumps(cosa, ensure_ascii=False, separators=(",", ":"))
        (USCITA / nome).write_text(testo, encoding="utf-8")
    print({k: v for k, v in contenuto.items() if k != "profili"})
    print(
        "\n".join(
            f"{v['tratti']:4d} tratti, {v['mediana']:.2f} m, acqua {v['livello']:+.2f}  {v['nome']}"
            for v in elenco
        )
    )
    for f in sorted(USCITA.iterdir()):
        print(f"{f.name}: {f.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
