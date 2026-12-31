"""Gli esempi svolti e i numeri per la scheda di metodo della temperatura.

La serie cresce ogni settimana e la scheda no: per questo tutto quello che la scheda scrive si ferma qui, in un file con la sua data.
I passaggi e i punti degli esempi si scelgono con una regola, non a mano:
- il punto e' quello in cui ARPA misura l'acqua in mezzo agli atolli (SM05);
- il passaggio e' quello di luglio e agosto 2024, l'anno delle misure di ARPA, con l'incertezza dichiarata piu' bassa;
- il passaggio scartato e' l'unico tolto per nubi sottili;
- quello vecchio e' il primo dell'estate 1994, a meta' del periodo in cui Landsat 5 sbagliava di piu'.

    python esempio_temperatura.py

Servono i ritagli dei primi due passaggi (scarica_landsat.py) e Node, che calcola le tendenze con lo stesso codice della pagina.
Scrive dati/metodi/temperatura.json, da cui schede_metodo.py impagina la scheda.
"""

import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio as rio
from pyproj import Transformer

import prepara_temperatura as serie
from scarica_landsat import LAVORO

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
USCITA = DATI / "metodi"
PUNTO = "SM05"
A_METRI = Transformer.from_crs(4326, serie.UTM, always_xy=True)
K = serie.K
MAPPE = {
    "mattina": "temperatura_estate_mattina",
    "pomeriggio": "temperatura_estate_pomeriggio",
    "notte": "temperatura_estate_notte",
    "inverno": "temperatura_inverno_mattina",
}


def leggi_json(nome):
    return json.loads((DATI / nome).read_text(encoding="utf-8"))


def tondi(valori, decimali=2):
    return [None if v is None or v != v else round(float(v), decimali) for v in valori]


class Posto:
    """Una cella da 90 metri: la sua riga e colonna, i nove pixel da 30 metri e il suo numero fra le celle d'acqua."""

    def __init__(self, g, lon, lat):
        x, y = A_METRI.transform(lon, lat)
        self.x, self.y = x, y
        self.colonna, self.riga = int((x - serie.X0) // serie.CELLA), int((serie.Y1 - y) // serie.CELLA)
        assert g.piene[self.riga, self.colonna], "il punto non cade in una cella d'acqua"
        numero = np.full(g.piene.shape, -1)
        numero[g.piene] = np.arange(g.piene.sum())
        self.k = numero[self.riga, self.colonna]
        self.pixel = np.s_[self.riga * K : (self.riga + 1) * K, self.colonna * K : (self.colonna + 1) * K]


def atteso(soglie, nome, quando):
    ciclo = soglie["cicli"][nome]
    valore = float((serie.onde([quando]) @ ciclo["coefficienti"])[0])
    return valore, valore - serie.ESTREMO * ciclo["scarto_tipico"]


def un_passaggio(g, soglie, registro, celle, posto):
    """Dal numero scritto nel file ai gradi della cella, e poi alla mediana della laguna."""
    estate = registro[
        (registro.esito == "usato")
        & (registro.data_utc.dt.year == 2024)
        & registro.data_utc.dt.month.isin([7, 8])
    ]
    scelto = estate.loc[estate.incertezza_k.idxmin()]
    file = LAVORO / f"{scelto.scena}_02_T1.npz"
    d = np.load(file)
    numeri, maschera, incerti = (d[n][posto.pixel] for n in ("temperatura", "maschera", "incertezza"))
    gradi = numeri * 0.00341802 + 149 - 273.15
    riga, valori = serie.giudica(*serie.leggi(file, g), g, soglie)
    assert riga["esito"] == "usato"
    pubblicati = celle[scelto.scena]
    assert np.array_equal(valori, pubblicati, equal_nan=True), "il passaggio non torna con il NetCDF"
    arpa = next(p for p in leggi_json("acqua/acqua.json")["punti"] if p["codice"] == PUNTO)
    return {
        "scena": scelto.scena,
        "quando": f"{scelto.data_utc:%Y-%m-%d}",
        "ora": f"{scelto.data_utc:%H:%M}",
        "satellite": int(scelto.satellite),
        "numeri": numeri.astype(int).tolist(),
        "gradi": np.round(gradi, 2).tolist(),
        "maschera": np.unique(maschera).astype(int).tolist(),
        "dubbio": round(float(np.median(incerti)) / 100, 1),
        "cella": round(float(valori[posto.k]) / 100, 2),
        "laguna": round(serie.mediana(valori[g.zone["laguna"]]) / 100, 2),
        "mare": round(serie.mediana(valori[g.zone["mare"]]) / 100, 2),
        "celle_laguna": int(np.isfinite(valori[g.zone["laguna"]]).sum()),
        "vista": round(100 * float(riga["quota_laguna_visibile"])),
        "sonda": arpa["temperatura"][scelto.data_utc.month - 1],
    }


def scartato(g, soglie, registro):
    """L'unico passaggio tolto per nubi sottili: che cosa si aspettava il ciclo dell'anno e che cosa si e' letto."""
    riga = registro[registro.esito == "nubi sottili"].iloc[0]
    _, valori = serie.leggi(LAVORO / f"{riga.scena}_02_T1.npz", g)
    esito = {"quando": f"{riga.data_utc:%Y-%m-%d}", "vista": round(100 * float(riga.quota_laguna_visibile))}
    for nome in ("laguna", "mare"):
        solito, limite = atteso(soglie, nome, riga.data_utc)
        letto = serie.mediana(valori[g.zone[nome]]) / 100
        assert letto < limite
        esito[nome] = {"atteso": round(solito, 1), "limite": round(limite, 1), "letto": round(letto, 1)}
    return esito


def sulla_mappa(g, registro, celle, posto):
    """Come nasce un punto della mappa estiva: la differenza dalla laguna in ogni passaggio, poi la mediana e il suo intervallo."""
    estate = registro[(registro.esito == "usato") & registro.data_utc.dt.month.isin([7, 8])]
    scarti = []
    for scena in estate.scena:
        v = celle[scena]
        scarti.append((v[posto.k] - serie.mediana(v[g.zone["laguna"]])) / 100)
    scarti = np.sort([s for s in scarti if s == s])
    n = len(scarti)
    mezzo, largo = n / 2, 1.96 * np.sqrt(n) / 2
    basso, alto = int(np.rint(mezzo - largo)) - 1, min(int(np.rint(mezzo + largo)), n - 1)
    with rio.open(DATI / "geotiff" / "temperatura_estate_mattina.tif") as d:
        valore, dubbio = next(d.sample([(posto.x, posto.y)]))
        riferimento = float(d.tags()["riferimento"])
    return {
        "scarti": tondi(scarti),
        "mediana": round(float(np.median(scarti)), 2),
        "posti": [basso + 1, alto + 1],
        "intervallo": tondi([scarti[basso], scarti[alto]]),
        "riferimento": riferimento,
        "mappa": round(float(valore), 2),
        "dubbio": round(float(dubbio), 2),
    }


def anno(registro, g, celle):
    """Tutti i valori della laguna nel corso dell'anno, e la curva che dice che cosa e' normale."""
    usati = registro[registro.esito == "usato"]
    gradi = np.array([serie.mediana(celle[s][g.zone["laguna"]]) / 100 for s in usati.scena])
    coefficienti, *_ = np.linalg.lstsq(serie.onde(usati.data_utc), gradi, rcond=None)
    giorni = pd.date_range("2025-01-01", "2025-12-31", freq="5D")
    return {
        "giorni": usati.data_utc.dt.dayofyear.tolist(),
        "gradi": tondi(gradi, 1),
        "curva": [
            [int(q.dayofyear), round(float(v), 2)] for q, v in zip(giorni, serie.onde(giorni) @ coefficienti)
        ],
    }


def tendenza(t, valori, errori=None):
    dentro = {
        "giorni": (t.quando.dt.dayofyear - 1).tolist(),
        "anni": t.quando.dt.year.tolist(),
        "decenni": t.decenni.tolist(),
        "valori": valori.tolist(),
        "errori": errori,
    }
    fatto = subprocess.run(
        ["node", str(QUI / "metodi" / "tendenza.mjs")],
        input=json.dumps(dentro),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(fatto.stdout)


def dal_1984():
    """La serie lunga: un passaggio vecchio corretto passo per passo, e la tendenza con e senza correzioni."""
    vecchia, nuova = leggi_json("temperatura/storica.json"), leggi_json("temperatura/serie.json")
    tabella = pd.read_csv(DATI / "temperatura" / "temperatura_storica.csv", parse_dates=["data_utc"])
    celle = {s["id"]: s["celle"] for s in nuova["settori"]}
    peso = np.array([celle[z] for z in serie.DENTRO], float)
    ora = (tabella[[f"correzione_ora_{z}_c" for z in serie.DENTRO]] * peso / peso.sum()).sum(axis=1)
    grezzi = tabella.laguna_c - tabella.correzione_satellite_c - ora
    primo = tabella[(tabella.data_utc.dt.year == 1994) & tabella.data_utc.dt.month.isin([6, 7, 8])].index[0]
    r = tabella.loc[primo]
    esempio = {
        "quando": f"{r.data_utc:%Y-%m-%d}",
        "ora": f"{r.data_utc:%H:%M}",
        "archivio": round(float(grezzi[primo]), 1),
        "per_ora": round(float(ora[primo]), 1),
        "per_satellite": round(float(r.correzione_satellite_c), 1),
        "corretto": round(float(r.laguna_c), 1),
    }

    quanti = len(vecchia["quando"])
    t = pd.DataFrame({"quando": pd.to_datetime(vecchia["quando"] + nuova["quando"])})
    t["corretti"] = vecchia["valori"]["laguna"] + nuova["valori"]["laguna"]
    t["grezzi"] = grezzi.tolist() + nuova["valori"]["laguna"]
    t["gruppo"] = vecchia["gruppo"] + [None] * (len(t) - quanti)
    t = t.dropna(subset=["corretti"]).reset_index(drop=True)
    t["decenni"] = (t.quando - pd.Timestamp("2020-01-01")).dt.days / 3652.5
    w = 2 * np.pi * t.quando.dt.dayofyear / 365.25
    vecchi = t.gruppo.notna().to_numpy()
    errori = []
    for e in vecchia["taratura"]["errori"]:
        per_gruppo = np.array([e[int(k)] if k == k and k is not None else 0 for k in t.gruppo])
        errori.append(np.where(vecchi, per_gruppo + e[-2] * np.cos(w) + e[-1] * np.sin(w), 0).tolist())
    esito, spostati = {}, t.grezzi - t.corretti
    for nome, colonna, sbagli in (("corretta", "corretti", errori), ("grezza", "grezzi", None)):
        fatta = tendenza(t, t[colonna], sbagli)
        scarti = pd.Series(fatta.pop("scarti"))
        if nome == "corretta":
            della_curva = scarti
        else:  # rispetto alla stessa curva dei corretti: dal 2013 i punti coincidono
            scarti = della_curva + spostati
            fatta["zero"] += spostati.mean()
        per_anno = scarti.groupby(t.quando.dt.year).mean()
        esito[nome] = {k: round(v, 3) for k, v in fatta.items()} | {
            "anni": [[int(a), round(float(v), 2)] for a, v in per_anno.items()]
        }
    estivi = t[t.quando.dt.month.isin([6, 7, 8])]
    fatta = tendenza(estivi, estivi.corretti, [[e[i] for i in estivi.index] for e in errori])
    esito["estate"] = {k: round(fatta[k], 3) for k in ("stima", "basso", "alto")}
    return {"passaggi": len(t), "vecchi": quanti, "esempio": esempio, "tendenze": esito}


def contro_le_sonde():
    """Le coppie satellite e sonda: la media del mese contro la misura di quel mese, come in prepara_acqua.py."""
    coppie = []
    for p in leggi_json("acqua/acqua.json")["punti"]:
        satellite = pd.Series({pd.Timestamp(q): v for q, v in p["satellite"]})
        for mese, v in satellite.groupby(satellite.index.month).mean().items():
            coppie.append([p["temperatura"][mese - 1], round(float(v), 2)])
    return coppie


def main():
    USCITA.mkdir(exist_ok=True)
    g = serie.griglia()
    soglie = serie.leggi_soglie(g)
    registro, celle, _ = serie.pubblicata(g)
    arpa = next(p for p in leggi_json("acqua/acqua.json")["punti"] if p["codice"] == PUNTO)
    posto = Posto(g, arpa["lon"], arpa["lat"])
    mappe = {}
    for nome, file in MAPPE.items():
        with rio.open(DATI / "geotiff" / f"{file}.tif") as d:
            segni = d.tags()
        mappe[nome] = {
            "passaggi": int(segni["passaggi"]),
            "riferimento": float(segni["riferimento"]),
            "zone": json.loads(segni["zone"]),
        }
    usati = registro[registro.esito == "usato"]
    contenuto = {
        "al": f"{registro.data_utc.max():%Y-%m-%d}",
        "dal": f"{registro.data_utc.min():%Y-%m-%d}",
        "passaggi": len(registro),
        "esiti": registro.esito.value_counts().to_dict(),
        "ultimo": f"{usati.data_utc.max():%Y-%m-%d}",
        "punto": {"nome": PUNTO, "lon": arpa["lon"], "lat": arpa["lat"]},
        "passaggio": un_passaggio(g, soglie, registro, celle, posto),
        "scartato": scartato(g, soglie, registro),
        "mappa": sulla_mappa(g, registro, celle, posto),
        "mappe": mappe,
        "anno": anno(registro, g, celle),
        "lunga": dal_1984(),
        "sonde": contro_le_sonde(),
        "estremo": serie.ESTREMO,
    }
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    (USCITA / "temperatura.json").write_text(testo, encoding="utf-8")
    corto = {k: v for k, v in contenuto.items() if k not in ("anno", "sonde", "mappe")}
    corto["mappa"] = {k: v for k, v in corto["mappa"].items() if k != "scarti"}
    for nome in ("corretta", "grezza"):
        corto["lunga"]["tendenze"][nome] = {
            k: v for k, v in corto["lunga"]["tendenze"][nome].items() if k != "anni"
        }
    print(json.dumps(corto, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
