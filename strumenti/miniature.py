"""Immagini piccole del sito: un'anteprima per ogni strato e le foto dei percorsi guidati.

Le anteprime nascono dai dati veri, disegnati sopra il satellite, cosi' cambiano da sole quando cambia uno strato. Le foto
dei percorsi sono ritagli della foto aerea 2012-2013 della Regione Siciliana (CC BY 4.0), con il contrasto aumentato.
"""

import io
import json
import math
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageOps
from scipy.ndimage import gaussian_filter

QUI = Path(__file__).resolve().parent
SITO = QUI.parent
DATI = SITO / "dati"
LAVORO = QUI / "_lavoro"
MONDO = 20037508.342789244
LATO = 480
MISURA = 144
CENTRO, AMPIEZZA = (12.4610, 37.8680), 7000  # riquadro comune, in metri veri
RIQUADRI = {
    "praterie": ((12.4600, 37.8690), 2600),
    "saline": ((12.4850, 37.8640), 2600),
    "siti_storici": ((12.4684, 37.8672), 1500),
    "isole": ((12.4560, 37.8700), 8200),
    "ingressi": ((12.4560, 37.8700), 10000),
    "balneazione": ((12.4560, 37.8550), 12500),
    "riserva": ((12.4590, 37.8660), 12500),
    "natura2000": ((12.4590, 37.8660), 14000),
    "specie_celle": ((12.4590, 37.8600), 8000),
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
            d.line(punti(forma), fill=colore(stile["colore"]), width=12, joint="curve")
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


def foto_aerea(centro, larghezza, misura, contrasto):
    """Ritaglio della foto regionale, con i colori distesi per leggere meglio il fondale."""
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
        richiesta = urllib.request.Request(
            f"{FOTO}?{urllib.parse.urlencode(domanda)}", headers={"User-Agent": "static-map-builder/1.0"}
        )
        memoria.write_bytes(urllib.request.urlopen(richiesta, timeout=50).read())
    a = np.asarray(Image.open(io.BytesIO(memoria.read_bytes())).convert("RGB")).astype(float)
    if contrasto:
        a = gaussian_filter(a, (1.3, 1.3, 0))  # il contrasto aumentato mostrerebbe la grana della foto
        basso, alto = np.percentile(a, [0.4, 99.7], axis=(0, 1))
        disteso = np.clip((a - basso) / (alto - basso), 0, 1) ** 0.92
        # Il rosso, che l'acqua assorbe, si tiene basso: resta un azzurro naturale.
        disteso *= np.array([0.66, 0.92, 0.97])
        a = a * (1 - contrasto) + disteso * 255 * contrasto
    return Image.fromarray(a.clip(0, 255).astype("u1"))


def percorsi():
    cartella = SITO / "grafica" / "percorsi"
    cartella.mkdir(parents=True, exist_ok=True)
    atolli = foto_aerea((12.4632, 37.8749), 520, (1600, 1000), 0.85)
    atolli.resize((960, 600), Image.LANCZOS).save(SITO / "grafica" / "atolli.webp", quality=82, method=6)
    piccole = {
        "atolli": foto_aerea((12.46385, 37.87492), 190, (600, 600), 0.9),
        "mozia": foto_aerea((12.4662, 37.8651), 330, (600, 600), 0),
        "natura": ImageOps.fit(
            Image.open(DATI / "foto" / "phoenicopterus-roseus.webp"), (400, 400), centering=(0.42, 0.3)
        ),
        "calore": Image.open(DATI / "miniature" / "calore_mattina.webp"),
    }
    for nome, immagine in piccole.items():
        immagine.convert("RGB").resize((192, 192), Image.LANCZOS).save(cartella / f"{nome}.webp", quality=82)
    return len(piccole)


if __name__ == "__main__":
    pubbliche = anteprime(DATI / "strati.json", DATI / "miniature")
    locali = anteprime(DATI / "da_autorizzare" / "strati.json", DATI / "da_autorizzare" / "miniature")
    print(pubbliche, "anteprime pubbliche,", locali, "solo in locale,", percorsi(), "foto dei percorsi")
