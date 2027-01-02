"""Foto delle specie: scarica quelle elencate in foto_specie.csv, le riduce e scrive autori e licenze.

Per cambiare una foto si modifica la riga del CSV. Valgono solo pubblico dominio, CC0, CC BY e CC BY-SA. Le foto CC BY-SA
ridotte e ritagliate restano sotto la loro licenza. Dopo questo script va lanciato prepara_specie.py.
"""

import csv
import hashlib
import io
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageOps

QUI = Path(__file__).resolve().parent
FOTO = QUI.parent / "dati" / "foto"
MEMORIA = QUI / "_lavoro" / "foto"
STATO = MEMORIA / "stato.json"
MISURA = (480, 360)
USER_AGENT = "OpenStagnone/0.28 (https://open-stagnone.github.io)"


def originale(indirizzo):
    f = MEMORIA / f"{hashlib.md5(indirizzo.encode()).hexdigest()}.img"
    if not f.exists():
        ultimo = None
        for tentativo in range(4):
            try:
                richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": USER_AGENT})
                dati = urllib.request.urlopen(richiesta, timeout=40).read()
                f.write_bytes(dati)
                return dati
            except (urllib.error.URLError, TimeoutError, OSError) as errore:
                ultimo = errore
                if tentativo < 3:
                    time.sleep(1.5 * (tentativo + 1))
        raise RuntimeError(f"download fallito per {indirizzo}: {ultimo}") from ultimo
    return f.read_bytes()


def prepara(riga, esistenti, stato, forza=False):
    specie = riga["specie"]
    nome = specie.lower().replace(" ", "-") + ".webp"
    destinazione = FOTO / nome
    credito_prec = esistenti.get(specie)
    invariata = (
        not forza
        and destinazione.is_file()
        and credito_prec is not None
        and credito_prec[0] == nome
        and credito_prec[3] == riga["pagina"]
        and (specie not in stato or stato[specie] == riga["immagine"])
    )
    if not invariata:
        try:
            immagine = ImageOps.exif_transpose(Image.open(io.BytesIO(originale(riga["immagine"])))).convert("RGB")
        except Exception as errore:
            raise RuntimeError(f"foto non valida per {specie} ({riga['immagine']}): {errore}") from errore
        ritaglio = ImageOps.fit(immagine, MISURA, Image.LANCZOS, centering=(0.5, 0.38))
        ritaglio.save(destinazione, quality=70, method=6)
    return specie, [nome, riga["autore"], riga["licenza"], riga["pagina"]], riga["immagine"], not invariata


def main():
    forza = "--forza" in sys.argv[1:]
    FOTO.mkdir(exist_ok=True)
    MEMORIA.mkdir(parents=True, exist_ok=True)
    crediti_file = FOTO / "crediti.json"
    esistenti = json.loads(crediti_file.read_text(encoding="utf-8")) if crediti_file.exists() else {}
    stato = json.loads(STATO.read_text(encoding="utf-8")) if STATO.exists() else {}
    with open(QUI / "foto_specie.csv", encoding="utf-8") as f:
        righe = list(csv.DictReader(f))
    with ThreadPoolExecutor(6) as insieme:
        risultati = list(insieme.map(lambda r: prepara(r, esistenti, stato, forza=forza), righe))
    fatte = {sp: cr for sp, cr, _, _ in risultati}
    nuovo_stato = {sp: img for sp, _, img, _ in risultati}
    nuove = sum(1 for *_, scaricata in risultati if scaricata)
    crediti_file.write_text(json.dumps(fatte, ensure_ascii=False, indent=0), encoding="utf-8")
    STATO.write_text(json.dumps(nuovo_stato, ensure_ascii=False, indent=0), encoding="utf-8")
    tenute = {v[0] for v in fatte.values()} | {"crediti.json"}
    for f in FOTO.iterdir():
        if f.name not in tenute:
            f.unlink()
    peso = sum(f.stat().st_size for f in FOTO.iterdir()) / 1e6
    print(f"{len(fatte)} foto ({nuove} aggiornate, {len(fatte) - nuove} invariate), {peso:.1f} MB")


if __name__ == "__main__":
    main()
