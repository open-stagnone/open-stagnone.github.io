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
from rasterio.features import geometry_mask

import prepara_burrasche
import raster_web
from prepara_temperatura import FUORI, onde

QUI = Path(__file__).resolve().parent
SITO = QUI.parent
DATI = SITO / "dati"
CONTRIBUTI = SITO / "contributi"
LOCALI = DATI / "da_autorizzare"  # strati in preparazione: si vedono solo in locale e sono esclusi da git
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
CASA = "https://open-stagnone.github.io/"
FORMATI = {".geojson": "GeoJSON", ".tif": "GeoTIFF", ".csv": "CSV", ".json": "JSON", ".nc": "NetCDF"}


def leggi(percorso):
    return json.loads(percorso.read_text(encoding="utf-8"))


def scrivi(percorso, contenuto):
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    percorso.write_text(testo, encoding="utf-8")


def disegna(strato, daltonici):
    """Trasforma un GeoTIFF nell'immagine colorata e nella griglia di valori che il sito sa leggere."""
    mappa = strato.pop("mappa")
    with rio.open(DATI / "geotiff" / f"{mappa['sorgente']}.tif") as d:
        bande = [np.where(b == d.nodata, np.nan, b).astype(float) for b in d.read()]
        etichette = {k: v for k, v in d.tags().items() if k in ("passaggi", "zone", "riferimento")}
        griglia = d.transform
        dubbio = {"incertezza": bande[1], "descr_incertezza": d.descriptions[1]} if len(bande) > 1 else {}
    legenda, estremi = strato["legenda"], [mappa["minimo"], mappa["massimo"]]
    if mappa.get(
        "attorno"
    ):  # i colori si contano dalla temperatura tipica della laguna, i numeri della scala sono gradi
        centro = float(etichette["riferimento"])
        estremi = [round(centro + v, 2) for v in estremi]
        interi = range(int(np.ceil(estremi[0])), int(np.floor(estremi[1])) + 1)
        gradi = [g for g in interi if g % 2 == interi[-1] % 2]
        legenda["tacche"] = [[g, f"{g} °C" if g == gradi[-1] else str(g)] for g in gradi]
        legenda["riferimento"] = centro
    fatto = raster_web.esporta(
        mappa["sorgente"],
        bande[0],
        griglia.c,
        griglia.f,
        griglia.a,
        mappa["colori"],
        *estremi,
        ingrandisci=mappa.get("ingrandisci", 3),
        descr=f"{strato['titolo']}. {strato['variabile']}",
        sfuma=mappa.get("sfuma", 0),
        etichette=etichette,
        soglie=mappa.get("soglie"),
        altri=(
            [daltonici.get(c, c) for c in mappa["colori"]]
            if daltonici.keys() & set(mappa["colori"])
            else None
        ),
        **dubbio,
    )
    legenda["colori"], legenda["intervallo"] = fatto.pop("colori"), estremi
    if "soglie" in mappa:
        legenda["soglie"] = mappa["soglie"]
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
            "titolo": g["titolo"],
            "breve": g["breve"],
            "testo": g["testo"],
            "immagine": quando,
            "credito": f"Copernicus Sentinel-2, {quando[-4:]}",
            "fonte": f"Contiene dati Copernicus Sentinel modificati, {quando[-4:]}. Immagine {g['scena']} e la tessera 33STC dello stesso passaggio. "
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


def catalogo_csv(catalogo):
    """Una riga per ogni file da scaricare, con la scheda breve: per chi vuole scegliere senza aprire il sito."""
    campi = "titolo gruppo variabile dato periodo campione risoluzione incertezza verifica stato formato peso".split()
    gruppi = {g["id"]: g["titolo"] for g in catalogo["gruppi"]}
    with open(DATI / "catalogo.csv", "w", encoding="utf-8", newline="") as f:
        scrittore = csv.writer(f, lineterminator="\n")
        scrittore.writerow(["id", *campi[:-1], "byte", "indirizzo", "fonte", "licenza"])
        for s in [*catalogo["strati"], *catalogo["tabelle"]]:
            if s.get("scarica"):
                valori = [gruppi[s["gruppo"]] if c == "gruppo" else s.get(c, "") for c in campi]
                scrittore.writerow([s["id"], *valori, CASA + s["scarica"], s["fonte"], s["licenza"]])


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


def zone(momento):
    """Quanto ogni zona si scosta dalla mediana della laguna, con l'intervallo al 95%: lo calcola mappe_termiche.py."""
    with rio.open(DATI / "geotiff" / f"temperatura_{momento}.tif") as d:
        return json.loads(d.tags()["zone"])


def valori_giornata():
    """Tre luoghi della laguna, mattina, pomeriggio e notte: scarto dalla mediana, minimo e massimo dell'intervallo."""
    momenti = [zone(m) for m in ("estate_mattina", "estate_pomeriggio", "estate_notte")]
    luoghi = {"Dietro la Bocca Nord": "bocca_nord", "Atolli": "atolli", "Bocca Sud": "bocca_sud"}
    return [[nome, *(m[chiave] for m in momenti)] for nome, chiave in luoghi.items()]


def valori_ettari(strati):
    """Superficie di ogni classe della carta degli habitat, dalla piu' grande."""
    habitat = next(s for s in strati if s["id"] == "habitat")
    g = gpd.read_file(DATI / "habitat.geojson").to_crs(32633)
    ettari = (g.area.groupby(g.nome).sum() / 1e4).sort_values(ascending=False)
    colori = {nome: colore for colore, nome in habitat["legenda"]["voci"]}
    return [[nome, round(float(v)), colori[nome]] for nome, v in ettari.items()]


def dubbio(nome):
    """L'incertezza tipica di una mappa di temperatura in laguna: la mediana della seconda banda."""
    laguna = (
        gpd.read_file(DATI / "temperatura" / "settori.geojson")
        .to_crs(32633)
        .set_index("id")
        .geometry["laguna"]
    )
    with rio.open(DATI / "geotiff" / f"temperatura_{nome}.tif") as d:
        valori = d.read(2, masked=True).filled(np.nan)
        dentro = geometry_mask([laguna], d.shape, d.transform, invert=True)
    return float(np.nanmedian(valori[dentro]))


def etichetta(nome, quale):
    with rio.open(DATI / "geotiff" / f"temperatura_{nome}.tif") as d:
        return d.tags()[quale]


def posidonia_in_laguna():
    """Chilometri quadrati di Posidonia nella laguna secondo le due carte pubbliche."""
    laguna = (
        gpd.read_file(DATI / "temperatura" / "settori.geojson")
        .to_crs(32633)
        .set_index("id")
        .geometry["laguna"]
    )
    regione, ispra = (
        gpd.read_file(DATI / f"{nome}.geojson").to_crs(32633) for nome in ("habitat", "praterie")
    )
    return [
        g.geometry.intersection(laguna).area.sum() / 1e6
        for g in (regione[regione.classe == "posidonia"], ispra)
    ]


def numeri_schede():
    """Incertezze e verifiche delle schede: ogni valore viene dai file, nessuno e' scritto a mano."""
    segno = lambda v, k=1: f"{v:+.{k}f}".replace(".", ",").replace("-", "−")
    virgola = lambda v, k=1: f"{abs(v):.{k}f}".replace(".", ",")
    giorno_, sera, notte, inverno = (
        zone(m) for m in ("estate_mattina", "estate_pomeriggio", "estate_notte", "inverno_mattina")
    )
    mappa, laser = (leggi(DATI / "profondita" / f"{nome}.json") for nome in ("mappa", "profili"))
    misure = pd.read_csv(DATI / "profondita" / "profondita_laser.csv").profondita_m
    scarti = (pd.Series(mappa["stime"], dtype=float) - misure).dropna()
    modello = leggi(DATI / "correnti" / "ricambio.json")["verifica"]
    costa, fini = (
        leggi(DATI / "riva" / "costa.json"),
        leggi(DATI / "riva" / "riva.json")["controlli"]["due_metri"],
    )
    regione, ispra = posidonia_in_laguna()
    fuori, largo, echi = (
        leggi(DATI / "profondita" / f"{nome}.json") for nome in ("mare", "largo", "laser_fuori")
    )
    migliaia = lambda v: f"{v:,}".replace(",", ".")
    return {
        "largo_giorni": largo["giorni"],
        "largo_dal": largo["primo"][:4],
        "largo_al": largo["ultimo"][:4],
        "largo_km2": largo["km2"],
        "largo_fino": virgola(largo["fino_a_20"]),
        "largo_oltre": virgola(largo["da_20_a_25"]),
        "largo_r": virgola(largo["r"], 2),
        "largo_quadrati": migliaia(largo["quadrati"]),
        "largo_laser": migliaia(largo["laser"]["tratti"]),
        "largo_date": largo["laser"]["date"],
        "largo_laser_cm": largo["laser"]["medio_cm"],
        "largo_scarto": f"{largo['laser']['scarto_cm']:+d}".replace("-", "−"),
        "fuori_giorni": fuori["giorni"],
        "fuori_dal": fuori["primo"][:4],
        "fuori_al": fuori["ultimo"][:4],
        "fuori_massima": round(fuori["massima"]),
        "fuori_km2": virgola(fuori["km2"]),
        "fuori_cm": fuori["errore"]["medio_cm"],
        "fuori_rmse": fuori["errore"]["rmse_cm"],
        "fuori_r": virgola(fuori["errore"]["r"], 2),
        "fuori_scarto": f"{fuori['errore']['scarto_cm']:+d}".replace("-", "−").replace("+0", "0"),
        "fuori_tratti": migliaia(fuori["errore"]["tratti"]),
        "fuori_passaggi_cm": fuori["passaggio_escluso"]["medio_cm"],
        "fuori_laser_cm": fuori["laser"]["ripetute_cm"],
        "fuori_laser_primo": giorno(fuori["laser"]["primo"]),
        "fuori_laser_ultimo": giorno(fuori["laser"]["ultimo"]),
        "fuori_date": fuori["laser"]["date"],
        "echi_tratti": migliaia(echi["tratti"]),
        "echi_date": echi["date"],
        "echi_dal": giorno(echi["primo"]),
        "echi_al": giorno(echi["ultimo"]),
        "echi_cm": echi["ripetute_cm"],
        "echi_falsi": echi["falsi"],
        "echi_massima": round(echi["massima"]),
        "echi_passaggi": echi["passaggi"],
        "echi_passaggi_dal": giorno(echi["passaggio_primo"]),
        "echi_passaggi_al": giorno(echi["passaggio_ultimo"]),
        "estate_pm": virgola(dubbio("estate_mattina")),
        "pomeriggio_pm": virgola(dubbio("estate_pomeriggio")),
        "notte_pm": virgola(dubbio("estate_notte")),
        "inverno_pm": virgola(dubbio("inverno_mattina")),
        **{
            f"calore_{ora}_rif": virgola(float(etichetta(nome, "riferimento"))) + " °C"
            for ora, nome in (
                ("mattina", "estate_mattina"),
                ("pomeriggio", "estate_pomeriggio"),
                ("notte", "estate_notte"),
                ("inverno", "inverno_mattina"),
            )
        },
        "mare_mattina": virgola(giorno_["lingua"][0]),
        "egadi_mattina": virgola(giorno_["egadi"][0]),
        "egadi_notte": virgola(notte["egadi"][0]),
        "egadi_inverno": virgola(inverno["egadi"][0]),
        "mare_notte": virgola(notte["lingua"][0]),
        "nord_mattina": virgola(giorno_["bocca_nord"][0]),
        "soglia_mattina": virgola(giorno_["settore_soglia"][0]),
        "sud_mattina": virgola(giorno_["settore_sud"][0]),
        "nord_pomeriggio": virgola(sera["bocca_nord"][0]),
        "nord_pomeriggio_dal": virgola(sera["bocca_nord"][1]),
        "nord_pomeriggio_al": virgola(sera["bocca_nord"][2]),
        "sud_pomeriggio": virgola(sera["settore_sud"][0]),
        "soglia_pomeriggio": virgola(sera["settore_soglia"][0]),
        "soglia_notte": segno(notte["settore_soglia"][0]),
        "soglia_notte_dal": segno(notte["settore_soglia"][1]),
        "soglia_notte_al": segno(notte["settore_soglia"][2]),
        "soglia_inverno": virgola(inverno["settore_soglia"][0]),
        "nord_notte": segno(notte["bocca_nord"][0]),
        "nord_notte_dal": segno(notte["bocca_nord"][1]),
        "nord_notte_al": segno(notte["bocca_nord"][2]),
        "sud_inverno": virgola(inverno["settore_sud"][0]),
        "atolli_inverno": virgola(inverno["atolli"][0]),
        "mare_inverno_caldo": virgola(inverno["lingua"][0]),
        "sonde_coppie": leggi(DATI / "acqua" / "acqua.json")["confronti"]["coppie"],
        "modello_misure": modello["sale"]["misure"],
        "sale_scarto": segno(modello["sale"]["scarto"]),
        "sale_r": virgola(modello["sale"]["correlazione"], 2),
        "sale_cieco": virgola(modello["sale"]["mai_visti"]),
        "calore_scarto": virgola(modello["temperatura"]["scarto"]),
        "calore_errore": virgola(modello["temperatura"]["errore"]),
        "galleggianti": modello["galleggianti"]["quanti"],
        "galleggianti_m": modello["galleggianti"]["mediana"],
        "galleggianti_vento_m": modello["galleggianti"]["solo_vento"],
        "mappa_tratti": migliaia(len(scarti)),
        "mappa_scarto": segno(scarti.mean() * 100, 0),
        "mappa_rmse": round(float(np.sqrt((scarti**2).mean())) * 100),
        "mappa_r": virgola(mappa["errore"]["r"], 2),
        "laser_confronti": migliaia(laser["ripetute"]["confronti"]),
        "laser_p90": laser["ripetute"]["p90_cm"],
        "punta_fini_max": fini["massima"],
        "costa_foto_n": sum(t[-1] is not None and None not in t[-1] for t in costa["tagli"]),
        "costa_foto_r": virgola(costa["riassunto"]["controlli"]["foto_r"], 2),
        "posidonia_regione": virgola(regione),
        "posidonia_ispra": virgola(ispra),
    }


def numeri():
    """I numeri che i testi citano fra doppie parentesi angolari, contati sui dati: cosi' non invecchiano."""
    serie = leggi(DATI / "temperatura" / "serie.json")
    specie = [s["gruppo"] for s in leggi(DATI / "specie.json")]
    celle = [c["properties"] for c in leggi(DATI / "specie_celle.geojson")["features"]]
    uccelli = specie.count("Uccelli acquatici")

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
    zone_eta = {z["id"]: z for z in modello["zone"]}
    estate = lambda campo, zona="centro": round(sum(zone_eta[zona][campo][6:8]) / 2)  # luglio e agosto
    settori_ = leggi(DATI / "temperatura" / "settori_prove.json")
    cento = lambda v: round(v * 100)
    opere = {f"meno_{o['id']}": round(abs(o["giorni"])) for o in modello["opere"]}
    storica, lunga = leggi(DATI / "temperatura" / "storica.json"), serie_lunga()
    salita = lambda t: np.polyfit(t.decenni, t.scarto, 1)[0]  # gradi ogni dieci anni
    caldo = lambda t: virgola(salita(t))
    return {
        **opere,
        **numeri_schede(),
        "storici": len(storica["quando"]),
        "storici_registrati": righe("temperatura/passaggi_storici.csv"),
        "storici_primo": giorno(storica["quando"][0]),
        "storici_ultimo": giorno(storica["quando"][-1]),
        "lunga": len(lunga),
        "caldo_anno": caldo(lunga),
        **numeri_mare(),
        "caldo_estate": caldo(lunga[lunga.quando.dt.month.isin([7, 8])]),
        "ricambio_giorni": estate("giorni"),
        "ricambio_basso": estate("giorni_basso"),
        "ricambio_bocca": estate("giorni", "bocca_nord"),
        "settori_prove": settori_["prove"],
        "settori_nord": cento(settori_["settori"]["nord"]["resta"]),
        "settori_soglia": cento(settori_["settori"]["soglia"]["resta"]),
        "settori_inverno": cento(settori_["spiegata"]["inverno_mattina"]),
        "settori_notte": cento(settori_["spiegata"]["estate_notte"]),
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
        "estate": etichetta("estate_mattina", "passaggi"),
        "inverno": etichetta("inverno_mattina", "passaggi"),
        "pomeriggio": etichetta("estate_pomeriggio", "passaggi"),
        "notte": etichetta("estate_notte", "passaggi"),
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
    """Temperatura mediana della laguna e del Mare delle Egadi, mese per mese, dalla serie Landsat."""
    serie = pd.read_csv(DATI / "temperatura" / "temperatura_settori.csv", parse_dates=["data_utc"])
    mesi = serie.groupby(serie.data_utc.dt.month)[["laguna_c", "egadi_c"]].median().round(1)
    return {"laguna": mesi.laguna_c.tolist(), "mare": mesi.egadi_c.tolist()}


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


def dal_1984():
    """Le due tabelle della temperatura una sotto l'altra."""
    tabelle = [
        DATI / "temperatura" / f"{nome}.csv" for nome in ("temperatura_storica", "temperatura_settori")
    ]
    return pd.concat([pd.read_csv(f, parse_dates=["data_utc"]) for f in tabelle], ignore_index=True)


def valori_fuori():
    """Il mare a nord e la lingua fredda rispetto alle Egadi, mese per mese dal 1984: mediana delle differenze nello stesso
    passaggio."""
    t = dal_1984()
    mesi = (
        t[["nord_fuori_c", "lingua_c"]].sub(t.egadi_c, axis=0).groupby(t.data_utc.dt.month).median().round(1)
    )
    mesi += 0.0  # niente meno zero
    return {"nord": mesi.nord_fuori_c.tolist(), "lingua": mesi.lingua_c.tolist()}


def numeri_mare():
    """Quello che i testi dicono delle zone di mare."""
    t, z = dal_1984(), leggi(DATI / "temperatura" / "zone_mare_prove.json")
    virgola = lambda v, n=1: f"{abs(v):.{n}f}".replace(".", ",")
    estate = t[t.data_utc.dt.month.isin([7, 8])]
    per_anno = (estate.lingua_c - estate.egadi_c).groupby(estate.data_utc.dt.year).median().dropna()
    assert (per_anno < 0).all(), "un'estate senza lingua fredda: il testo del percorso va riscritto"
    salite = [
        np.polyfit(s.decenni, s.scarto, 1)[0]
        for s in map(serie_lunga, ("costiera", "nord_fuori", "lingua", "egadi"))
    ]
    assert (
        max(salite) - min(salite) < 0.1
    ), "i mari non si scaldano piu' allo stesso modo: il testo va riscritto"
    return {
        "lingua_estate": virgola((estate.lingua_c - estate.egadi_c).median()),
        "nord_estate": virgola((estate.nord_fuori_c - estate.egadi_c).median()),
        "lingua_estati": len(per_anno),
        "caldo_mare": virgola(np.mean(salite)),
        "zone_mare_prove": z["prove"],
        "zone_mare_passaggi": z["passaggi"],
        "zone_mare_giudici": z["giudici"],
        "zone_mare_spiegata": round(100 * z["spiegata"]["zone"]),
        "zone_mare_giudicata": round(100 * z["spiegata"]["zone_giudici"]),
        "zone_mare_resta": round(100 * min(v["resta"] for v in z["zone"].values())),
    }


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


def settori():
    """I settori da vedere sulla mappa: quelli di settori.geojson senza la laguna intera, che li coprirebbe tutti."""
    tutti = leggi(DATI / "temperatura" / "settori.geojson")
    mostra = [s for s in tutti["features"] if s["properties"]["id"] != "laguna"]
    for s in mostra:
        s["properties"]["dove"] = "mare" if s["properties"]["id"] in FUORI else "laguna"
    scrivi(DATI / "temperatura" / "settori_mappa.geojson", tutti | {"features": mostra})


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
    settori()
    catalogo = leggi_testi("strati.toml")
    catalogo["centro"] = list(raster_web.CENTRO)
    catalogo["famiglie"] = catalogo.pop("famiglia", [])
    catalogo["tabelle"] = catalogo.pop("tabella", [])
    catalogo["verifiche"] = catalogo.pop("verifica", [])
    for tabella in catalogo["tabelle"]:
        descrivi_file(tabella)
    strati = [
        x for s in catalogo.pop("strato") for x in (burrasche(s) if s.get("modello") == "burrasche" else [s])
    ]
    for strato in strati:
        if "mappa" in strato:
            disegna(strato, catalogo["daltonici"])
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
    catalogo_csv(catalogo)
    aggiorna_locali()

    peso = sum(f.stat().st_size for f in DATI.rglob("*") if f.is_file() and LOCALI not in f.parents)
    print(len(strati), "strati:", ", ".join(s["id"] for s in strati))
    print(toponimi(), "nomi di luoghi,", percorsi(strati), "percorsi")
    print(f"Peso dei dati pubblici: {peso / 1e6:.1f} MB. Ora lancia miniature.py e controlla.py.")


if __name__ == "__main__":
    main()
