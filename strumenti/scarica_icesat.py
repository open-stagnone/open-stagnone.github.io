"""Profondita' misurate dal laser ICESat-2 della NASA: i punti di ogni passaggio sulla laguna, dal 2018 a oggi.

Prodotto ATL24, versione 3, dell'archivio NSIDC. I dati sono liberi, ma serve un account gratuito NASA Earthdata
(https://urs.earthdata.nasa.gov) con nome e password nel file .netrc della propria cartella utente. Ogni file pesa da 100 a
300 MB: se ne legge soltanto il pezzo sulla laguna, qualche megabyte. Si scarica solo quello che manca.

Oltre a requisiti.txt servono h5py e requests.

    python scarica_icesat.py
"""

import io
import json
import re
import urllib.request
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import h5py
import numpy as np
import requests

from scarica_landsat import esegui

LAVORO = Path(__file__).resolve().parent / "_lavoro" / "icesat"
CATALOGO = "https://cmr.earthdata.nasa.gov/search/granules.json"
AGENTE = {"User-Agent": "static-map-builder/1.0"}
OVEST, SUD, EST, NORD = 12.425, 37.805, 12.495, 37.915
FASCI = ("gt1l", "gt1r", "gt2l", "gt2r", "gt3l", "gt3r")
CAMPI = {
    "lat_ph": "lat",
    "lon_ph": "lon",
    "class_ph": "classe",
    "confidence": "fiducia",
    "ortho_h": "quota",
    "surface_h": "superficie",
    "sigma_tvu": "errore",
    "quality_ph": "qualita",
    "night_flag": "notte",
    "delta_time": "tempo",
}
BLOCCO = 2**20
INTORNO = 60000  # punti: la laguna e' lunga 12 chilometri, circa 20.000 punti


class Remoto(io.RawIOBase):
    """Un file in rete letto a blocchi, solo dove serve."""

    def __init__(self, indirizzo):
        self.sessione, self.posto, self.blocchi = requests.Session(), 0, {}
        self.sessione.headers.update(AGENTE)
        # La NASA riconosce l'utente dal .netrc e risponde con un indirizzo firmato, che vale per un'ora.
        prima = self.sessione.get(indirizzo, headers={"Range": "bytes=0-0"}, timeout=60)
        prima.raise_for_status()
        self.indirizzo, self.lungo = prima.url, int(prima.headers["Content-Range"].split("/")[1])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.posto

    def seek(self, dove, da=0):
        self.posto = dove + (0, self.posto, self.lungo)[da]
        return self.posto

    def blocco(self, n):
        if n not in self.blocchi:
            tratto = f"bytes={n * BLOCCO}-{min(self.lungo, (n + 1) * BLOCCO) - 1}"
            for prova in range(4):
                try:
                    r = self.sessione.get(self.indirizzo, headers={"Range": tratto}, timeout=30)
                    r.raise_for_status()
                    break
                except requests.RequestException:
                    if prova == 3:
                        raise
            self.blocchi[n] = r.content
        return self.blocchi[n]

    def readinto(self, uscita):
        fine = min(self.posto + len(uscita), self.lungo)
        dati = b"".join(self.blocco(n) for n in range(self.posto // BLOCCO, (fine - 1) // BLOCCO + 1))
        inizio = self.posto % BLOCCO
        letti = dati[inizio : inizio + fine - self.posto]
        uscita[: len(letti)] = letti
        self.posto = fine
        return len(letti)


def cerca():
    """I file che passano sulla laguna, uno per orbita."""
    domanda = f"{CATALOGO}?short_name=ATL24&version=003&bounding_box={OVEST},{SUD},{EST},{NORD}&page_size=500"
    richiesta = urllib.request.Request(domanda, headers=AGENTE)
    voci = json.loads(urllib.request.urlopen(richiesta, timeout=40).read())["feed"]["entry"]
    trovati = {}
    for voce in voci:
        indirizzo = next(l["href"] for l in voce["links"] if re.match(r"https.*\.h5$", l["href"]))
        trovati[Path(indirizzo).stem] = indirizzo
    return trovati


def striscia(latitudini):
    """Primo e ultimo punto fra le due latitudini.

    Lungo l'orbita la latitudine cambia a ritmo quasi costante: si va dove dovrebbe essere la laguna, in proporzione, e si
    stringe finche' il tratto e' abbastanza corto da leggerlo intero.
    """
    a, b = 0, len(latitudini) - 1
    prima, dopo, centro = latitudini[a], latitudini[b], (SUD + NORD) / 2
    if not min(prima, dopo) < centro < max(prima, dopo):
        return 0, 0
    giro = 0
    while b - a > 2 * INTORNO:
        parte = (centro - prima) / (dopo - prima) if giro % 3 else 0.5
        m = a + int((b - a) * min(max(parte, 0.02), 0.98))
        qui = latitudini[m]
        if (qui < centro) == (prima < centro):
            a, prima = m, qui
        else:
            b, dopo = m, qui
        giro += 1
    a, b = max(0, a - INTORNO), min(len(latitudini), b + INTORNO)
    dentro = np.flatnonzero((latitudini[a:b] > SUD) & (latitudini[a:b] < NORD))
    return (a + dentro[0], a + dentro[-1] + 1) if len(dentro) else (0, 0)


def scarica(nome, indirizzo):
    righe = []
    with h5py.File(Remoto(indirizzo), "r") as d:
        for k, fascio in enumerate(FASCI):
            if fascio not in d or "lat_ph" not in d[fascio] or not len(d[fascio]["lat_ph"]):
                continue
            g = d[fascio]
            a, b = striscia(g["lat_ph"])
            if b - a < 10:
                continue
            if not OVEST < g["lon_ph"][(a + b) // 2] < EST:
                continue
            pezzo = {breve: g[campo][a:b] for campo, breve in CAMPI.items()}
            righe.append(pezzo | {"fascio": np.full(b - a, k, "i1")})
    unite = {c: np.concatenate([r[c] for r in righe]) for c in righe[0]} if righe else {}
    provvisorio = LAVORO / f"{nome}.tmp.npz"
    np.savez_compressed(provvisorio, **unite)
    provvisorio.replace(LAVORO / f"{nome}.npz")
    return nome, len(unite.get("lat", ()))


def main():
    LAVORO.mkdir(parents=True, exist_ok=True)
    trovati = cerca()
    mancano = {n: i for n, i in trovati.items() if not (LAVORO / f"{n}.npz").exists()}
    print(f"passaggi {len(trovati)}, da scaricare {len(mancano)}", flush=True)
    with ProcessPoolExecutor(8) as gruppo:
        for fatto in as_completed([gruppo.submit(scarica, n, i) for n, i in mancano.items()]):
            print(*fatto.result(), "punti", flush=True)


if __name__ == "__main__":
    esegui(main)
