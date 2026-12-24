"""Assembla Open Stagnone: disegna le mappe a colori e scrive il catalogo dati/strati.json.

Le descrizioni degli strati stanno in strati.toml. Si rilancia ogni volta che cambia un dato.
"""

import json
import tomllib
from pathlib import Path

import numpy as np
import rasterio as rio

import raster_web

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
CONTRIBUTI = QUI.parent / "contributi"
LOCALI = DATI / "da_autorizzare"  # strati in preparazione: si vedono solo in locale e sono esclusi da git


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
    )
    strato["legenda"]["colori"] = fatto.pop("colori")
    strato.update(fatto)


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


def main():
    catalogo = tomllib.loads((QUI / "strati.toml").read_text(encoding="utf-8"))
    catalogo["centro"] = list(raster_web.CENTRO)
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
    catalogo["strati"] = strati
    scrivi(DATI / "strati.json", catalogo)
    aggiorna_locali()

    peso = sum(f.stat().st_size for f in DATI.rglob("*") if f.is_file() and LOCALI not in f.parents)
    print(len(strati), "strati:", ", ".join(s["id"] for s in strati))
    print(f"Peso dei dati pubblici: {peso / 1e6:.1f} MB. Ora lancia controlla.py.")


if __name__ == "__main__":
    main()
