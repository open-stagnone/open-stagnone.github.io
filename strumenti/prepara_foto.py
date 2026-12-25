"""Foto delle specie: scarica quelle elencate in foto_specie.csv, le riduce e scrive autori e licenze.

Per cambiare una foto si modifica la riga del CSV. Valgono solo pubblico dominio, CC0, CC BY e CC BY-SA. Le foto CC BY-SA
ridotte e ritagliate restano sotto la loro licenza. Dopo questo script va lanciato prepara_specie.py.
"""

import csv
import hashlib
import io
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageOps

QUI = Path(__file__).resolve().parent
FOTO = QUI.parent / "dati" / "foto"
MEMORIA = QUI / "_lavoro" / "foto"
MISURA = (480, 360)


def originale(indirizzo):
    f = MEMORIA / f"{hashlib.md5(indirizzo.encode()).hexdigest()}.img"
    if not f.exists():
        richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "static-map-builder/1.0"})
        f.write_bytes(urllib.request.urlopen(richiesta, timeout=40).read())
    return f.read_bytes()


def prepara(riga):
    nome = riga["specie"].lower().replace(" ", "-") + ".webp"
    try:
        immagine = ImageOps.exif_transpose(Image.open(io.BytesIO(originale(riga["immagine"])))).convert("RGB")
    except OSError as errore:
        print("saltata", riga["specie"], errore)
        return None
    ritaglio = ImageOps.fit(immagine, MISURA, Image.LANCZOS, centering=(0.5, 0.38))
    ritaglio.save(FOTO / nome, quality=70, method=6)
    return riga["specie"], [nome, riga["autore"], riga["licenza"], riga["pagina"]]


def main():
    FOTO.mkdir(exist_ok=True)
    MEMORIA.mkdir(parents=True, exist_ok=True)
    with open(QUI / "foto_specie.csv", encoding="utf-8") as f:
        righe = list(csv.DictReader(f))
    with ThreadPoolExecutor(6) as insieme:
        fatte = dict(filter(None, insieme.map(prepara, righe)))
    (FOTO / "crediti.json").write_text(json.dumps(fatte, ensure_ascii=False, indent=0), encoding="utf-8")
    tenute = {v[0] for v in fatte.values()} | {"crediti.json"}
    for f in FOTO.iterdir():
        if f.name not in tenute:
            f.unlink()
    peso = sum(f.stat().st_size for f in FOTO.iterdir()) / 1e6
    print(len(fatte), "foto,", round(peso, 1), "MB")


if __name__ == "__main__":
    main()
