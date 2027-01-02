"""Controlli da fare prima di pubblicare.

Ogni strato deve avere fonte, periodo, licenza e limiti, ogni foto un autore e una licenza libera, ogni tappa dei percorsi
una vista e strati che esistono. Le tre versioni della serie di temperatura devono dire le stesse cose, e
i numeri che il sito mostra si ricalcolano dai file da scaricare: un valore cambiato o fuori posto si vede. I file citati devono
esserci, e nella parte pubblica non deve comparire niente che sia ancora in preparazione, ne' percorsi del computer o
indirizzi email.
"""

import csv
import gzip
import hashlib
import json
import re
import sys
import tomllib
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import rasterio
from netCDF4 import Dataset, num2date

from PIL import Image

import prepara_acqua
import prepara_burrasche
import prepara_temperatura
import zone_mare

SITO = Path(__file__).resolve().parents[1]
DATI = SITO / "dati"
LOCALI = "da_autorizzare"  # cartella degli strati in preparazione, esclusa da git
OBBLIGATORI = ("titolo", "breve", "testo", "fonte", "credito", "periodo", "licenza", "stato", "limite")
SCHEDA = ("variabile", "dato", "periodo", "campione", "risoluzione", "incertezza", "verifica")
LUNGA = 92  # lettere: oltre, una riga della scheda breve non e' piu' breve
IGNORATI = {
    LOCALI,
    "_lavoro",
    "__pycache__",
    ".git",
    "ingressi",
    "risultati",
}  # le ultime due: modello e serie storica
PRIVATO = re.compile(
    r"[A-Za-z]:[\\/](Users|_)|[/]Users/|[/]home/\w|[\w.+-]+@(?!users\.noreply)[\w-]+\.[a-z]{2,}\b"
)
TESTI = set(
    ".md .html .js .css .py .toml .json .geojson .csv .cff .yml .sh .txt .cmd .svg .webmanifest".split()
)
LICENZE_FOTO = re.compile(r"(CC0|Pubblico dominio|Attribuzione|CC BY(-SA)? \d\.\d( [a-z]{2})?)$")
CARTELLE = (
    "dati/sfondo/",
    "dati/fondale/",
    "dati/foto/",
    "dati/miniature/",
)  # si controllano a parte, non strato per strato
CATALOGHI = {
    "dati/strati.json",
    "dati/catalogo.csv",
    "dati/percorsi.json",
    "dati/toponimi.geojson",
    "dati/specie.json",
    "dati/LICENZE.md",
    "dati/temperatura/serie.json",
    "dati/temperatura/settori_prove.json",
    "dati/temperatura/celle.bin.gz",
    "dati/temperatura/celle_mare.bin.gz",
    "dati/temperatura/celle_mare_storiche.bin.gz",
    "dati/temperatura/storica.json",
    "dati/temperatura/celle_storiche.bin.gz",
    "dati/acqua/acqua.json",
    "dati/correnti/giorni.json",
    "dati/correnti/ricambio.json",
    "dati/correnti/mesi.bin.gz",
    "dati/correnti/opere.bin.gz",
    "dati/correnti/brezza.bin.gz",
    "dati/correnti/maestrale.bin.gz",
    "dati/correnti/scirocco.bin.gz",
    "dati/profondita/profili.json",
    "dati/profondita/profondita_laser.geojson",  # per i profili della sezione Analisi
    "dati/profondita/laser_fuori.json",
    "dati/metodi/batimetria.json",
    "dati/metodi/temperatura.json",
    "dati/metodi/correnti.json",
    "dati/metodi/laser.json",
    "dati/metodi/misure.json",
    "dati/metodi/riva.json",
    "dati/metodi/vento.json",
    "dati/metodi/specie.json",
    "dati/temperatura/zone_mare_prove.json",
    "dati/metodi/schede.json",
    "dati/profondita/mappa.json",
    "dati/profondita/mare.json",
    "dati/profondita/largo.json",
    "dati/riva/riva.json",
    "dati/riva/estati.webp",
    "dati/riva/costa.json",
    "dati/riva/estati_isola.webp",
}
SCRIPT = SITO / "strumenti"
ESITI = {
    "usato",
    "laguna coperta",
    "mare coperto",
    "nubi sottili",
    "illeggibile",
    "escluso a mano",
}

problemi = []


def verifica(condizione, messaggio):
    if not condizione:
        problemi.append(messaggio)


def leggi(percorso):
    return json.loads(percorso.read_text(encoding="utf-8"))


def valori_di(file, tipo):
    """I numeri di una griglia compressa."""
    return np.frombuffer(gzip.decompress((SITO / file).read_bytes()), tipo)


def file_di(strato):
    griglia, figura = strato.get("griglia") or {}, strato.get("figura") or {}
    dubbio = (griglia.get("incertezza") or [None])[0]
    voci = (
        strato.get("file"),
        strato.get("linee"),
        strato.get("scarica"),
        strato.get("scheda"),
        griglia.get("file"),
        dubbio,
        figura.get("file"),
        (strato.get("daltonici") or {}).get("file"),
    )
    return [f for f in voci if f]


def nessun_segnaposto(valore):
    """Controlla che nessun testo abbia segnaposti <<...>> rimasti da sostituire."""
    if isinstance(valore, str):
        return "<<" not in valore
    if isinstance(valore, list):
        return all(nessun_segnaposto(v) for v in valore)
    if isinstance(valore, dict):
        return all(nessun_segnaposto(v) for v in valore.values())
    return True


def controlla_scheda(voce, locale=False):
    """Le parti facoltative della scheda tecnica: script che esistono, riferimenti con un indirizzo sicuro."""
    nome = voce["id"]
    verifica(not voce.get("codice") or (SCRIPT / voce["codice"]).is_file(), f"{nome}: script assente")
    riferimenti = voce.get("riferimenti", [])
    for testo, indirizzo in riferimenti:
        verifica(testo and indirizzo.startswith("https://"), f"{nome}: riferimento sbagliato ({indirizzo})")
    if not locale and riferimenti:
        rif_en = voce.get("riferimenti_en", [])
        verifica(len(rif_en) == len(riferimenti), f"{nome}: riferimenti_en incompleti")
        for (testo, indirizzo), (_, indirizzo_it) in zip(rif_en, riferimenti):
            verifica(
                testo and indirizzo.startswith("https://"),
                f"{nome}: riferimento EN sbagliato ({indirizzo})",
            )


def stati():
    """I giudizi che il sito sa scrivere: gli stessi di js/schede.js."""
    codice = (SITO / "js" / "schede.js").read_text("utf-8")
    return set(re.findall(r"^  (\w+): \['", codice[codice.index("STATI = {") :].split("};")[0], re.M))


def controlla_scheda_breve(strato):
    """Ogni strato pubblico dice subito che cosa misura e con che cosa, in poche parole."""
    nome = strato["id"]
    for campo in ("variabile", "dato"):
        verifica(strato.get(campo), f"{nome}: manca {campo}")
        verifica(strato.get(f"{campo}_en"), f"{nome}: manca {campo}_en")
    for campo in SCHEDA:
        lungo = len(strato.get(campo, ""))
        verifica(lungo <= LUNGA, f"{nome}: {campo} troppo lungo per la scheda breve ({lungo} lettere)")
        if strato.get(campo):
            verifica(strato.get(f"{campo}_en"), f"{nome}: manca {campo}_en")
            lungo_en = len(strato.get(f"{campo}_en", ""))
            verifica(
                lungo_en <= LUNGA,
                f"{nome}: {campo}_en troppo lungo per la scheda breve ({lungo_en} lettere)",
            )
    verifica(
        ("incertezza" in strato) or strato["stato"] != "esplorativo" or "verifica" in strato,
        f"{nome}: esplorativo senza un numero che dica quanto",
    )


def controlla_strato(strato, locale):
    nome = strato["id"]
    controlla_scheda(strato, locale=locale)
    verifica(strato.get("stato") in stati(), f"{nome}: affidabilita' sconosciuta ({strato.get('stato')})")
    if not locale:
        controlla_scheda_breve(strato)
    for campo in OBBLIGATORI:
        verifica(strato.get(campo), f"{nome}: manca {campo}")
    if not locale:
        verifica(nessun_segnaposto(strato), f"{nome}: segnaposto <<...>> non espanso")
        for campo in set(OBBLIGATORI) - {"titolo", "stato"}:
            verifica(strato.get(f"{campo}_en"), f"{nome}: manca {campo}_en")
        if strato.get("voce"):
            verifica(strato.get("voce_en"), f"{nome}: manca voce_en")
        if strato.get("metodo"):
            verifica(strato.get("metodo_en"), f"{nome}: manca metodo_en")
        if strato.get("popup_linee"):
            verifica(
                isinstance(strato.get("popup_linee_en"), str) and strato.get("popup_linee_en"),
                f"{nome}: manca popup_linee_en",
            )
        legenda = strato.get("legenda")
        if legenda:
            for k in ("titolo", "unita"):
                if legenda.get(k):
                    verifica(legenda.get(f"{k}_en"), f"{nome}: manca legenda.{k}_en")
            for k in ("voci", "tacche"):
                if legenda.get(k):
                    vals_en = legenda.get(f"{k}_en", [])
                    verifica(
                        len(vals_en) == len(legenda[k]) and all(str(v) for v in vals_en),
                        f"{nome}: manca legenda.{k}_en",
                    )
        if strato.get("figura", {}).get("testo"):
            verifica(strato["figura"].get("testo_en"), f"{nome}: manca figura.testo_en")
    for f in file_di(strato):
        verifica((SITO / f).is_file(), f"{nome}: file assente {f}")
        verifica((LOCALI in f) == locale, f"{nome}: {f} sta nella cartella sbagliata")
    miniatura = (DATI / LOCALI if locale else DATI) / "miniature" / f"{nome}.webp"
    verifica(miniatura.is_file(), f"{nome}: manca l'anteprima, lancia miniature.py")
    if not locale:
        verifica(
            not re.search(r"da (definire|autorizzare)", strato["licenza"], re.I),
            f"{nome}: licenza non definita",
        )
    griglia = strato.get("griglia")
    if griglia:
        celle = griglia["nx"] * griglia["ny"]
        verifica(len(valori_di(griglia["file"], "<i2")) == celle, f"{nome}: griglia di dimensione sbagliata")
    if strato["tipo"] == "geojson":
        elementi = leggi(SITO / strato["file"])["features"]
        verifica(elementi, f"{nome}: nessun elemento")
        campi = set(re.findall(r"\{(\w+)\}", strato.get("popup", "")))
        if not locale and strato.get("popup"):
            verifica(strato.get("popup_en"), f"{nome}: manca popup_en")
            campi |= set(re.findall(r"\{(\w+)\}", strato.get("popup_en", "")))
        if not locale and strato.get("popup_linee_en"):
            campi |= set(re.findall(r"\{(\w+)\}", strato.get("popup_linee_en", "")))
        campi |= {strato["stile"]["campo"]} if strato["stile"].get("campo") else set()
        for campo in campi:
            verifica(all(campo in e["properties"] for e in elementi), f"{nome}: campo {campo} assente")
        classi = strato["stile"].get("classi")
        if classi:
            usate = {e["properties"][strato["stile"]["campo"]] for e in elementi}
            verifica(usate <= set(classi), f"{nome}: classi senza colore {sorted(usate - set(classi))}")


def controlla_celle(cartella, serie):
    """Le celle del sito e le mediane dei settori si ricalcolano dal NetCDF: cosi' si vede anche un valore fuori posto."""
    g = prepara_temperatura.griglia()
    with Dataset(cartella / "temperatura_celle.nc") as d:
        d.set_auto_maskandscale(False)
        cubo, tempo = d["temperatura"][:][:, g.piene], d["time"]
        quando = [f"{q:%Y-%m-%d}" for q in num2date(tempo[:], tempo.units)]
        satelliti = d["satellite"][:].tolist()
    verifica(quando == serie["quando"], "temperatura: date diverse fra NetCDF e serie")
    verifica(satelliti == serie["satellite"], "temperatura: satelliti diversi fra NetCDF e serie")
    griglia, viste = serie["griglia"], np.flatnonzero(g.piene)[g.mostra].tolist()
    verifica(viste == griglia["celle"] and len(viste) == len(griglia["forza"]), "temperatura: celle diverse")
    gradi = np.where(cubo == prepara_temperatura.VUOTO, np.nan, cubo)
    verifica(float(np.nanmin(gradi)) >= 500, f"temperatura: celle sotto 5 °C nel NetCDF ({np.nanmin(gradi)/100:.2f} °C)")
    with gzip.open(cartella / "celle.bin.gz") as f:
        verifica(
            f.read() == prepara_temperatura.decimi(gradi[:, g.mostra]).tobytes(),
            "temperatura: celle.bin.gz diverso dal NetCDF",
        )
    if len(quando) == len(serie["quando"]):
        rifatte = prepara_temperatura.mediane(gradi, g)
        for nome, valori in serie["valori"].items():
            if nome not in prepara_temperatura.FUORI:
                verifica(
                    rifatte[nome] == valori, f"temperatura: le mediane di {nome} non tornano con le celle"
                )
        # Le zone di mare si leggono dai ritagli larghi, che qui non ci sono: si guarda che stiano vicine al riquadro di controllo.
        for nome in prepara_temperatura.FUORI:
            scarti = [
                abs(a - b)
                for a, b in zip(serie["valori"][nome], rifatte["mare"])
                if a is not None and b is not None
            ]
            verifica(
                np.median(scarti) < 2 and max(scarti) < 8,
                f"temperatura: {nome} troppo diverso dal mare vicino",
            )


def controlla_mare_largo(cartella, serie):
    """I quadrati del mare fino alle Egadi: stessi passaggi della serie, e i file del sito uguali ai NetCDF."""
    griglia, atteso = serie["griglia_mare"], zone_mare.griglia()
    verifica(
        griglia["celle"] == atteso["celle"] and griglia["forza"] == atteso["forza"],
        "mare largo: quadrati diversi da quelli del codice",
    )
    storica = leggi(cartella / "storica.json")
    for nome, sito, s in (
        ("temperatura_mare_celle", "celle_mare", serie),
        ("temperatura_storica_mare_celle", "celle_mare_storiche", storica),
    ):
        with Dataset(cartella / f"{nome}.nc") as d:
            tempo = d["time"]
            quando = [f"{q:%Y-%m-%d}" for q in num2date(tempo[:], tempo.units)]
        verifica(quando == s["quando"], f"mare largo: date diverse fra {nome}.nc e la serie")
        valori = zone_mare.leggi_quadrati(cartella / f"{nome}.nc")
        with gzip.open(cartella / f"{sito}.bin.gz") as f:
            letti = np.frombuffer(f.read(), "<i2").reshape(valori.shape)
        decimi = np.where(np.isfinite(valori), np.round(valori / 10), zone_mare.VUOTO)
        verifica(np.array_equal(letti, decimi), f"mare largo: {sito}.bin.gz diverso dal NetCDF")
        # Dentro ogni zona di mare la mediana dei quadrati e quella delle celle da 90 metri devono somigliarsi.
        for centro in zone_mare.ZONE:
            dentro = np.nanmedian(valori[:, zone_mare.quadrati_di(centro)], 1) / 100
            scarti = [abs(a - b) for a, b in zip(dentro, s["valori"][centro]) if b is not None and a == a]
            verifica(
                scarti and np.median(scarti) < 0.15,
                f"mare largo: {nome} non torna con {centro} (mediana {np.median(scarti) if scarti else 'vuota'})",
            )


def controlla_valori(strato):
    """I numeri che si leggono toccando la mappa devono essere quelli del GeoTIFF da scaricare."""
    nome, griglia = strato["id"], strato["griglia"]
    with rasterio.open(SITO / strato["scarica"]) as d:
        vero, *resto = d.read(masked=True).astype(float).filled(np.nan)
    letti = valori_di(griglia["file"], "<i2").astype(float)
    if letti.size != vero.size or vero.shape != (griglia["ny"], griglia["nx"]):
        return verifica(False, f"{nome}: griglia dei valori e GeoTIFF di dimensioni diverse")
    letti[letti == -32768] = np.nan
    letti = letti.reshape(vero.shape) * griglia["scala"]
    verifica((np.isnan(letti) == np.isnan(vero)).all(), f"{nome}: vuoti diversi fra mappa e GeoTIFF")
    verifica(
        np.nanmax(np.abs(letti - vero)) <= griglia["scala"], f"{nome}: valori diversi fra mappa e GeoTIFF"
    )
    verifica(
        bool(resto) == ("incertezza" in griglia), f"{nome}: incertezza solo nella mappa o solo nel GeoTIFF"
    )
    if resto and "incertezza" in griglia:
        file, scala = griglia["incertezza"]
        letta = valori_di(file, "u1").astype(float).reshape(vero.shape)
        letta[letta == 255] = np.nan
        verifica((np.isnan(letta) == np.isnan(vero)).all(), f"{nome}: punti senza incertezza")
        valide_u = np.isfinite(letta)
        verifica(
            (letta[valide_u] == 254).mean() < 0.05,
            f"{nome}: incertezza saturata al tetto uint8 ({(letta[valide_u] == 254).mean()*100:.1f}%)",
        )
        diversa = np.abs(letta * scala - resto[0])
        verifica(np.nanmax(diversa) <= scala + 1e-6, f"{nome}: incertezza diversa fra mappa e GeoTIFF")


def controlla_temperatura():
    """Serie, celle, tabella e settori vengono dallo stesso calcolo: devono avere gli stessi passaggi."""
    cartella = DATI / "temperatura"
    serie = leggi(cartella / "serie.json")
    passaggi = len(serie["quando"])
    settori = [s["id"] for s in serie["settori"]]
    verifica(serie["quando"] == sorted(serie["quando"]), "temperatura: passaggi non in ordine")
    for nome in settori:
        valori = serie["valori"][nome]
        verifica(len(valori) == passaggi, f"temperatura: {nome} ha un numero di passaggi diverso")
        verifica(all(v is None or 0 < v < 45 for v in valori), f"temperatura: {nome} ha valori impossibili")
    controlla_celle(cartella, serie)
    controlla_mare_largo(cartella, serie)
    with open(cartella / "temperatura_settori.csv", encoding="utf-8") as f:
        righe = list(csv.DictReader(f))
    verifica(
        [r["data_utc"][:10] for r in righe] == serie["quando"], "temperatura: la tabella ha altri passaggi"
    )
    for nome in settori:
        letti = [float(r[f"{nome}_c"]) if r[f"{nome}_c"] else None for r in righe]
        verifica(letti == serie["valori"][nome], f"temperatura: {nome} diverso fra tabella e serie")
    disegnati = {f["properties"]["id"] for f in leggi(cartella / "settori.geojson")["features"]}
    verifica(disegnati == set(settori), "temperatura: settori diversi fra mappa e serie")

    with open(cartella / "passaggi.csv", encoding="utf-8") as f:
        registro = list(csv.DictReader(f))
    usati = [r["scena"] for r in registro if r["esito"] == "usato"]
    verifica(usati == [r["scena"] for r in righe], "temperatura: il registro dice altri passaggi usati")
    verifica(len({r["scena"] for r in registro}) == len(registro), "temperatura: passaggi doppi nel registro")
    verifica({r["esito"] for r in registro} <= ESITI, "temperatura: esito sconosciuto nel registro")
    ultimo, controllo = (date.fromisoformat(serie[k]) for k in ("ultimo", "controllato"))
    domani = date.today() + timedelta(days=1)  # il computer di GitHub e' un'ora o due indietro
    verifica(ultimo <= controllo <= domani, "temperatura: data di controllo sbagliata")
    return passaggi


def controlla_storica():
    """La serie dal 1984 al 2021 e' ferma: celle, tabella, registro, scheda e correzioni dichiarate devono tornare fra loro."""
    cartella, g = DATI / "temperatura", prepara_temperatura.griglia()
    storica = leggi(cartella / "storica.json")
    with Dataset(cartella / "temperatura_storica_celle.nc") as d:
        d.set_auto_maskandscale(False)
        cubo, tempo = d["temperatura"][:][:, g.piene], d["time"]
        date_ = num2date(tempo[:], tempo.units)
        satelliti = d["satellite"][:].tolist()
        del_satellite, dell_ora = d["correzione_satellite"][:], d["correzione_ora"][:]
    verifica(
        [f"{q:%Y-%m-%d}" for q in date_] == storica["quando"], "storica: date diverse fra NetCDF e scheda"
    )
    verifica(satelliti == storica["satellite"] and set(satelliti) == {5, 7}, "storica: satelliti sbagliati")
    gradi = np.where(cubo == prepara_temperatura.VUOTO, np.nan, cubo)
    verifica(float(np.nanmin(gradi)) >= 500, f"storica: celle sotto 5 °C nel NetCDF ({np.nanmin(gradi)/100:.2f} °C)")
    with gzip.open(cartella / "celle_storiche.bin.gz") as f:
        attese = prepara_temperatura.decimi(gradi[:, g.mostra]).tobytes()
        verifica(f.read() == attese, "storica: celle diverse dal NetCDF")
    rifatte = prepara_temperatura.mediane(gradi, g)
    verifica(
        all(rifatte[n] == v for n, v in storica["valori"].items() if n not in prepara_temperatura.FUORI),
        "storica: le mediane non tornano con le celle",
    )

    with open(cartella / "temperatura_storica.csv", encoding="utf-8") as f:
        righe = list(csv.DictReader(f))
    verifica(
        [r["data_utc"][:10] for r in righe] == storica["quando"], "storica: la tabella ha altri passaggi"
    )
    for nome, valori in storica["valori"].items():
        letti = [float(r[f"{nome}_c"]) if r[f"{nome}_c"] else None for r in righe]
        verifica(letti == valori, f"storica: {nome} diverso fra tabella e scheda")
    scritte = np.array([float(r["correzione_satellite_c"]) for r in righe])
    verifica(
        np.abs(scritte - del_satellite).max() < 0.006, "storica: correzioni diverse fra tabella e NetCDF"
    )
    verifica(-0.05 < dell_ora.min() and dell_ora.max() < 0.6, "storica: correzione dell'ora impossibile")

    # La correzione di ogni passaggio e' quella dichiarata per il suo periodo, piu' l'onda dell'anno.
    taratura = storica["taratura"]
    scarti = np.array([p["scarto"] for p in taratura["gruppi"]])[storica["gruppo"]]
    w = 2 * np.pi * np.array([q.timetuple().tm_yday for q in date_]) / 365.25
    attese = -(scarti + taratura["onda"][0] * np.cos(w) + taratura["onda"][1] * np.sin(w))
    verifica(np.abs(attese - del_satellite).max() < 0.01, "storica: correzioni diverse da quelle dichiarate")
    for k, periodo in enumerate(taratura["gruppi"]):
        verifica(storica["gruppo"].count(k) == periodo["passaggi"], f"storica: {periodo['nome']} incompleto")

    with open(cartella / "passaggi_storici.csv", encoding="utf-8") as f:
        registro = list(csv.DictReader(f))
    usati = [r["scena"] for r in registro if r["esito"] == "usato"]
    verifica(usati == [r["scena"] for r in righe], "storica: il registro dice altri passaggi usati")
    verifica(
        {r["esito"] for r in registro} <= ESITI | {"troppo presto", "velo di nubi"},
        "storica: esito sconosciuto",
    )
    pagina = " ".join((SITO / "index.html").read_text("utf-8").split())
    freddo = f"{-min(p['scarto'] for p in taratura['gruppi']):.1f}".replace(".", ",")
    for frase in (f"anche {len(usati)} passaggi di Landsat 5 e 7", f"Landsat 5 legge {freddo} °C in meno"):
        verifica(frase in pagina, f"storica: index.html non dice «{frase}»")
    return len(usati)


def controlla_acqua():
    """Le misure in acqua sono trascritte a mano: devono essere complete, plausibili e tornare con la media scritta da ARPA."""
    arpa, regione = prepara_acqua.tabelle()
    verifica(
        len(arpa) == 72 and not arpa.duplicated(["punto", "mese"]).any(), "acqua: mancano misure di ARPA"
    )
    verifica(abs(arpa.salinita_psu.mean() - 41.54) < 0.005, "acqua: la media del sale non è quella di ARPA")
    for tabella in (arpa, regione):
        verifica(tabella.temperatura_c.between(5, 35).all(), "acqua: temperature impossibili")
        verifica(tabella.salinita_psu.between(30, 60).all(), "acqua: salinità impossibili")
        verifica(tabella.ph.dropna().between(7, 9.5).all(), "acqua: pH impossibile")
    fuori = arpa.ossigeno_perc < 50
    verifica(arpa[fuori].nota.notna().all(), "acqua: ossigeno molto basso senza una nota che lo spieghi")
    contenuto = prepara_acqua.calcola()
    verifica(
        contenuto == leggi(DATI / "acqua" / "acqua.json"), "acqua: scheda da rifare, lancia prepara_acqua.py"
    )
    c = contenuto["confronti"]
    verifica(
        (c["medio"], c["tipico"], c["passaggi"]) == (-0.5, 1.5, 24),
        "acqua: index.html cita un altro confronto",
    )
    verifica(
        prepara_acqua.mappa(contenuto) == leggi(DATI / "acqua" / "punti_di_misura.geojson"),
        "acqua: punti sulla mappa da rifare, lancia prepara_acqua.py",
    )


def controlla_correnti():
    """I numeri del modello scritti nella scheda devono tornare con le mappe cella per cella e con i file da scaricare."""
    scheda, giorni = (leggi(DATI / "correnti" / f"{n}.json") for n in ("ricambio", "giorni"))
    byte = lambda nome, tipo: np.frombuffer(gzip.decompress((SITO / nome).read_bytes()), dtype=tipo)
    for g in giorni["giorni"]:
        campo = byte(g["file"], "i1")
        verifica(
            campo.size == 48 * giorni["nx"] * giorni["ny"], f"correnti: {g['id']} ha una misura sbagliata"
        )
        verifica(
            all(len(g[k]) == 24 for k in ("vento", "livello", "nord", "sud")),
            f"correnti: {g['id']} incompleto",
        )
    nx, ny = scheda["griglia"]["nx"], scheda["griglia"]["ny"]
    mesi = byte(scheda["mappe"]["file"], "u1").reshape(-1, 12, ny, nx)
    acqua = mesi[0, 0] != 255
    zone = {z["id"]: z for z in scheda["zone"]}
    for nome, sorgente in (("giorni", "giorni_in_laguna"), ("sale", "sale_calcolato")):
        c = scheda["mappe"]["campi"][nome]
        valori = np.where(acqua, c["zero"] + mesi[c["posto"]] * c["scala"], np.nan)
        with rasterio.open(DATI / "geotiff" / f"{sorgente}_mesi.tif") as d:
            esatti = np.where(acqua, d.read(), np.nan)
        verifica(
            np.nanmax(np.abs(valori - esatti)) <= c["scala"], f"ricambio: {nome}, mappe diverse dal file"
        )
        if nome == "giorni":
            with rasterio.open(DATI / "geotiff" / f"{sorgente}_estate.tif") as d:
                estate = np.where(acqua, d.read(1), np.nan)
            verifica(
                np.nanmax(np.abs(esatti[6:8].mean(0) - estate)) < 0.05, "ricambio: mappa d'estate diversa"
            )
        media = np.nanmean(valori, axis=(1, 2))
        verifica(
            np.abs(media - zone["laguna"][nome]).max() < 0.5, f"ricambio: {nome}, media della laguna diversa"
        )
        for z in scheda["zone"]:
            basso, mezzo, alto = (np.array(z[k]) for k in (f"{nome}_basso", nome, f"{nome}_alto"))
            verifica(
                ((basso <= mezzo) & (mezzo <= alto)).all(), f"ricambio: {z['id']}, {nome} fuori dalla fascia"
            )
    opere = byte(scheda["mappe"]["opere"]["file"], "i1")
    verifica(opere.size == len(scheda["opere"]) * nx * ny, "ricambio: mappe delle opere di misura sbagliata")
    for o in scheda["opere"]:
        verifica(o["basso"] <= o["giorni"] <= o["alto"], f"ricambio: {o['id']} fuori dalla fascia")


def controlla_profondita():
    """Tabella, mappa e profili del laser vengono dallo stesso calcolo."""
    cartella = DATI / "profondita"
    profili = leggi(cartella / "profili.json")
    punti = [f["properties"] for f in leggi(cartella / "profondita_laser.geojson")["features"]]
    with open(cartella / "profondita_laser.csv", encoding="utf-8") as f:
        righe = list(csv.DictReader(f))
    verifica(len(punti) == len(righe) == profili["tratti"], "profondita': tabella e mappa non coincidono")
    verifica(
        all(p["p"] == float(r["profondita_m"]) for p, r in zip(punti, righe)),
        "profondita': valori diversi fra tabella e mappa",
    )
    verifica(all(0.1 < p["p"] < 4 for p in punti), "profondita': valori impossibili")
    for k, profilo in enumerate(profili["profili"]):
        verifica(
            sum(p["k"] == k for p in punti) == profilo["tratti"], f"profondita': {profilo['id']} incompleto"
        )
    verifica(
        len({p["id"] for p in profili["profili"]}) == len(profili["profili"]), "profondita': profili doppi"
    )


def controlla_metodi():
    """Ogni scheda in PDF e' stata stampata con i numeri che ci sono adesso."""
    for nome, impronte in leggi(DATI / "metodi" / "schede.json").items():
        verifica((DATI / "metodi" / f"{nome}.pdf").exists(), f"scheda di metodo {nome}: manca il PDF")
        for file, attesa in impronte.items():
            adesso = hashlib.md5((DATI / file).read_bytes()).hexdigest()
            verifica(adesso == attesa, f"scheda {nome}: {file} cambiato, lancia schede_metodo.py")


def controlla_laser_fuori():
    """La mappa del laser contiene tutta la laguna e tutto il mare, con gli stessi valori delle due tabelle."""
    cartella = DATI / "profondita"
    scheda, valori = leggi(cartella / "laser_fuori.json"), []
    for nome in ("profondita_laser", "laser_fuori"):
        with open(cartella / f"{nome}.csv", encoding="utf-8") as f:
            valori += [float(r["profondita_m"]) for r in csv.DictReader(f)]
    punti = [f["properties"]["p"] for f in leggi(cartella / "laser_tutti.geojson")["features"]]
    verifica(punti == valori, "laser: tabelle e mappa non coincidono, lancia prepara_laser_fuori.py")
    dentro = leggi(cartella / "profili.json")["tratti"]
    verifica(len(valori) - dentro == scheda["tratti"], "laser fuori: numero di tratti sbagliato")
    verifica(max(punti) < 25, "laser fuori: profondita' impossibili")
    linee = leggi(cartella / "laser_passaggi.geojson")["features"]
    date = {f["properties"]["data"] for f in linee}
    verifica(len(date) == scheda["passaggi"], "laser: date dei passaggi diverse")
    con_misure = {f["properties"]["data"] for f in leggi(cartella / "laser_tutti.geojson")["features"]}
    verifica(con_misure <= date, "laser: misure in date senza passaggio")


def controlla_batimetria():
    """La mappa della profondita', le stime lungo il laser e la tabella dei settori vengono dallo stesso calcolo."""
    cartella = DATI / "profondita"
    mappa, laser = leggi(cartella / "mappa.json"), leggi(cartella / "profili.json")
    verifica(
        len(mappa["stime"]) == laser["tratti"], "batimetria: le stime non sono una per ogni tratto del laser"
    )
    verifica(all(v is None or 0 <= v < 4 for v in mappa["stime"]), "batimetria: stime impossibili")
    verifica(mappa["errore"]["medio_cm"] <= 20, "batimetria: errore troppo alto per pubblicarla")
    with open(cartella / "profondita_laser.csv", encoding="utf-8") as f:
        misure = list(csv.DictReader(f))
    coppie = [(v, float(r["profondita_m"])) for v, r in zip(mappa["stime"], misure) if v is not None]
    stima, vera = np.array(coppie).T
    scarti = np.abs(stima - vera)
    scritto = mappa["errore"]
    verifica(len(coppie) == scritto["tratti"], "batimetria: numero di stime diverso da quello dichiarato")
    # Le stime sono scritte al centimetro, l'errore viene da quelle intere: puo' cambiare di un'unita'.
    rifatto = {"medio_cm": scarti.mean() * 100, "p90_cm": np.percentile(scarti, 90) * 100}
    for chiave, valore in rifatto.items():
        verifica(
            abs(valore - scritto[chiave]) <= 1,
            f"batimetria: {chiave} rifatto {valore:.1f}, scritto {scritto[chiave]}",
        )
    r = np.corrcoef(stima, vera)[0, 1] if stima.std() else 0
    verifica(
        abs(r - scritto["r"]) <= 0.01, f"batimetria: correlazione rifatta {r:.2f}, scritta {scritto['r']}"
    )
    tutta, *settori = mappa["bacini"]
    verifica(all(98 <= sum(b["quote"]) <= 102 for b in mappa["bacini"]), "batimetria: le quote non fanno 100")
    for che in ("km2", "volume"):
        verifica(
            abs(sum(b[che] for b in settori) - tutta[che]) < 0.5, f"batimetria: {che} non torna fra i settori"
        )
    with open(cartella / "bacini.csv", encoding="utf-8") as f:
        righe = [(r["settore"], r["profondita_media_m"]) for r in csv.DictReader(f)]
    attese = [(b["nome"], f"{b['media']:.2f}") for b in mappa["bacini"]]
    verifica(righe == attese, "batimetria: tabella e sito diversi")


def controlla_batimetria_mare():
    """La profondita' in mare: l'errore scritto si rifa' dalla tabella del laser, e la mappa resta dove si vede il fondo."""
    scheda = leggi(DATI / "profondita" / "mare.json")
    with open(DATI / "profondita" / "laser_mare.csv", encoding="utf-8") as f:
        righe = [(float(r["stima_m"]), float(r["profondita_m"])) for r in csv.DictReader(f)]
    stima, vera = np.array(righe).T
    e, scritto = stima - vera, scheda["errore"]
    rifatto = {
        "medio_cm": np.abs(e).mean() * 100,
        "rmse_cm": np.sqrt((e**2).mean()) * 100,
        "scarto_cm": e.mean() * 100,
    }
    verifica(len(righe) == scritto["tratti"], "batimetria in mare: numero di misure diverso")
    for chiave, valore in rifatto.items():
        verifica(
            abs(valore - scritto[chiave]) <= 1,
            f"batimetria in mare: {chiave} rifatto {valore:.1f}, scritto {scritto[chiave]}",
        )
    verifica(
        abs(np.corrcoef(stima, vera)[0, 1] - scritto["r"]) <= 0.01, "batimetria in mare: correlazione diversa"
    )
    verifica(
        scritto["medio_cm"] <= 25 and abs(scritto["scarto_cm"]) <= 5,
        "batimetria in mare: errore troppo alto per pubblicarla",
    )
    with rasterio.open(DATI / "geotiff" / "profondita_mare.tif") as d:
        mappa = d.read(1, masked=True).compressed()
        km2 = mappa.size * d.res[0] ** 2 / 1e6
    dichiarati = scheda["km2"] + scheda["raccordo_km2"]
    verifica(abs(km2 - dichiarati) < 0.15, "batimetria in mare: superficie diversa da quella dichiarata")
    verifica(np.percentile(mappa, 99.9) < 7, "batimetria in mare: profondità che il laser non ha mai visto")


def controlla_batimetria_largo():
    """La profondita' al largo: errore del laser rifatto dalla tabella, errore sui rilievi entro il promesso, niente oltre 25 metri."""
    scheda = leggi(DATI / "profondita" / "largo.json")
    with open(DATI / "profondita" / "laser_largo.csv", encoding="utf-8") as f:
        righe = [(float(r["stima_m"]), float(r["profondita_m"])) for r in csv.DictReader(f)]
    stima, vera = np.array(righe).T
    laser = scheda["laser"]
    verifica(len(righe) == laser["tratti"], "batimetria al largo: numero di tratti diverso")
    medio, scarto = np.abs(stima - vera).mean() * 100, np.median(stima - vera) * 100
    verifica(
        abs(medio - laser["medio_cm"]) <= 1 and abs(scarto - laser["scarto_cm"]) <= 1,
        f"batimetria al largo: rifatti {medio:.0f} e {scarto:.0f} cm, scritti {laser['medio_cm']} e {laser['scarto_cm']}",
    )
    verifica(vera.min() >= 3 and vera.max() <= 25, "batimetria al largo: laser fuori dall'intervallo")
    verifica(
        scheda["fino_a_20"] <= 1.5 and scheda["da_20_a_25"] <= 3 and laser["medio_cm"] <= 120,
        "batimetria al largo: errore troppo alto per pubblicarla",
    )
    with rasterio.open(DATI / "geotiff" / "profondita_largo.tif") as d:
        mappa = d.read(1, masked=True).compressed()
        dubbio = d.read(2, masked=True).compressed()
        km2 = mappa.size * d.res[0] ** 2 / 1e6
    verifica(
        abs(km2 - scheda["km2_file"]) < 0.1, "batimetria al largo: superficie diversa da quella dichiarata"
    )
    verifica(mappa.min() >= 0.049, f"batimetria al largo: profondita' negative o nulle ({mappa.min():.3f} m)")
    verifica(mappa.max() <= 25.01, "batimetria al largo: oltre i 25 metri non si pubblica")
    verifica(
        float(dubbio.std()) > 0.05 and float(dubbio.max()) < 15.0,
        f"batimetria al largo: banda incertezza degenere (min={dubbio.min():.2f}, max={dubbio.max():.2f})",
    )


def controlla_batimetria_completa():
    """Le mappe unite sono fatte dei loro pezzi, e ogni isobata sta alla profondita' che dichiara."""
    for unita in ("profondita_costa", "profondita_completa"):
        with rasterio.open(DATI / "geotiff" / f"{unita}.tif") as d:
            tutta, griglia = np.where(d.read(1) == d.nodata, np.nan, d.read(1)), d.transform
            dubbio_u = np.where(d.read(2) == d.nodata, np.nan, d.read(2))
            verifica(
                float(np.nanmin(tutta)) >= 0.049,
                f"{unita}: profondita' negative o nulle ({np.nanmin(tutta):.3f} m)",
            )
            verifica(
                float(np.nanmax(dubbio_u)) < 15.0,
                f"{unita}: incertezza fuori scala ({np.nanmax(dubbio_u):.2f} m)",
            )
            for nome in ("profondita_mare", "profondita_laguna"):
                with rasterio.open(DATI / "geotiff" / f"{nome}.tif") as p:
                    pezzo = np.where(p.read(1) == p.nodata, np.nan, p.read(1))
                    r, c = round((griglia.f - p.transform.f) / 10), round((p.transform.c - griglia.c) / 10)
                r0, c0 = max(r, 0), max(c, 0)
                pezzo = pezzo[r0 - r :, c0 - c :]
                qui = tutta[r0 : r0 + pezzo.shape[0], c0 : c0 + pezzo.shape[1]]
                pezzo = pezzo[: qui.shape[0], : qui.shape[1]]
                c_e = np.isfinite(pezzo)
                verifica(np.isfinite(qui[c_e]).all(), f"{unita}: mancano punti di {nome}")
                uguali = np.isclose(qui[c_e], pezzo[c_e], atol=0.001).mean()
                verifica(uguali > 0.9, f"{unita}: {nome} cambiata, lancia unisci_batimetria.py")
    linee = leggi(DATI / "profondita" / "isobate.geojson")["features"]
    verifica({f["properties"]["metri"] for f in linee} == {5, 10, 15, 20}, "isobate: profondità inattese")


def controlla_catalogo(catalogo):
    """Il catalogo da scaricare ha una riga per ogni file, con gli stessi testi del sito."""
    voci = {s["id"]: s for s in [*catalogo["strati"], *catalogo["tabelle"]] if s.get("scarica")}
    with open(DATI / "catalogo.csv", encoding="utf-8") as f:
        righe = {r["id"]: r for r in csv.DictReader(f)}
    verifica(list(righe) == list(voci), "catalogo.csv: voci diverse dal sito, lancia costruisci.py")
    for nome, riga in righe.items():
        if nome not in voci:
            continue
        verifica(
            riga["indirizzo"].endswith("/" + voci[nome]["scarica"]),
            f"catalogo.csv: {nome}, indirizzo sbagliato",
        )
        verifica(
            riga["byte"] == str((SITO / voci[nome]["scarica"]).stat().st_size),
            f"catalogo.csv: {nome}, peso diverso",
        )
    famiglie = {f["id"] for f in catalogo["famiglie"]}
    for f in catalogo["famiglie"]:
        verifica(f.get("breve_en"), f"famiglia {f['id']}: manca breve_en")
    for g in catalogo["gruppi"]:
        verifica(g.get("titolo_en") and (not g.get("testo") or g.get("testo_en")), f"gruppo {g['id']}: mancano testi EN")
    mancano_it = catalogo.get("mancano", [])
    mancano_en = catalogo.get("mancano_en", [])
    verifica(len(mancano_en) == len(mancano_it), "mancano_en: numero voci diverso da mancano")
    for (simbolo, _, _), riga_en in zip(mancano_it, mancano_en):
        verifica(
            len(riga_en) == 3 and riga_en[0] == simbolo and riga_en[1] and riga_en[2],
            f"mancano_en: riga incompleta ({simbolo})",
        )
    for s in catalogo["strati"]:
        verifica(s.get("famiglia") is None or s["famiglia"] in famiglie, f"{s['id']}: famiglia sconosciuta")
        verifica(not s.get("famiglia") or s.get("voce"), f"{s['id']}: manca il nome breve della scelta")
        verifica(s["gruppo"] in {g["id"] for g in catalogo["gruppi"]}, f"{s['id']}: gruppo sconosciuto")
    for v in catalogo["verifiche"]:
        verifica(
            v.get("che") and v.get("contro") and v.get("errore"),
            f"verifiche: riga incompleta ({v.get('che')})",
        )
        verifica(
            v.get("che_en") and v.get("contro_en") and v.get("errore_en"),
            f"verifiche: riga EN incompleta ({v.get('che')})",
        )
        if v.get("scarto"):
            verifica(v.get("scarto_en"), f"verifiche: manca scarto_en ({v.get('che')})")
        if v.get("nota"):
            verifica(v.get("nota_en"), f"verifiche: manca nota_en ({v.get('che')})")
    verifica(
        nessun_segnaposto([catalogo.get("gruppi"), catalogo.get("famiglie"), catalogo.get("verifiche"), mancano_en]),
        "catalogo: segnaposto <<...>> non espanso",
    )


def controlla_costa():
    """La riva esterna: tabella, mappa e scheda dicono le stesse cose, e i giudizi seguono la regola scritta nel sito."""
    cartella = DATI / "riva"
    costa = leggi(cartella / "costa.json")
    anni, r = [e[0] for e in costa["estati"]], costa["riassunto"]
    verifica(anni == list(range(anni[0], anni[-1] + 1)), "costa: manca qualche estate")
    with open(cartella / "costa_esterna.csv", encoding="utf-8") as f:
        righe = {int(x["taglio"]): x for x in csv.DictReader(f)}
    disegnati = {
        f["properties"]["taglio"]: f["properties"]
        for f in leggi(cartella / "costa_esterna.geojson")["features"]
    }
    verifica(
        set(disegnati) <= set(righe) and len(disegnati) >= len(righe) - 6, "costa: la mappa ha altri punti"
    )
    quanti = dict.fromkeys(r["km"], 0)
    for taglio, luogo, _, _, stato, metri, (_, basso, alto), serie, _, foto in costa["tagli"]:
        x = righe.get(taglio, {})
        testo = ["" if v is None else str(v) for v in serie]
        verifica(
            [x.get(f"m_{a}") for a in anni] == testo, f"costa: il taglio {taglio} è diverso nella tabella"
        )
        verifica(
            (x.get("stato"), x.get("luogo")) == (stato, luogo),
            f"costa: taglio {taglio}, giudizio o luogo diverso",
        )
        verifica(
            taglio not in disegnati or disegnati[taglio]["stato"] == stato,
            f"costa: taglio {taglio}, colore sbagliato",
        )
        prime, ultime = ([v for v in parte if v is not None] for parte in (serie[:5], serie[-5:]))
        verifica(
            abs(np.median(ultime) - np.median(prime) - metri) <= 1.5,
            f"costa: taglio {taglio}, spostamento sbagliato",
        )
        if stato in ("avanza", "arretra"):
            verso = 1 if stato == "avanza" else -1
            regge = (
                metri * verso >= 10
                and basso * verso >= 0
                and alto * verso >= 0
                and (foto[2] - foto[0]) * verso >= -1
            )
            verifica(regge, f"costa: taglio {taglio}, il giudizio non rispetta la regola")
        quanti[stato] += 1
    verifica(
        all(abs(n * 0.05 - r["km"][s]) < 0.06 for s, n in quanti.items()), "costa: i chilometri non tornano"
    )
    verifica(set(costa["scelti"].values()) <= set(righe), "costa: un pulsante porta a un punto che non c'è")
    controlli = r["controlli"]
    verifica(
        controlli["roccia_m"] <= 6 and controlli["foto_m"] <= 8 and controlli["satelliti_m"] <= 5,
        "costa: controlli non superati",
    )


def controlla_riva():
    """Tabella, mappa, numeri e immagini di Punta d'Alga vengono dallo stesso calcolo."""
    cartella = DATI / "riva"
    riva = leggi(cartella / "riva.json")
    estati = {e[0]: e for e in riva["estati"]}
    verifica(list(estati) == list(range(min(estati), max(estati) + 1)), "riva: manca qualche estate")
    with open(cartella / "punta_alga.csv", encoding="utf-8") as f:
        righe = list(csv.DictReader(f))
    lette = [[int(r["anno"]), r["satelliti"], int(r["immagini"])] for r in righe]
    verifica(lette == [e[:3] for e in riva["estati"]], "riva: tabella e sito diversi")
    for r, (*_, spostamento, larghezza) in zip(righe, riva["estati"]):
        coppie = ((r["spostamento_m"], spostamento), (r["larghezza_m"], larghezza))
        verifica(all(a == ("" if b is None else str(b)) for a, b in coppie), f"riva: {r['anno']} diverso")
    disegnate = {f["properties"]["anno"]: f for f in leggi(cartella / "punta_alga.geojson")["features"]}
    verifica(list(disegnate) == list(estati), "riva: la mappa ha altre estati")
    verifica(all(f["geometry"]["coordinates"] for f in disegnate.values()), "riva: un'estate senza riva")
    foto = [f["differenza_m"] for f in riva["controlli"]["foto"]]
    verifica(max(foto) <= 15 and riva["controlli"]["satelliti"]["media"] <= 5, "riva: controlli non superati")
    fini = riva["controlli"]["due_metri"]
    with open(cartella / "controllo_2m.csv", encoding="utf-8") as f:
        misure = list(csv.DictReader(f))
    verifica(
        [int(m["spostamento_m"]) for m in misure] == [v for _, v in fini["punti"]],
        "riva: misure a 2 metri diverse",
    )
    verifica(fini["tipica"] <= 6, "riva: le immagini a 2 metri non confermano la serie")
    for passo, contro in zip(riva["passi"], fini["velocita"]):
        verifica(abs(passo["velocita"][0] - contro[0]) <= 3, f"riva: velocità diversa dal {passo['da']}")


def controlla_burrasche(catalogo):
    """Un'immagine e uno strato per ogni giorno di burrasche.csv, e nei testi il vento scritto nella tabella."""
    strati = {s["id"]: s for s in catalogo["strati"] if s.get("famiglia") == "burrasche"}
    giorni = prepara_burrasche.giorni()
    verifica(
        list(strati) == [f"burrasca_{g['id']}" for g in giorni], "burrasche: strati diversi dalla tabella"
    )
    ovest, sud, est, nord = prepara_burrasche.AREA
    attesa = ((est - ovest) // prepara_burrasche.PASSO, (nord - sud) // prepara_burrasche.PASSO)
    for g in giorni:
        s = strati.get(f"burrasca_{g['id']}")
        if not s or not (SITO / s["file"]).is_file():
            continue
        with Image.open(SITO / s["file"]) as immagine:
            verifica(
                (immagine.size, immagine.mode) == (attesa, "RGBA"),
                f"burrasche: {g['id']}, immagine sbagliata",
            )
        forza = f"{float(g['vento_ms']):.0f} metri al secondo"
        verifica(
            g["id"] == "limpida" or forza in s["breve"], f"burrasche: {g['id']}, vento diverso dalla tabella"
        )
        forza_en = f"{float(g['vento_ms']):.0f} m/s"
        verifica(
            g["id"] == "limpida" or forza_en in s.get("breve_en", ""),
            f"burrasche: {g['id']}, vento EN diverso dalla tabella",
        )
        verifica(
            g["scena"] in s["fonte"] and g["giorno"][:4] in s["credito"],
            f"burrasche: {g['id']}, fonte sbagliata",
        )
        verifica(
            g["scena"] in s.get("fonte_en", "") and g["giorno"][:4] in s.get("credito_en", ""),
            f"burrasche: {g['id']}, fonte EN sbagliata",
        )
        for k in ("titolo_en", "voce_en", "testo_en", "immagine_en", "periodo_en"):
            verifica(s.get(k), f"burrasche: {g['id']}, manca {k}")


def controlla_versione(catalogo):
    """La stessa versione in catalogo, citazione e pagina."""
    attesa = catalogo["versione"]
    verifica(
        f'version: "{attesa}"' in (SITO / "CITATION.cff").read_text("utf-8"), "CITATION.cff: altra versione"
    )
    verifica(
        f'id="versione">{attesa}<' in (SITO / "index.html").read_text("utf-8"), "index.html: altra versione"
    )


def controlla_fondale():
    """L'elenco che il sito consulta deve dire esattamente quali tessere esistono."""
    elenco = leggi(DATI / "fondale" / "elenco.json")
    dette = {
        f"{z}/{x}/{y}.webp"
        for z, righe in elenco.items()
        for y, tratti in righe.items()
        for da, a in tratti
        for x in range(da, a + 1)
    }
    presenti = {f.relative_to(DATI / "fondale").as_posix() for f in (DATI / "fondale").rglob("*.webp")}
    verifica(dette == presenti, f"fondale: elenco e tessere non coincidono ({len(dette ^ presenti)})")


def controlla_figura(figura, dove, specie):
    tipi = set(re.findall(r"^  (?:async )?(\w+)[(:]", (SITO / "js/figure.js").read_text("utf-8"), re.M))
    verifica(figura.get("tipo") in tipi, f"{dove}: figura sconosciuta ({figura.get('tipo')})")
    if figura.get("file"):
        verifica((SITO / figura["file"]).is_file(), f"{dove}: manca l'immagine della figura")
    ignote = set(figura.get("latini", [])) - specie
    verifica(not ignote, f"{dove}: specie senza foto {sorted(ignote)}")


def controlla_percorsi(percorsi, strati):
    specie = set(leggi(DATI / "foto" / "crediti.json"))
    for percorso in percorsi:
        nome = f"percorso {percorso['id']}"
        verifica(percorso.get("titolo_en") and percorso.get("breve_en"), f"{nome}: mancano titolo_en o breve_en")
        verifica(nessun_segnaposto(percorso), f"{nome}: segnaposto <<...>> non espanso")
        verifica(
            (SITO / "grafica" / "percorsi" / f"{percorso['id']}.webp").is_file(), f"{nome}: manca l'immagine"
        )
        for k, tappa in enumerate(percorso["tappe"], 1):
            verifica(tappa.get("titolo") and tappa.get("testo"), f"{nome}, tappa {k}: manca il testo")
            verifica(tappa.get("titolo_en") and tappa.get("testo_en"), f"{nome}, tappa {k}: manca il testo EN")
            vista = tappa.get("vista")
            punto = isinstance(vista, list) and len(vista) == 3  # longitudine, latitudine e zoom
            riquadro = isinstance(vista, list) and [len(a) for a in vista if isinstance(a, list)] == [2, 2]
            verifica(vista == "laguna" or punto or riquadro, f"{nome}, tappa {k}: vista sbagliata")
            ignoti = set(tappa.get("strati", [])) - strati
            verifica(not ignoti, f"{nome}, tappa {k}: strati non pubblici {sorted(ignoti)}")
            verifica(tappa.get("fonte") or tappa.get("azione"), f"{nome}, tappa {k}: manca la fonte")
            if tappa.get("fonte"):
                fonte_en = tappa.get("fonte_en", [])
                verifica(
                    len(fonte_en) == len(tappa["fonte"])
                    and all(len(a) == 2 and a[0] and a[1] == b[1] for a, b in zip(fonte_en, tappa["fonte"])),
                    f"{nome}, tappa {k}: fonte_en incompleta",
                )
            if tappa.get("azione"):
                azione_en = tappa.get("azione_en", [])
                verifica(
                    len(azione_en) == len(tappa["azione"])
                    and len(azione_en) >= 2
                    and azione_en[0] == tappa["azione"][0]
                    and bool(azione_en[1])
                    and azione_en[2:] == tappa["azione"][2:],
                    f"{nome}, tappa {k}: azione_en incompleta",
                )
            if tappa.get("segno"):
                verifica(tappa.get("segno_en"), f"{nome}, tappa {k}: manca segno_en")
            figura = tappa.get("figura")
            if figura:
                controlla_figura(figura, f"{nome}, tappa {k}", specie)
                if figura.get("testo"):
                    verifica(figura.get("testo_en"), f"{nome}, tappa {k}: manca figura.testo_en")
                for lato in ("prima", "dopo"):
                    if figura.get(lato, {}).get("testo"):
                        verifica(
                            figura[lato].get("testo_en"),
                            f"{nome}, tappa {k}: manca figura.{lato}.testo_en",
                        )
                if figura.get("tipo") in ("giornata", "ettari", "salepunti", "gruppi"):
                    verifica(figura.get("valori_en"), f"{nome}, tappa {k}: manca figura.valori_en")


def controlla_toponimi():
    """Ogni toponimo in mappa ha anche nome_en."""
    elementi = leggi(DATI / "toponimi.geojson").get("features", [])
    verifica(elementi, "toponimi.geojson: nessun elemento")
    for e in elementi:
        props = e.get("properties", {})
        verifica(props.get("nome") and props.get("nome_en"), f"toponimi.geojson: manca nome_en ({props.get('nome')})")


def controlla_specie():
    """Parita' tra specie.json, specie.csv, foto/crediti.json e latini del percorso natura."""
    dati_specie = leggi(DATI / "specie.json")
    voci = dati_specie if isinstance(dati_specie, list) else dati_specie.get("specie", [])
    verifica(voci, "specie.json: vuoto")
    crediti = leggi(DATI / "foto" / "crediti.json")
    per_latino = {}
    for s in voci:
        latino = s.get("latino")
        verifica(latino, "specie.json: voce senza latino")
        verifica(
            isinstance(s.get("nome_en"), str) and (not s.get("nome") or bool(s.get("nome_en"))),
            f"specie.json: {latino}, manca nome_en",
        )
        per_latino[latino] = s
        fonti = s.get("fonti", [])
        verifica(isinstance(fonti, list) and fonti, f"specie.json: {latino}, manca fonti")
        for f in fonti:
            verifica(
                isinstance(f, dict)
                and f.get("titolo")
                and f.get("titolo_en")
                and str(f.get("url", "")).startswith("https://"),
                f"specie.json: {latino}, fonte incompleta ({f})",
            )
        if s.get("foto"):
            verifica(
                isinstance(s["foto"], list) and len(s["foto"]) == 4,
                f"specie.json: {latino}, formato foto non valido ({s['foto']})",
            )
            verifica(
                latino in crediti and s["foto"] == crediti[latino],
                f"specie.json: {latino} foto non allineata a crediti.json",
            )
            p_foto = DATI / "foto" / s["foto"][0]
            verifica(
                p_foto.is_file() and p_foto.suffix == ".webp",
                f"specie.json: {latino}, file foto mancante ({s['foto']})",
            )
    for latino in crediti:
        if latino in per_latino:
            verifica(per_latino[latino].get("foto"), f"specie.json: {latino} sta in crediti.json ma ha foto null")

    csv_path = DATI / "specie.csv"
    verifica(csv_path.is_file(), "specie.csv: file assente")
    if csv_path.is_file():
        with open(csv_path, encoding="utf-8", newline="") as f:
            righe = list(csv.DictReader(f))
        csv_counts = {r["nome_scientifico"]: int(r["osservazioni"]) for r in righe}
        json_counts = {lat: int(s["n"]) for lat, s in per_latino.items()}
        verifica(
            len(righe) == len(per_latino) and csv_counts == json_counts,
            "specie.csv: specie o conteggi diversi da specie.json",
        )

    percorsi_toml = tomllib.loads((SITO / "strumenti" / "percorsi.toml").read_text("utf-8"))
    natura = next((p for p in percorsi_toml.get("percorso", []) if p.get("id") == "natura"), None)
    tappe_natura = (natura or {}).get("tappa", [])
    latini_natura = tappe_natura[3].get("figura", {}).get("latini", []) if len(tappe_natura) > 3 else []
    verifica(latini_natura, "percorsi.toml: manca natura.4 figura.latini")
    for lat in latini_natura:
        verifica(lat in per_latino, f"percorsi.toml: natura.4 latino assente in specie.json ({lat})")
        verifica(lat in crediti, f"percorsi.toml: natura.4 latino assente in crediti.json ({lat})")


def controlla_foto():
    crediti = leggi(DATI / "foto" / "crediti.json")
    for specie, (f, autore, licenza, pagina) in crediti.items():
        verifica((DATI / "foto" / f).is_file(), f"foto di {specie}: file assente")
        verifica(autore and pagina.startswith("https://"), f"foto di {specie}: manca autore o pagina")
        verifica(LICENZE_FOTO.match(licenza), f"foto di {specie}: licenza non libera ({licenza})")
    presenti = {f.name for f in (DATI / "foto").glob("*.webp")}
    verifica(presenti == {v[0] for v in crediti.values()}, "foto senza crediti o crediti senza foto")
    return len(crediti)


def controlla_pagina():
    """I collegamenti locali di pagina, stile e moduli devono portare a qualcosa."""
    icone = set(
        re.findall(r'<symbol id="([\w-]+)"', (SITO / "grafica/icone.svg").read_text(encoding="utf-8"))
    )
    for f in [
        SITO / "index.html",
        SITO / "stile.css",
        SITO / "manifest.webmanifest",
        *(SITO / "js").glob("*.js"),
    ]:
        testo = f.read_text(encoding="utf-8")
        citati = re.findall(r'(?:href|src)="((?:\w[\w./-]*)\.\w+)(?:#[\w-]+)?"', testo)
        citati += re.findall(r"url\('([\w./-]+)'\)", testo)
        for c in citati:
            verifica((SITO / c).is_file(), f"{f.name}: collegamento a un file assente ({c})")
        for modulo in re.findall(r"from '\./([\w.-]+)'", testo):
            verifica((SITO / "js" / modulo).is_file(), f"{f.name}: modulo assente ({modulo})")
        for icona in re.findall(r"icone\.svg#([\w-]+)", testo) + re.findall(r"icona\('([\w-]+)'\)", testo):
            verifica(icona in icone, f"{f.name}: icona assente ({icona})")


def main():
    catalogo = leggi(DATI / "strati.json")
    for strato in catalogo["strati"]:
        verifica(strato.get("pubblico"), f"{strato['id']}: strato in preparazione nel catalogo pubblico")
        controlla_strato(strato, locale=False)
    for tabella in catalogo["tabelle"]:
        for campo in set(OBBLIGATORI) - {"breve", "credito"}:
            verifica(tabella.get(campo), f"{tabella['id']}: manca {campo}")
        verifica(nessun_segnaposto(tabella), f"{tabella['id']}: segnaposto <<...>> non espanso")
        for campo in set(OBBLIGATORI) - {"breve", "credito", "stato"}:
            verifica(tabella.get(f"{campo}_en"), f"{tabella['id']}: manca {campo}_en")
        for campo in SCHEDA:
            if tabella.get(campo):
                verifica(tabella.get(f"{campo}_en"), f"{tabella['id']}: manca {campo}_en")
                lungo_en = len(tabella.get(f"{campo}_en", ""))
                verifica(
                    lungo_en <= LUNGA,
                    f"{tabella['id']}: {campo}_en troppo lungo per la scheda breve ({lungo_en} lettere)",
                )
        if tabella.get("metodo"):
            verifica(tabella.get("metodo_en"), f"{tabella['id']}: manca metodo_en")
        verifica((SITO / tabella["scarica"]).is_file(), f"{tabella['id']}: file assente")
        controlla_scheda(tabella)

    registro = DATI / LOCALI / "strati.json"
    locali = leggi(registro)["strati"] if registro.exists() else []
    for strato in locali:
        verifica(not strato.get("pubblico"), f"{strato['id']}: strato pubblico nel catalogo locale")
        controlla_strato(strato, locale=True)

    percorsi = leggi(DATI / "percorsi.json")
    controlla_percorsi(percorsi, {s["id"] for s in catalogo["strati"]})
    foto = controlla_foto()
    passaggi, storici = controlla_temperatura(), controlla_storica()
    controlla_acqua()
    controlla_correnti()
    controlla_profondita()
    controlla_metodi()
    controlla_laser_fuori()
    controlla_batimetria()
    controlla_batimetria_mare()
    controlla_batimetria_largo()
    controlla_batimetria_completa()
    controlla_catalogo(catalogo)
    controlla_riva()
    controlla_costa()
    for strato in catalogo["strati"]:
        if strato.get("griglia") and strato.get("scarica", "").endswith(".tif"):
            controlla_valori(strato)
    controlla_burrasche(catalogo)
    controlla_versione(catalogo)
    controlla_fondale()
    controlla_toponimi()
    controlla_specie()
    controlla_pagina()

    dichiarati = CATALOGHI | {f for s in catalogo["strati"] for f in file_di(s)}
    dichiarati |= {t["scarica"] for t in catalogo["tabelle"]}
    pubblici = [f for f in SITO.rglob("*") if f.is_file() and not IGNORATI & set(f.relative_to(SITO).parts)]
    for f in pubblici:
        percorso = f.relative_to(SITO).as_posix()
        if percorso.startswith("dati/") and not percorso.startswith(CARTELLE):
            verifica(percorso in dichiarati, f"{percorso}: file pubblico non dichiarato in nessuno strato")
        verifica(f.stat().st_size < 20e6, f"{percorso}: file troppo grande per il sito")
        if f.suffix.lower() in TESTI and "vendor" not in f.parts:
            trovato = PRIVATO.search(f.read_text(encoding="utf-8", errors="replace"))
            verifica(not trovato, f"{percorso}: contiene un dato privato ({trovato and trovato.group(0)})")

    peso = sum(f.stat().st_size for f in pubblici) / 1e6
    print(f"{len(catalogo['strati'])} strati pubblici, {len(locali)} solo in locale,", end=" ")
    print(f"{len(percorsi)} percorsi, {passaggi} passaggi e {storici} storici, {foto} foto,", end=" ")
    print(f"{len(pubblici)} file, {peso:.1f} MB")
    print("\n".join(f"PROBLEMA  {p}" for p in problemi) or "Tutto a posto.")
    sys.exit(bool(problemi))


if __name__ == "__main__":
    main()
