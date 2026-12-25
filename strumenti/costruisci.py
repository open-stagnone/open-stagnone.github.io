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

import numpy as np
import rasterio as rio

import raster_web

QUI = Path(__file__).resolve().parent
SITO = QUI.parent
DATI = SITO / "dati"
CONTRIBUTI = SITO / "contributi"
LOCALI = DATI / "da_autorizzare"  # strati in preparazione: si vedono solo in locale e sono esclusi da git
FORMATI = {".geojson": "GeoJSON", ".tif": "GeoTIFF", ".csv": "CSV", ".json": "JSON"}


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
        griglia = d.transform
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
    )
    strato["legenda"]["colori"] = fatto.pop("colori")
    strato["legenda"]["intervallo"] = [mappa["minimo"], mappa["massimo"]]
    strato.update(fatto)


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


def percorsi(strati):
    voci = tomllib.loads((QUI / "percorsi.toml").read_text(encoding="utf-8"))["percorso"]
    noti = {s["id"] for s in strati}
    for percorso in voci:
        for tappa in percorso["tappa"]:
            ignoti = set(tappa.get("strati", [])) - noti
            if ignoti:
                raise SystemExit(f"percorsi.toml, {percorso['id']}: strati inesistenti {sorted(ignoti)}")
        percorso["tappe"] = percorso.pop("tappa")
    scrivi(DATI / "percorsi.json", voci)
    return len(voci)


def main():
    catalogo = tomllib.loads((QUI / "strati.toml").read_text(encoding="utf-8"))
    catalogo["centro"] = list(raster_web.CENTRO)
    catalogo["famiglie"] = catalogo.pop("famiglia", [])
    catalogo["tabelle"] = catalogo.pop("tabella", [])
    for tabella in catalogo["tabelle"]:
        descrivi_file(tabella)
    strati = catalogo.pop("strato")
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
    scrivi(DATI / "strati.json", catalogo)
    aggiorna_locali()

    peso = sum(f.stat().st_size for f in DATI.rglob("*") if f.is_file() and LOCALI not in f.parents)
    print(len(strati), "strati:", ", ".join(s["id"] for s in strati))
    print(toponimi(), "nomi di luoghi,", percorsi(strati), "percorsi")
    print(f"Peso dei dati pubblici: {peso / 1e6:.1f} MB. Ora lancia miniature.py e controlla.py.")


if __name__ == "__main__":
    main()
