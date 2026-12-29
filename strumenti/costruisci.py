"""Assembla Open Stagnone: disegna le mappe a colori e scrive i cataloghi che il sito legge.

    dati/strati.json         strati.toml, le mappe a colori e i dati aggiunti con aggiungi_misure.py
    dati/percorsi.json       percorsi.toml
    dati/toponimi.geojson    toponimi.csv

Si rilancia ogni volta che cambia un dato o un testo. Poi vanno lanciati miniature.py e controlla.py.
"""

import csv
import json
import tomllib
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio as rio

import prepara_burrasche
import raster_web
from prepara_temperatura import onde

QUI = Path(__file__).resolve().parent
SITO = QUI.parent
DATI = SITO / "dati"
CONTRIBUTI = SITO / "contributi"
LOCALI = DATI / "da_autorizzare"  # strati in preparazione: si vedono solo in locale e sono esclusi da git
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
FORMATI = {".geojson": "GeoJSON", ".tif": "GeoTIFF", ".csv": "CSV", ".json": "JSON", ".nc": "NetCDF"}


def leggi(percorso):
    return json.loads(percorso.read_text(encoding="utf-8"))


def scrivi(percorso, contenuto):
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    percorso.write_text(testo, encoding="utf-8")


def disegna(strato):
    """Trasforma un GeoTIFF nell'immagine colorata e nella griglia di valori che il sito sa leggere."""
    mappa = strato.pop("mappa")
    with rio.open(DATI / "geotiff" / f"{mappa['sorgente']}.tif") as d:
        valori = d.read(1).astype(float)
        valori[valori == d.nodata] = np.nan
        griglia, etichette = d.transform, {"passaggi": d.tags().get("passaggi", "")}
    fatto = raster_web.esporta(
        mappa["sorgente"],
        valori,
        griglia.c,
        griglia.f,
        griglia.a,
        mappa["colori"],
        mappa["minimo"],
        mappa["massimo"],
        ingrandisci=3,
        descr=strato["testo"],
        sfuma=mappa.get("sfuma", 0),
        etichette=etichette,
    )
    strato["legenda"]["colori"] = fatto.pop("colori")
    strato["legenda"]["intervallo"] = [mappa["minimo"], mappa["massimo"]]
    strato.update(fatto)


def giorno(testo):
    """2019-12-22 diventa 22 dicembre 2019."""
    anno, mese, numero = testo.split("-")
    return f"{int(numero)} {MESI[int(mese) - 1]} {anno}"


def burrasche(modello):
    """Uno strato per ogni giorno di burrasche.csv: quello che hanno in comune e' scritto una volta sola in strati.toml."""
    del modello["modello"]
    for g in prepara_burrasche.giorni():
        quando = giorno(g["giorno"])
        yield modello | {
            "id": f"burrasca_{g['id']}",
            "voce": g["voce"],
            "titolo": f"{g['titolo']}, {quando}",
            "breve": g["breve"],
            "testo": g["testo"],
            "immagine": quando,
            "credito": f"Copernicus Sentinel-2, {quando[-4:]}",
            "fonte": f"Contiene dati Copernicus Sentinel modificati, {quando[-4:]}. Immagine {g['scena']}. "
            "Elaborazione Open Stagnone",
            "periodo": f"{quando[0].upper()}{quando[1:]}, verso le 11 del mattino",
            "file": f"dati/burrasche/{g['id']}.webp",
            "angoli": prepara_burrasche.angoli(),
        }


def descrivi_file(strato):
    """Formato e peso del file scaricabile, per la pagina Dati."""
    if strato.get("scarica"):
        f = SITO / strato["scarica"]
        strato["formato"] = FORMATI.get(f.suffix, f.suffix[1:].upper())
        strato["peso"] = f.stat().st_size


def aggiorna_locali():
    """Mette nel catalogo locale le misure ricevute ma non ancora pubblicabili (vedi aggiungi_misure.py)."""
    ricevute = LOCALI / "strati_aggiunti.json"
    if not ricevute.exists():
        return
    nuovi = leggi(ricevute)
    for k, strato in enumerate(nuovi):
        strato.setdefault("scarica", None)
        strato["pos"] = 5000 + k
    registro = LOCALI / "strati.json"
    locale = leggi(registro) if registro.exists() else {"strati": []}
    sostituiti = {s["id"] for s in nuovi}
    locale["strati"] = [s for s in locale["strati"] if s["id"] not in sostituiti] + nuovi
    scrivi(registro, locale)


def toponimi():
    """I nomi sulla mappa: tipo, posizione e zoom fra cui compaiono. Con "strato" il nome sparisce se quello e' acceso."""
    elementi = []
    with open(QUI / "toponimi.csv", encoding="utf-8") as f:
        for riga in csv.DictReader(f):
            elementi.append(
                {
                    "type": "Feature",
                    "properties": {
                        "nome": riga["nome"],
                        "tipo": riga["tipo"],
                        "da": float(riga["da"]),
                        "a": float(riga["a"]),
                        **({"strato": riga["strato"]} if riga["strato"] else {}),
                    },
                    "geometry": {"type": "Point", "coordinates": [float(riga["lon"]), float(riga["lat"])]},
                }
            )
    scrivi(DATI / "toponimi.geojson", {"type": "FeatureCollection", "features": elementi})
    return len(elementi)


def valori_giornata():
    """Quanto tre luoghi si scostano dal resto della laguna, mattina, pomeriggio e notte: mediana entro il raggio."""
    luoghi = (
        ("Dietro la Bocca Nord", 277200, 4197900, 250),
        ("Atolli", 276500, 4194150, 350),
        ("Bocca Sud", 276300, 4190500, 600),
    )
    momenti = ("landsat", "ecostress_pomeriggio", "ecostress_notte")
    righe = [[nome] for nome, *_ in luoghi]
    for momento in momenti:
        with rio.open(DATI / "geotiff" / f"temperatura_{momento}_scarto.tif") as d:
            valori = d.read(1).astype(float)
            valori[valori == d.nodata] = np.nan
            y, x = np.indices(valori.shape)
            est, nord = d.transform.c + d.transform.a * (x + 0.5), d.transform.f + d.transform.e * (y + 0.5)
        for riga, (_, e, n, raggio) in zip(righe, luoghi):
            riga.append(round(float(np.nanmedian(valori[np.hypot(est - e, nord - n) < raggio])), 2))
    return righe


def valori_ettari(strati):
    """Superficie di ogni classe della carta degli habitat, dalla piu' grande."""
    habitat = next(s for s in strati if s["id"] == "habitat")
    g = gpd.read_file(DATI / "habitat.geojson").to_crs(32633)
    ettari = (g.area.groupby(g.nome).sum() / 1e4).sort_values(ascending=False)
    colori = {nome: colore for colore, nome in habitat["legenda"]["voci"]}
    return [[nome, round(float(v)), colori[nome]] for nome, v in ettari.items()]


def numeri():
    """I numeri che i testi citano fra doppie parentesi angolari, contati sui dati: cosi' non invecchiano."""
    serie = leggi(DATI / "temperatura" / "serie.json")
    specie = [s["gruppo"] for s in leggi(DATI / "specie.json")]
    celle = [c["properties"] for c in leggi(DATI / "specie_celle.geojson")["features"]]
    uccelli = specie.count("Uccelli acquatici")

    def passaggi(nome):
        with rio.open(DATI / "geotiff" / f"temperatura_{nome}_scarto.tif") as d:
            return d.tags()["passaggi"]

    def ultimo_anno(*mesi):
        return max(int(g[:4]) for g in serie["quando"] if int(g[5:7]) in mesi)

    def righe(nome):
        with open(DATI / nome, encoding="utf-8") as f:
            return len(list(csv.DictReader(f)))

    laser, mappa = (leggi(DATI / "profondita" / f"{nome}.json") for nome in ("profili", "mappa"))
    laguna = mappa["bacini"][0]
    riva = leggi(DATI / "riva" / "riva.json")
    foto = {f["anno"]: round(f["differenza_m"]) for f in riva["controlli"]["foto"]}
    costa = leggi(DATI / "riva" / "costa.json")["riassunto"]
    acqua = leggi(DATI / "acqua" / "acqua.json")
    sale = {p["codice"]: p["sale"] for p in acqua["punti"]}
    virgola = lambda v: f"{v:.1f}".replace(".", ",").replace("-", "−")
    modello = leggi(DATI / "correnti" / "ricambio.json")
    atolli = next(z for z in modello["zone"] if z["id"] == "atolli")
    estate = lambda campo: round(sum(atolli[campo][6:8]) / 2)  # luglio e agosto
    opere = {f"meno_{o['id']}": round(abs(o["giorni"])) for o in modello["opere"]}
    storica, lunga = leggi(DATI / "temperatura" / "storica.json"), serie_lunga()
    salita = lambda t: np.polyfit(t.decenni, t.scarto, 1)[0]  # gradi ogni dieci anni
    caldo = lambda t: virgola(salita(t))
    mare, fuori = [salita(serie_lunga(s)) for s in ("mare_nord", "mare", "mare_sud", "largo")], valori_fuori()
    return {
        **opere,
        "storici": len(storica["quando"]),
        "storici_registrati": righe("temperatura/passaggi_storici.csv"),
        "storici_primo": giorno(storica["quando"][0]),
        "storici_ultimo": giorno(storica["quando"][-1]),
        "lunga": len(lunga),
        "caldo_anno": caldo(lunga),
        "caldo_mare_dal": virgola(min(mare)),
        "caldo_mare_al": virgola(max(mare)),
        "nord_estate": virgola(max(fuori["nord"][4:8])),
        "sud_agosto": virgola(abs(fuori["sud"][7])),
        "caldo_estate": caldo(lunga[lunga.quando.dt.month.isin([7, 8])]),
        "ricambio_giorni": estate("giorni"),
        "ricambio_basso": estate("giorni_basso"),
        "ricambio_alto": estate("giorni_alto"),
        "ricambio_ipotesi": modello["ipotesi"],
        "livelli_cm": virgola(modello["verifica"]["livelli"]["verifica"]),
        "sale_errore": virgola(modello["verifica"]["sale"]["errore"]),
        "sonde_punti": len(sale),
        "sonde_anno": acqua["anno"],
        "sonde_medio": virgola(acqua["confronti"]["medio"]),
        "sonde_tipico": virgola(acqua["confronti"]["tipico"]),
        "sale_gennaio": round(sale["SM05"][0]),
        "sale_luglio": round(sale["SM05"][6]),
        "sale_bocca": round(sale["SM01"][6]),
        "punta_estati": len(riva["estati"]),
        "punta_metri": riva["fasi"]["ora"]["metri"],
        "punta_dal": riva["fasi"]["ora"]["da"],
        "punta_al": riva["fasi"]["ora"]["a"],
        "punta_rotta_dal": riva["interrotta"][0],
        "punta_rotta_al": riva["interrotta"][1],
        "punta_svolta": riva["passi"][0]["a"],
        "punta_prima": round(riva["passi"][0]["velocita"][0]),
        "punta_poi": round(riva["passi"][1]["velocita"][0]),
        "punta_fini": riva["controlli"]["due_metri"]["date"],
        "punta_fini_dal": riva["controlli"]["due_metri"]["dal"],
        "punta_fini_al": riva["controlli"]["due_metri"]["al"],
        "punta_fini_m": riva["controlli"]["due_metri"]["tipica"],
        "punta_foto_2005": foto[2005],
        "punta_foto_2008": foto[2008],
        "costa_ettari": costa["ettari"][0],
        "costa_fino": costa["avanza_fino_a_m"],
        "costa_foto_m": costa["controlli"]["foto_m"],
        "costa_roccia_m": costa["controlli"]["roccia_m"],
        "cordone_anni": costa["cordone"]["massimo"] - 1984,
        "cordone_sparito": costa["cordone"]["sparito"],
        "cordone_tornato": costa["cordone"]["tornato"],
        "mappa_giorni": mappa["giorni"],
        "mappa_dal": mappa["primo"][:4],
        "mappa_al": mappa["ultimo"][:4],
        "mappa_cm": mappa["errore"]["medio_cm"],
        "mappa_fonda_cm": mappa["fasce"][-1][2],
        "mappa_media": f"{laguna['media']:.1f}".replace(".", ","),
        "mappa_volume": f"{laguna['volume']:.1f}".replace(".", ","),
        "laser_tratti": f"{laser['tratti']:,}".replace(",", "."),
        "laser_date": laser["date"],
        "laser_primo": giorno(laser["primo"]),
        "laser_ultimo": giorno(laser["ultimo"]),
        "laser_cm": laser["ripetute"]["mediana_cm"],
        "registrati": righe("temperatura/passaggi.csv"),
        "passaggi": len(serie["quando"]),
        "primo": giorno(serie["quando"][0]),
        "ultimo": giorno(serie["quando"][-1]),
        "anno": serie["quando"][-1][:4],
        "anno_estate": ultimo_anno(7, 8),
        "anno_inverno": ultimo_anno(12, 1, 2),
        "estate": passaggi("landsat"),
        "inverno": passaggi("landsat_inverno"),
        "mare_estate_n": passaggi("mare_estate"),
        "mare_inverno_n": passaggi("mare_inverno"),
        "pomeriggio": passaggi("ecostress_pomeriggio"),
        "notte": passaggi("ecostress_notte"),
        "specie": len(specie),
        "sommerse": len(specie) - uccelli,
        "uccelli": uccelli,
        "raccolte": righe("fonti_specie.csv"),
        "quadrati": len(celle),
        "vuoti": sum(c["sommerse"] == 0 for c in celle),  # possono avere uccelli
        "deserti": sum(c["sommerse"] + c["uccelli"] == 0 for c in celle),
    }


def leggi_testi(nome):
    """Un file .toml con i numeri al loro posto."""
    testo = (QUI / nome).read_text(encoding="utf-8")
    for chiave, valore in numeri().items():
        testo = testo.replace(f"<<{chiave}>>", str(valore))
    if "<<" in testo:
        raise SystemExit(f"{nome}: numero sconosciuto {testo[testo.index('<<'):][:30]}")
    return tomllib.loads(testo)


def valori_annata():
    """Temperatura mediana della laguna e del mare, mese per mese, dalla serie Landsat."""
    serie = pd.read_csv(DATI / "temperatura" / "temperatura_settori.csv", parse_dates=["data_utc"])
    mesi = serie.groupby(serie.data_utc.dt.month)[["laguna_c", "mare_c"]].median().round(1)
    return {"laguna": mesi.laguna_c.tolist(), "mare": mesi.mare_c.tolist()}


def serie_lunga(settore="laguna"):
    """La temperatura di un settore dal 1984, tutti i satelliti insieme: di quanto ogni passaggio si scosta dal valore
    tipico di quei giorni. Lo stesso conto della sezione Analisi."""
    vecchia, nuova = (leggi(DATI / "temperatura" / f"{nome}.json") for nome in ("storica", "serie"))
    t = pd.DataFrame(
        {
            "quando": pd.to_datetime(vecchia["quando"] + nuova["quando"]),
            "gradi": vecchia["valori"][settore] + nuova["valori"][settore],
        }
    ).dropna()
    ciclo, *_ = np.linalg.lstsq(onde(t.quando), t.gradi, rcond=None)
    t["scarto"] = t.gradi - onde(t.quando) @ ciclo
    t["decenni"] = (t.quando - pd.Timestamp("2020-01-01")).dt.days / 3652.5
    return t


def valori_fuori():
    """Il mare a nord e quello a sud rispetto al largo, mese per mese dal 1984: mediana delle differenze nello stesso
    passaggio."""
    tabelle = [DATI / "temperatura" / f"{nome}.csv" for nome in ("temperatura_storica", "temperatura_settori")]
    t = pd.concat([pd.read_csv(f, parse_dates=["data_utc"]) for f in tabelle])
    mesi = t[["mare_nord_c", "mare_sud_c"]].sub(t.largo_c, axis=0).groupby(t.data_utc.dt.month).median().round(1)
    return {"nord": mesi.mare_nord_c.tolist(), "sud": mesi.mare_sud_c.tolist()}


def valori_decenni():
    """Lo scarto mediano di ogni anno e la retta della tendenza, al primo e all'ultimo anno."""
    t = serie_lunga()
    anni = t.scarto.groupby(t.quando.dt.year).median().round(2)
    pendenza, zero = np.polyfit(t.decenni, t.scarto, 1)
    capi = [round(float(zero + pendenza * (a + 0.5 - 2020) / 10), 2) for a in (anni.index[0], anni.index[-1])]
    return {"anni": [[int(a), float(v)] for a, v in anni.items()], "retta": capi}


def valori_scalino():
    """Il fondo attraverso la barriera di Posidonia, dal laser: mediana e fascia ogni 50 metri, tutte le date insieme."""
    t = pd.read_csv(DATI / "profondita" / "profondita_laser.csv")
    t = t[t.lon.between(12.4466, 12.4648) & t.dalla_barriera_m.between(-1000, 999)]
    g = t.groupby(t.dalla_barriera_m // 50 * 50 + 25).profondita_m
    righe = g.agg(["size", "median", lambda v: v.quantile(0.1), lambda v: v.quantile(0.9)])
    return {
        "date": int(t.data.nunique()),
        "righe": [
            [int(m), *(round(float(v), 2) for v in r[1:])]
            for m, r in zip(righe.index, righe.to_numpy())
            if r[0] >= 4
        ],
    }


def valori_lingua():
    """Posizione e larghezza di Punta d'Alga ogni estate; mancano quelle in cui era interrotta."""
    riva = leggi(DATI / "riva" / "riva.json")
    return {
        "interrotta": riva["interrotta"],
        "estati": [[anno, dove, larga] for anno, *_, dove, larga in riva["estati"] if dove is not None],
    }


def valori_sale():
    """La salinita' in mezzo agli atolli, mese per mese: oggi e vent'anni prima, nello stesso punto."""
    acqua = leggi(DATI / "acqua" / "acqua.json")
    atolli = next(p for p in acqua["punti"] if p["codice"] == "SM05")
    dal, al = acqua["prima"]["dal"][:4], acqua["prima"]["al"][:4]
    return {
        "oggi": atolli["sale"],
        "prima": acqua["prima"]["punti"][atolli["prima"]]["sale"],
        "mare": acqua["mare"],
        "anni": [f"{dal}–{al}", str(acqua["anno"])],
    }


def valori_sale_punti():
    """La salinita' nei sei punti, da nord a sud, a gennaio, luglio e ottobre."""
    punti = leggi(DATI / "acqua" / "acqua.json")["punti"]
    return [[p["nome"], *(p["sale"][mese - 1] for mese in (1, 7, 10))] for p in punti]


def valori_gruppi():
    """Quante specie d'acqua per gruppo, dal piu' numeroso."""
    gruppi = pd.Series([s["gruppo"] for s in leggi(DATI / "specie.json")]).value_counts()
    return [[nome, int(quante)] for nome, quante in gruppi.items()]


def percorsi(strati):
    voci = leggi_testi("percorsi.toml")["percorso"]
    noti = {s["id"] for s in strati}
    for percorso in voci:
        for tappa in percorso["tappa"]:
            ignoti = set(tappa.get("strati", [])) - noti
            if ignoti:
                raise SystemExit(f"percorsi.toml, {percorso['id']}: strati inesistenti {sorted(ignoti)}")
            figura = tappa.get("figura", {})
            if figura.get("tipo") == "giornata":
                figura["valori"] = valori_giornata()
            if figura.get("tipo") == "ettari":
                figura["valori"] = valori_ettari(strati)
            if figura.get("tipo") == "annata":
                figura["valori"] = valori_annata()
            if figura.get("tipo") == "fuori":
                figura["valori"] = valori_fuori()
            if figura.get("tipo") == "decenni":
                figura["valori"] = valori_decenni()
            if figura.get("tipo") == "scalino":
                figura["valori"] = valori_scalino()
            if figura.get("tipo") == "lingua":
                figura["valori"] = valori_lingua()
            if figura.get("tipo") == "cordone":
                costa = leggi(DATI / "riva" / "costa.json")
                figura["valori"] = {"dal": costa["estati"][0][0], **costa["riassunto"]["ettari_per_anno"]}
            if figura.get("tipo") == "sale":
                figura["valori"] = valori_sale()
            if figura.get("tipo") == "salepunti":
                figura["valori"] = valori_sale_punti()
            if figura.get("tipo") == "gruppi":
                figura["valori"] = valori_gruppi()
        percorso["tappe"] = percorso.pop("tappa")
    scrivi(DATI / "percorsi.json", voci)
    return len(voci)


def main():
    catalogo = leggi_testi("strati.toml")
    catalogo["centro"] = list(raster_web.CENTRO)
    catalogo["famiglie"] = catalogo.pop("famiglia", [])
    catalogo["tabelle"] = catalogo.pop("tabella", [])
    for tabella in catalogo["tabelle"]:
        descrivi_file(tabella)
    strati = [
        x for s in catalogo.pop("strato") for x in (burrasche(s) if s.get("modello") == "burrasche" else [s])
    ]
    for strato in strati:
        if "mappa" in strato:
            disegna(strato)
    aggiunti = CONTRIBUTI / "strati_aggiunti.json"  # misure inserite con aggiungi_misure.py --pubblico
    if aggiunti.exists():
        strati += leggi(aggiunti)
    for k, strato in enumerate(strati):
        strato.setdefault("scarica", None)
        strato["pubblico"] = True
        strato["pos"] = 10 * k
        descrivi_file(strato)
    catalogo["strati"] = strati
    catalogo["correnti"] = leggi(DATI / "correnti" / "giorni.json")
    scrivi(DATI / "strati.json", catalogo)
    aggiorna_locali()

    peso = sum(f.stat().st_size for f in DATI.rglob("*") if f.is_file() and LOCALI not in f.parents)
    print(len(strati), "strati:", ", ".join(s["id"] for s in strati))
    print(toponimi(), "nomi di luoghi,", percorsi(strati), "percorsi")
    print(f"Peso dei dati pubblici: {peso / 1e6:.1f} MB. Ora lancia miniature.py e controlla.py.")


if __name__ == "__main__":
    main()
