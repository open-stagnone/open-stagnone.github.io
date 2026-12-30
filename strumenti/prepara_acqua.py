"""Le misure fatte in acqua: prepara i dati della scheda "In acqua" e li confronta con il satellite.

Legge due tabelle trascritte a mano dalle relazioni ufficiali:

    dati/acqua/arpa_2024.csv            ARPA Sicilia, sei punti, una misura al mese nel 2024
    dati/acqua/regione_2005_2006.csv    Regione Siciliana, tre punti, una misura al mese da luglio 2005 a giugno 2006

e le celle di temperatura Landsat (dati/temperatura/temperatura_celle.nc). Scrive:

    dati/acqua/acqua.json               misure, passaggi del satellite sugli stessi punti e confronti
    dati/acqua/punti_di_misura.geojson  i sei punti di ARPA, per la mappa

Va rilanciato solo se cambia una delle tabelle. controlla.py rifa' tutti i conti e si ferma se non tornano.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from netCDF4 import Dataset, num2date
from pyproj import Transformer

DATI = Path(__file__).resolve().parents[1] / "dati"
CARTELLA = DATI / "acqua"
MARE = 38  # psu: la salinita' del mare aperto davanti alla laguna
VICINO = 160  # metri: le celle Landsat da 90 metri attorno a un punto di misura
STESSO_POSTO = 400  # metri: fin qui una stazione del 2005 si confronta con una del 2024
GRANDEZZE = {"sale": "salinita_psu", "temperatura": "temperatura_c", "ossigeno": "ossigeno_perc"}
DOVE = {
    "SM01": "A sud di Punta Tramontana, a un chilometro e mezzo dalla Bocca Nord.",
    "SM02": "Verso la terraferma, a un chilometro da Santa Maria.",
    "SM05": "A ovest di Mozia, in mezzo agli atolli di Posidonia.",
    "SM06": "Fra Mozia e la costa.",
    "SM07": "Accanto all'isola La Scuola, nel mezzo della laguna.",
    "SM08": "Poco a nord della barriera di Posidonia.",
}
TRASPARENZA = {"SM01": 0.3, "SM02": 1.2, "SM05": 0.5, "SM06": 1.1, "SM07": 1.0, "SM08": 1.0}  # tabella 10.4.2


def tabelle():
    arpa = pd.read_csv(CARTELLA / "arpa_2024.csv")
    regione = pd.read_csv(CARTELLA / "regione_2005_2006.csv", parse_dates=["data"])
    return arpa, regione


def in_metri(lon, lat):
    return Transformer.from_crs(4326, 32633, always_xy=True).transform(lon, lat)


def lista(valori, decimali):
    return [None if pd.isna(v) else round(float(v), decimali) for v in valori]


def satellite(punti, anno):
    """I passaggi Landsat di quell'anno su ogni punto: mediana delle celle vicine, in gradi."""
    with Dataset(DATI / "temperatura" / "temperatura_celle.nc") as d:
        quando = pd.to_datetime([str(q) for q in num2date(d["time"][:], d["time"].units)])
        suoi = quando.year == anno
        x, y = np.meshgrid(np.array(d["x"][:]), np.array(d["y"][:]))
        cubo = d["temperatura"][np.flatnonzero(suoi)].filled(np.nan)
    uscita = {}
    for codice, lon, lat in punti:
        est, nord = in_metri(lon, lat)
        vicine = (np.hypot(x - est, y - nord) <= VICINO) & np.isfinite(cubo).any(0)
        valori = pd.DataFrame(cubo[:, vicine], index=quando[suoi]).median(axis=1).dropna()
        uscita[codice] = valori.round(1)
    return uscita, int(suoi.sum())


def vecchie(regione, punti):
    """Le stazioni del 2005-2006 che cadono vicino a una di oggi, mese per mese da gennaio a dicembre."""
    uscita, scelte = {}, {}
    prime = regione.sort_values(["data", "profondita_m"]).groupby(["punto", "data"], as_index=False).first()
    for nome, t in prime.dropna(subset=["lat"]).groupby("punto"):
        est, nord = in_metri(t.lon.iloc[0], t.lat.iloc[0])
        distanze = {
            c: float(np.hypot(*np.subtract(in_metri(lon, lat), (est, nord)))) for c, lon, lat in punti
        }
        codice = min(distanze, key=distanze.get)
        if distanze[codice] > STESSO_POSTO:
            continue
        t = t.sort_values("data", key=lambda d: d.dt.month)
        chiave = nome.lower()
        scelte[codice] = chiave
        uscita[chiave] = {
            "nome": nome,
            "metri": round(distanze[codice]),
            "date": t.data.dt.strftime("%Y-%m-%d").tolist(),
            "sale": lista(t.salinita_psu, 2),
            "temperatura": lista(t.temperatura_c, 2),
        }
    return uscita, scelte


def calcola():
    """Tutto quello che la scheda mostra, ricavato dalle due tabelle e dal satellite."""
    arpa, regione = tabelle()
    elenco = list(arpa.drop_duplicates("punto")[["punto", "lon", "lat"]].itertuples(index=False, name=None))
    anno = int(arpa.mese.str[:4].iloc[0])
    passaggi, quanti = satellite(elenco, anno)
    prima, stesse = vecchie(regione, elenco)

    punti, coppie = [], []
    for codice, lon, lat in elenco:
        sue = arpa[arpa.punto == codice].sort_values("mese")
        landsat = passaggi[codice]
        del_mese = landsat.groupby(landsat.index.month).mean()
        scarti = del_mese - sue.temperatura_c.set_axis(range(1, 13))
        coppie += [(sue.temperatura_c.iloc[m - 1], del_mese[m]) for m in del_mese.index]
        punti.append(
            {
                "codice": codice,
                "nome": sue.nome.iloc[0],
                "dove": DOVE[codice],
                "lon": lon,
                "lat": lat,
                **{nome: lista(sue[colonna], 2) for nome, colonna in GRANDEZZE.items()},
                "trasparenza": TRASPARENZA[codice],
                "satellite": [[f"{t:%Y-%m-%d}", float(v)] for t, v in landsat.items()],
                "scarto": round(float(scarti.mean()), 1),
                "prima": stesse.get(codice),
            }
        )
    sonda, cielo = np.array(coppie).T
    fondo = regione.dropna(subset=["profondita_m"]).groupby(["punto", "data"]).temperatura_c
    return {
        "anno": anno,
        "mare": MARE,
        "punti": punti,
        "prima": {
            "dal": f"{regione.data.min():%Y-%m-%d}",
            "al": f"{regione.data.max():%Y-%m-%d}",
            "punti": prima,
        },
        "confronti": {
            "passaggi": quanti,
            "coppie": len(coppie),
            "medio": round(float((cielo - sonda).mean()), 1),
            "tipico": round(float(np.sqrt(((cielo - sonda) ** 2).mean())), 1),
            "fondo": round(float((fondo.max() - fondo.min()).max()), 1),
            "sale_medio": round(float(arpa.salinita_psu.mean()), 2),
        },
    }


def mappa(contenuto):
    """I sei punti con quello che si legge toccandoli."""

    def fra(valori, decimali):
        a, b = min(valori), max(valori)
        return f"da {a:.{decimali}f} a {b:.{decimali}f}".replace(".", ",")

    elementi = []
    for p in contenuto["punti"]:
        ossigeno = [
            v for v in p["ossigeno"] if v > 50
        ]  # un valore isolato di 18,6% e' quasi certamente un errore
        elementi.append(
            {
                "type": "Feature",
                "properties": {
                    "nome": p["nome"],
                    "codice": p["codice"],
                    "misura": f"Sale {fra(p['sale'], 1)} psu",
                    "altro": f"Temperatura {fra(p['temperatura'], 1)} °C, ossigeno {fra(ossigeno, 0)}%. "
                    f"ARPA Sicilia, {contenuto['anno']}",
                },
                "geometry": {"type": "Point", "coordinates": [p["lon"], p["lat"]]},
            }
        )
    return {"type": "FeatureCollection", "features": elementi}


def main():
    contenuto = calcola()
    for nome, cosa in (("acqua.json", contenuto), ("punti_di_misura.geojson", mappa(contenuto))):
        testo = json.dumps(cosa, ensure_ascii=False, separators=(",", ":"))
        (CARTELLA / nome).write_text(testo, encoding="utf-8")
    print(contenuto["confronti"])
    for p in contenuto["punti"]:
        print(p["codice"], p["nome"], "| satellite - sonda", p["scarto"], "| prima:", p["prima"])


if __name__ == "__main__":
    main()
