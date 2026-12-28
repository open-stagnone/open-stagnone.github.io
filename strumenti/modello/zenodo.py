"""Scarica solo i file che servono dal pacchetto dell'Universita' di Palermo su Zenodo, senza prendere tutti i 579 MB.

Il pacchetto e' uno zip: si legge l'indice in fondo e poi soltanto i pezzi voluti, con richieste parziali.
Ogni file si confronta con l'impronta scritta nel suo MANIFEST.csv.

Uso: python zenodo.py        -> ingressi/palermo/
Fonte: https://doi.org/10.5281/zenodo.25524111, licenza CC BY 4.0
"""

import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path

INDIRIZZO = "https://zenodo.org/api/records/25529958/files/stagnone_paper1_package.zip/content"
DOVE = Path(__file__).resolve().parent / "ingressi" / "palermo"
RADICE = "zenodo_paper1/"
VOLUTI = [
    "model/REF/bathymetry_v04.xyz",
    "model/VEG/stagnone_trachytopes_v3.arl",
    "data/observed/wind_AE_10min_UTC.csv",
    "data/observed/wl_AltavilaEst_10min_UTC.csv",
    "data/observed/wl_BocaNord_10min_UTC.csv",
    "data/observed/wl_BocaSud_10min_UTC.csv",
    "data/observed/drifter_releases_Jul2025.csv",
    "data/observed/drifter_tracks_Jul2025.csv",
]
BLOCCO = 1 << 18


class Remoto(io.RawIOBase):
    """Un file in rete che si legge a pezzi, come se fosse sul disco."""

    def __init__(self, indirizzo):
        self.indirizzo, self.posto, self.blocchi = indirizzo, 0, {}
        self.lungo = int(self._chiedi(0, 0)[1].split("/")[1])

    def _chiedi(self, da, a):
        richiesta = urllib.request.Request(
            self.indirizzo, headers={"Range": f"bytes={da}-{a}", "User-Agent": "static-map-builder/1.0"}
        )
        with urllib.request.urlopen(richiesta, timeout=60) as r:
            return r.read(), r.headers["Content-Range"]

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.posto

    def seek(self, quanto, da=0):
        self.posto = {0: 0, 1: self.posto, 2: self.lungo}[da] + quanto
        return self.posto

    def read(self, quanti=-1):
        quanti = self.lungo - self.posto if quanti < 0 else min(quanti, self.lungo - self.posto)
        fuori = b""
        while len(fuori) < quanti:
            k, resto = divmod(self.posto, BLOCCO)
            if k not in self.blocchi:
                self.blocchi[k] = self._chiedi(k * BLOCCO, min((k + 1) * BLOCCO, self.lungo) - 1)[0]
            pezzo = self.blocchi[k][resto : resto + quanti - len(fuori)]
            fuori += pezzo
            self.posto += len(pezzo)
        return fuori


if __name__ == "__main__":
    DOVE.mkdir(parents=True, exist_ok=True)
    pacchetto = zipfile.ZipFile(Remoto(INDIRIZZO))
    elenco = pacchetto.read(RADICE + "MANIFEST.csv").decode().splitlines()[1:]
    impronte = {riga.split(",")[0]: riga.split(",")[2] for riga in elenco}
    for nome in VOLUTI:
        dati = pacchetto.read(RADICE + nome)
        if hashlib.sha256(dati).hexdigest() != impronte[nome]:
            raise SystemExit(f"{nome}: impronta diversa da quella del pacchetto")
        (DOVE / nome.split("/")[-1]).write_bytes(dati)
        print(f"{len(dati) / 1000:7.0f} kB  {nome}")
