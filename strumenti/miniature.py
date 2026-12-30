"""Immagini piccole del sito: un'anteprima per ogni strato e le foto dei percorsi guidati.

Le anteprime nascono dai dati veri, disegnati sopra il satellite, cosi' cambiano da sole quando cambia uno strato. Le
copertine dei percorsi vengono dal fondale, dalle mappe di temperatura, dal satellite e, per la foto di specie, da
Wikimedia Commons (i crediti sono in dati/foto/crediti.json).
"""

import csv
import json
import math
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
from PIL import Image, ImageDraw, ImageEnhance, ImageOps

QUI = Path(__file__).resolve().parent
SITO = QUI.parent
DATI = SITO / "dati"
LAVORO = QUI / "_lavoro"
MONDO = 20037508.342789244
LATO = 480
MISURA = 144
CENTRO, AMPIEZZA = (12.4610, 37.8680), 7000  # riquadro comune, in metri veri
RIQUADRI = {
    **{f"calore_{ora}": ((12.4520, 37.8720), 9000) for ora in ("mattina", "pomeriggio", "notte", "inverno")},
    "praterie": ((12.4600, 37.8690), 2600),
    "saline": ((12.4850, 37.8640), 2600),
    "batimetria": ((12.4610, 37.8560), 6400),
    "batimetria_mare": ((12.4370, 37.8850), 4600),
    "batimetria_largo": ((12.3950, 37.9250), 21000),
    "profondita": ((12.4590, 37.8480), 5200),
    "settori": ((12.4590, 37.8660), 12500),
    "punta": ((12.4437, 37.8182), 1650),
    "costa": ((12.4330, 37.8920), 2600),
    "riserva": ((12.4590, 37.8660), 12500),
    "natura2000": ((12.4590, 37.8660), 14000),
    "specie_sommerse": ((12.4590, 37.8620), 9000),
    "specie_uccelli": ((12.4590, 37.8620), 9000),
}
FOTO = "https://map.sitr.regione.sicilia.it/gis/rest/services/ortofoto/ortofoto_2013_25cm_sicilia/MapServer/export"


def metri(lon, lat):
    x = lon * MONDO / 180
    return x, math.asinh(math.tan(math.radians(lat))) * MONDO / math.pi


def riquadro(centro, ampiezza, rapporto=1.0):
    x, y = metri(*centro)
    mezzo = ampiezza / 2 / math.cos(math.radians(centro[1]))
    return x - mezzo, y - mezzo * rapporto, x + mezzo, y + mezzo * rapporto


def satellite(r):
    """Compone il riquadro dalle tessere dello sfondo."""
    z = 13
    passo = 2 * MONDO / 2**z
    x0, x1 = int((r[0] + MONDO) / passo), int((r[2] + MONDO) / passo)
    y0, y1 = int((MONDO - r[3]) / passo), int((MONDO - r[1]) / passo)
    tela = Image.new("RGB", ((x1 - x0 + 1) * 512, (y1 - y0 + 1) * 512), "#12384a")
    for i in range(x0, x1 + 1):
        for j in range(y0, y1 + 1):
            f = DATI / "sfondo" / str(z) / str(i) / f"{j}.webp"
            if f.exists():
                tessera = Image.open(f).convert("RGBA")
                tela.paste(tessera, ((i - x0) * 512, (j - y0) * 512), tessera)
    k = 512 / passo
    taglio = (
        (r[0] + MONDO - x0 * passo) * k,
        (MONDO - r[3] - y0 * passo) * k,
        (r[2] + MONDO - x0 * passo) * k,
        (MONDO - r[1] - y0 * passo) * k,
    )
    return tela.crop([round(v) for v in taglio]).resize((LATO, LATO), Image.LANCZOS)


def al_primo_zoom(valore):
    return valore[0][1] if isinstance(valore, list) else valore


def tinta(stile, proprieta):
    if "gradi" in stile:
        v = proprieta[stile["campo"]]
        scelta = [c for soglia, c in stile["gradi"] if v >= soglia * 0.6]
        return scelta[-1] if scelta else stile["gradi"][0][1]
    if "classi" in stile:
        return stile["classi"].get(proprieta[stile["campo"]], "#888888")
    return stile["colore"]


def opacita(stile, proprieta):
    v = al_primo_zoom(stile.get("riempi", 0.5))
    v = v.get(proprieta[stile["campo"]], 0.5) if isinstance(v, dict) else v
    return v if v > 0.3 else min(0.34, v * 1.6)


def colore(testo, alfa=1.0):
    if testo.startswith("rgba"):
        r, g, b, a = (float(v) for v in testo[5:-1].split(","))
        return int(r), int(g), int(b), int(a * 255)
    return (*(int(testo[i : i + 2], 16) for i in (1, 3, 5)), int(alfa * 255))


def disegna_forme(strato, r):
    stile = strato["stile"]
    velo = Image.new("RGBA", (LATO, LATO), (0, 0, 0, 0))
    k = LATO / (r[2] - r[0])

    def punti(linea):
        return [((x - r[0]) * k, (r[3] - y) * k) for x, y in linea.coords]

    g = gpd.read_file(SITO / strato["file"]).to_crs(3857)
    if stile["tipo"] == "punti":
        disegno = ImageDraw.Draw(velo)
        for x, y, v in zip(g.geometry.x, g.geometry.y, g[stile["campo"]]):
            a, b = (x - r[0]) * k, (r[3] - y) * k
            scelto = [c for soglia, c in stile["gradi"] if v >= soglia] or [stile["gradi"][0][1]]
            disegno.ellipse((a - 7, b - 7, a + 7, b + 7), fill=colore(scelto[-1]))
        return velo
    if stile["tipo"] != "circle":
        g = g.cx[r[0] : r[2], r[1] : r[3]]
    spesso = max(3, round(stile.get("spessore", 1) * 3))
    singole = g.explode(index_parts=False).explode(index_parts=False)
    singole = singole[
        singole.geom_type == {"circle": "Point", "line": "LineString"}.get(stile["tipo"], "Polygon")
    ]
    for elemento in singole.itertuples():
        proprieta = elemento._asdict()
        forma = elemento.geometry
        pezzo = Image.new("RGBA", (LATO, LATO), (0, 0, 0, 0))
        d = ImageDraw.Draw(pezzo)
        if stile["tipo"] == "circle":
            x, y = (forma.x - r[0]) * k, (r[3] - forma.y) * k
            d.ellipse((x - 34, y - 34, x + 34, y + 34), fill="white")
            d.ellipse((x - 24, y - 24, x + 24, y + 24), fill=colore(stile["colore"]))
        elif stile["tipo"] == "line":
            d.line(
                punti(forma),
                fill=colore(tinta(stile, proprieta)),
                width=5 if "gradi" in stile else 12,
                joint="curve",
            )
        else:
            d.polygon(punti(forma.exterior), fill=colore(tinta(stile, proprieta), opacita(stile, proprieta)))
            for buco in forma.interiors:
                d.polygon(punti(buco), fill=(0, 0, 0, 0))
            contorni = stile.get("contorni")
            bordo = contorni[proprieta[stile["campo"]]] if contorni else stile.get("contorno")
            if bordo and strato["id"] not in ("praterie", "habitat"):
                d.line(punti(forma.exterior), fill=colore(bordo), width=spesso * 2, joint="curve")
        velo.alpha_composite(pezzo)
    return velo


def disegna_mappa(strato, r):
    angoli = [metri(*a) for a in strato["angoli"]]
    x0, y1 = min(a[0] for a in angoli), max(a[1] for a in angoli)
    x1, y0 = max(a[0] for a in angoli), min(a[1] for a in angoli)
    k = LATO / (r[2] - r[0])
    immagine = Image.open(SITO / strato["file"]).convert("RGBA")
    immagine = immagine.resize((max(1, round((x1 - x0) * k)), max(1, round((y1 - y0) * k))), Image.LANCZOS)
    velo = Image.new("RGBA", (LATO, LATO), (0, 0, 0, 0))
    velo.paste(immagine, (round((x0 - r[0]) * k), round((r[3] - y1) * k)), immagine)
    return velo


def anteprime(registro, cartella):
    if not registro.exists():
        return 0
    contenuto = json.loads(registro.read_text(encoding="utf-8"))
    cartella.mkdir(exist_ok=True)
    for strato in contenuto["strati"]:
        r = riquadro(*RIQUADRI.get(strato["id"], (CENTRO, AMPIEZZA)))
        tela = ImageEnhance.Brightness(satellite(r)).enhance(0.86).convert("RGBA")
        if strato["tipo"] == "raster":
            tela.alpha_composite(disegna_mappa(strato, r))
        elif strato["tipo"] == "geojson":
            tela.alpha_composite(disegna_forme(strato, r))
        else:
            d = ImageDraw.Draw(tela)
            for k in range(7):  # scie stilizzate per le correnti
                y = 70 + k * 56
                onda = [(60 + t * 6, y + 20 * math.sin(t / 9 + k)) for t in range(60)]
                d.line(onda, fill=(255, 255, 255, 235), width=9, joint="curve")
        tela.convert("RGB").resize((MISURA, MISURA), Image.LANCZOS).save(
            cartella / f"{strato['id']}.webp", quality=82
        )
    return len(contenuto["strati"])


def ritaglio(centro, larghezza, misura):
    """Un pezzo del fondale gia' pronto nel sito, dalle tessere a 47 centimetri; trasparente dove c'e' terra."""
    z, lato = 18, 256
    passo = 2 * MONDO / 2**z / lato
    x, y = metri(*centro)
    mezzo = larghezza / 2 / math.cos(math.radians(centro[1]))
    colonne = [(x - mezzo + MONDO) / passo, (x + mezzo + MONDO) / passo]
    alto = mezzo * misura[1] / misura[0]
    righe = [(MONDO - y - alto) / passo, (MONDO - y + alto) / passo]
    i0, i1, j0, j1 = (int(v // lato) for v in (*colonne, *righe))
    tela = Image.new("RGBA", ((i1 - i0 + 1) * lato, (j1 - j0 + 1) * lato))
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            f = DATI / "fondale" / str(z) / str(i) / f"{j}.webp"
            if f.exists():
                tela.paste(Image.open(f).convert("RGBA"), ((i - i0) * lato, (j - j0) * lato))
    taglio = [colonne[0] - i0 * lato, righe[0] - j0 * lato, colonne[1] - i0 * lato, righe[1] - j0 * lato]
    return tela.resize(misura, Image.LANCZOS, box=taglio)


def foto_aerea(centro, larghezza, misura):
    """Ritaglio della foto regionale 2012-2013, con i suoi colori."""
    r = riquadro(centro, larghezza, misura[1] / misura[0])
    memoria = LAVORO / f"foto_{centro[0]}_{centro[1]}_{larghezza}_{misura[0]}.jpg"
    if not memoria.exists():
        domanda = {
            "bbox": ",".join(map(str, r)),
            "bboxSR": 3857,
            "imageSR": 3857,
            "format": "jpg",
            "f": "image",
        }
        domanda["size"] = f"{misura[0]},{misura[1]}"
        memoria.write_bytes(scarica(f"{FOTO}?{urllib.parse.urlencode(domanda)}"))
    return Image.open(memoria).convert("RGB")


def isola(centro, larghezza, misura):
    """Terra dalla foto aerea, un poco piu' viva, e attorno il fondale."""
    rosso, verde, blu = foto_aerea(centro, larghezza, misura).split()
    terra = Image.merge("RGB", [rosso, verde, blu.point(lambda v: v * 0.9)])  # la foto tira al viola
    terra = ImageEnhance.Contrast(ImageEnhance.Color(terra).enhance(1.12)).enhance(1.06)
    terra = terra.convert("RGBA")
    terra.alpha_composite(ritaglio(centro, larghezza, misura))
    return terra


def scarica(indirizzo):
    richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "static-map-builder/1.0"})
    return urllib.request.urlopen(richiesta, timeout=50).read()


def fenicotteri():
    """La stessa foto della scheda del fenicottero, presa piu' grande da Wikimedia Commons."""
    memoria = LAVORO / "fenicotteri.jpg"
    if not memoria.exists():
        with open(QUI / "foto_specie.csv", encoding="utf-8") as f:
            riga = next(r for r in csv.DictReader(f) if r["specie"] == "Phoenicopterus roseus")
        memoria.write_bytes(scarica(riga["immagine"].split("?")[0].replace("/500px-", "/960px-")))
    return Image.open(memoria).convert("RGB")


def calore(misura):
    """La mappa del pomeriggio sul satellite, nel formato delle copertine."""
    strato = next(
        s
        for s in json.loads((DATI / "strati.json").read_text("utf-8"))["strati"]
        if s["id"] == "calore_pomeriggio"
    )
    r = riquadro((12.4640, 37.8760), 7600)
    tela = ImageEnhance.Brightness(satellite(r)).enhance(0.8).convert("RGBA")
    tela.alpha_composite(disegna_mappa(strato, r))
    return ImageOps.fit(tela.convert("RGB"), misura, Image.LANCZOS)


def percorsi():
    cartella = SITO / "grafica" / "percorsi"
    cartella.mkdir(parents=True, exist_ok=True)
    apertura = ritaglio((12.46325, 37.87475), 520, (1100, 860)).convert("RGB")
    apertura.save(SITO / "grafica" / "atolli.webp", quality=82, method=6)
    aerea = isola((12.4689, 37.8690), 1150, (960, 960)).convert("RGB").resize((160, 160), Image.LANCZOS)
    aerea.save(SITO / "grafica" / "foto-aerea.webp", quality=80, method=6)
    misura = (480, 540)
    copertine = {
        "atolli": ritaglio((12.46378, 37.87492), 150, misura),
        "calore": calore(misura),
        "ricambio": isola((12.46040, 37.90335), 800, (960, 1080)),  # la Bocca Nord
        "natura": ImageOps.fit(fenicotteri(), misura, Image.LANCZOS, centering=(0.36, 0.3)),
    }
    for nome, immagine in copertine.items():
        immagine.convert("RGB").resize(misura, Image.LANCZOS).save(
            cartella / f"{nome}.webp", quality=80, method=6
        )
    return len(copertine)


if __name__ == "__main__":
    pubbliche = anteprime(DATI / "strati.json", DATI / "miniature")
    locali = anteprime(DATI / "da_autorizzare" / "strati.json", DATI / "da_autorizzare" / "miniature")
    print(pubbliche, "anteprime pubbliche,", locali, "solo in locale,", percorsi(), "copertine dei percorsi")
