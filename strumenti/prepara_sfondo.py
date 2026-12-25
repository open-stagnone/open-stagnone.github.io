"""Sfondo della mappa: satellite dell'estate 2026 in tessere e maschera per la foto aerea della Regione.

    python prepara_sfondo.py satellite     unisce le due orbite, regola i colori e scrive dati/sfondo/{z}/{x}/{y}.webp
    python prepara_sfondo.py maschera      scrive dati/sfondo/maschera.png, dove la foto aerea 2012-2013 ha dati e dove
                                           c'e' acqua, e dati/sfondo/acqua.webp, il colore medio dell'acqua

La foto aerea non si copia: il sito la chiede al servizio pubblico della Regione Siciliana quando ci si avvicina, e la
maschera toglie il bianco dove il volo finisce, sfumando il bordo.
"""

import io
import math
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio as rio
from affine import Affine
from PIL import Image
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject
from scipy.ndimage import (
    binary_closing,
    binary_erosion,
    binary_fill_holes,
    binary_opening,
    distance_transform_edt,
    gaussian_filter,
    label,
)

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
SFONDO = DATI / "sfondo"
X0, Y1, CELLA = 261000, 4210000, 10  # stessa griglia di scarica_sentinel.py
ZOOM = range(9, 14)
LATO = 512
MONDO = 20037508.342789244
FOTO = (
    "https://map.sitr.regione.sicilia.it/gis/rest/services/ortofoto/ortofoto_2013_25cm_sicilia/MapServer/tile"
)
RIQUADRO_FOTO = (12.405, 37.786, 12.522, 37.927)
ZOOM_FOTO = 15


# ---------- satellite ----------


def terre_e_vasche(forma, rientro=25):
    """Isole, ristrette di qualche metro, e saline: li' il riflesso del sole non si corregge."""
    forme = []
    for nome, margine in (("isole", -rientro), ("saline", 0)):
        ristrette = gpd.read_file(DATI / f"{nome}.geojson").to_crs(32633).geometry.buffer(margine)
        forme += [f for f in ristrette if not f.is_empty]
    griglia = Affine(CELLA, 0, X0, 0, -CELLA, Y1)
    return rasterize(forme, out_shape=forma, transform=griglia, fill=0, default_value=1).astype(bool)


def unisci():
    limpida = np.load(QUI / "_lavoro/sentinel_1000.npy")
    larga = np.load(QUI / "_lavoro/sentinel_1010.npy")
    valida = np.isfinite(limpida).all(0)
    dal_bordo = distance_transform_edt(valida)
    terra = gaussian_filter((((larga[0] - larga[2]) > 260) | (larga[0] > 1100)).astype("f4"), 1)
    terra = np.maximum(terra, terre_e_vasche(valida.shape))
    # In mare il rosso e' quasi nullo: il suo eccesso e' riflesso del sole e si toglie da tutte le bande.
    mare = (terra < 0.05) & valida & (dal_bordo > 80)
    fondo = float(np.median(limpida[0][mare]))
    riflesso = larga[0] - fondo
    corretta = [np.minimum(larga[0] - np.maximum(gaussian_filter(riflesso, 1.5), 0), fondo + 60)]
    for b in (1, 2):
        scarto = (larga[b] - limpida[b])[mare]
        pendenza = np.polyfit(riflesso[mare][::50], scarto[::50], 1)[0]
        resto = np.median(scarto - pendenza * riflesso[mare])
        corretta.append(larga[b] - pendenza * np.maximum(gaussian_filter(riflesso, 1.5), 0) - resto)
    corretta = np.where(terra > 0.5, larga, np.stack(corretta))
    peso = np.clip((dal_bordo - 70) / 160, 0, 1)
    peso = peso * peso * (3 - 2 * peso)
    return np.where(valida, np.nan_to_num(limpida), 0) * peso + corretta * (1 - peso)


def colora(bande):
    """Curve diverse per acqua e terra: l'acqua schiarita per leggere i fondali, la terra smorzata."""
    rosso, verde, blu = (np.clip(b, 0, None) for b in bande)
    acqua = np.clip(1 - (rosso - 330) / 420, 0, 1) * np.clip((verde * 1.25 - rosso) / 150, 0, 1)
    acqua = gaussian_filter(acqua, 0.8)

    def curva(x, basso, alto, gamma):
        return np.clip((x - basso) / (alto - basso), 0, 1) ** gamma

    mare = np.stack(
        [curva(rosso, 125, 1500, 0.80), curva(verde, 120, 1350, 0.70), curva(blu, 105, 1250, 0.70)]
    )
    terra = np.stack(
        [curva(rosso, 120, 3700, 0.62), curva(verde, 150, 3300, 0.62), curva(blu, 130, 3000, 0.66)]
    )
    colori = mare * acqua + terra * (1 - acqua)
    luce = (colori * np.array([0.3, 0.59, 0.11])[:, None, None]).sum(0)
    colori = luce + (colori - luce) * (1.02 * acqua + 0.90 * (1 - acqua))
    return np.clip(colori, 0, 1)


def salva_geotiff(colori):
    """La stessa immagine da scaricare e aprire in un GIS, con le piramidi per scorrerla in fretta."""
    f = DATI / "geotiff" / "satellite_estate_2026.tif"
    opzioni = dict(driver="GTiff", count=3, dtype="uint8", crs="EPSG:32633", tiled=True, compress="jpeg")
    opzioni |= dict(photometric="ycbcr", jpeg_quality=88, height=colori.shape[1], width=colori.shape[2])
    with rio.open(f, "w", transform=Affine(CELLA, 0, X0, 0, -CELLA, Y1), **opzioni) as d:
        d.write((colori * 255).round().astype("u1"))
        d.update_tags(
            fonte="Contiene dati Copernicus Sentinel modificati, 2026", licenza="CC BY 4.0, Open Stagnone"
        )
        d.build_overviews([2, 4, 8, 16], Resampling.average)
    print("geotiff", round(f.stat().st_size / 1e6, 1), "MB")


def satellite():
    colori = colora(unisci())
    salva_geotiff(colori)
    ny, nx = colori.shape[1:]
    da_bordo = np.minimum.reduce(
        [
            np.broadcast_to(np.arange(nx), (ny, nx)),
            np.broadcast_to(np.arange(nx)[::-1], (ny, nx)),
            np.broadcast_to(np.arange(ny)[:, None], (ny, nx)),
            np.broadcast_to(np.arange(ny)[::-1, None], (ny, nx)),
        ]
    )
    copertura = np.clip(da_bordo / 150, 0, 1)  # bordo sfumato in un chilometro e mezzo
    piani = np.concatenate([colori * 255, (copertura * 255)[None]]).astype("f4")
    griglia = Affine(CELLA, 0, X0, 0, -CELLA, Y1)
    lon, lat = zip(*[(12.28, 37.69), (12.66, 38.03)])
    lavori = []
    for z in ZOOM:
        lato = 2 * MONDO / 2**z
        x0, x1 = (int((v + 180) / 360 * 2**z) for v in lon)
        y1, y0 = (int((1 - math.asinh(math.tan(math.radians(v))) / math.pi) / 2 * 2**z) for v in lat)
        nx_, ny_ = x1 - x0 + 1, y1 - y0 + 1
        arrivo = np.zeros((4, ny_ * LATO, nx_ * LATO), "f4")
        passo = lato / LATO
        destinazione = Affine(passo, 0, x0 * lato - MONDO, 0, -passo, MONDO - y0 * lato)
        metodo = Resampling.cubic if passo < 12 else Resampling.average
        reproject(
            piani,
            arrivo,
            src_transform=griglia,
            src_crs=32633,
            dst_transform=destinazione,
            dst_crs=3857,
            resampling=metodo,
        )
        arrivo = np.clip(arrivo, 0, 255).astype("u1")
        for j in range(ny_):
            for i in range(nx_):
                tessera = arrivo[:, j * LATO : (j + 1) * LATO, i * LATO : (i + 1) * LATO]
                if not tessera[3].any():
                    continue
                immagine = Image.fromarray(np.moveaxis(tessera, 0, -1), "RGBA")
                if tessera[3].min() == 255:
                    immagine = immagine.convert("RGB")
                lavori.append((SFONDO / str(z) / str(x0 + i) / f"{y0 + j}.webp", immagine))

    def salva(lavoro):
        f, immagine = lavoro
        f.parent.mkdir(parents=True, exist_ok=True)
        immagine.save(f, quality=82, method=4)
        return f.stat().st_size

    with ThreadPoolExecutor(6) as gruppo:
        pesi = list(gruppo.map(salva, lavori))
    print(len(pesi), "tessere,", round(sum(pesi) / 1e6, 1), "MB")


# ---------- maschera della foto aerea ----------


def tessera_foto(z, x, y):
    richiesta = urllib.request.Request(
        f"{FOTO}/{z}/{y}/{x}", headers={"User-Agent": "static-map-builder/1.0"}
    )
    try:
        return Image.open(io.BytesIO(urllib.request.urlopen(richiesta, timeout=25).read())).convert("RGBA")
    except OSError:
        return Image.new("RGBA", (256, 256), (255, 255, 255, 0))


def maschera():
    n = 2**ZOOM_FOTO
    ovest, sud, est, nord = RIQUADRO_FOTO

    def colonna(lon):
        return int((lon + 180) / 360 * n)

    def riga(lat):
        return int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)

    x0, x1, y0, y1 = colonna(ovest), colonna(est), riga(nord), riga(sud)
    posti = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
    with ThreadPoolExecutor(8) as gruppo:
        immagini = list(gruppo.map(lambda p: tessera_foto(ZOOM_FOTO, *p), posti))
    foto = Image.new("RGBA", ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256))
    for (x, y), im in zip(posti, immagini):
        foto.paste(im, ((x - x0) * 256, (y - y0) * 256))
    foto = foto.resize((foto.width // 2, foto.height // 2), Image.BOX)
    a = np.asarray(foto)
    vuoto = (a[..., :3].min(-1) >= 250) | (a[..., 3] < 250)
    vuoto = binary_opening(vuoto, iterations=8)  # il bianco del sale e dei tetti e' piccolo: resta
    piena, _ = label(~vuoto)
    grande = np.bincount(piena.ravel())[1:].argmax() + 1
    piena = binary_closing(piena == grande, iterations=3)
    piena[[0, -1], :] = piena[:, [0, -1]] = False
    metri = distance_transform_edt(piena) * 4 * MONDO / n / 256 * math.cos(math.radians(37.86))
    righe, colonne = np.indices(piena.shape)
    dal_taglio = np.minimum.reduce([righe, piena.shape[0] - 1 - righe, piena.shape[1] - 1 - colonne])
    alfa = np.minimum((metri - 30) / 75, dal_taglio * 4 * MONDO / n / 256 / 1100).clip(
        0, 1
    )  # taglio nostro: piu' largo
    alfa = alfa * alfa * (3 - 2 * alfa)
    SFONDO.mkdir(exist_ok=True)
    passo = 4 * MONDO / n / 256
    griglia = Affine(passo, 0, x0 * 2 * MONDO / n - MONDO, 0, -passo, MONDO - y0 * 2 * MONDO / n)
    bagnata = acqua(np.asarray(foto.convert("RGB")).astype("f4"), piena, griglia)
    immagine = Image.merge("LA", [Image.fromarray(bagnata), Image.fromarray((alfa * 255).astype("u1"))])
    immagine.save(SFONDO / "maschera.png", optimize=True)
    foto.convert("RGB").save(QUI / "_lavoro/foto_aerea.jpg", quality=90)
    print("maschera", immagine.size, "zoom", ZOOM_FOTO, "colonne", (x0, x1 + 1), "righe", (y0, y1 + 1))


def acqua_satellite(griglia, forma):
    """Mare e laguna visti da Sentinel-2: servono a non scambiare per acqua i boschi scuri della foto aerea."""
    rosso, _, blu = np.nan_to_num(np.load(QUI / "_lavoro/sentinel_1000.npy"))
    bagnato = (blu > rosso * 1.02) & (rosso > 0) & (rosso < 900)
    pezzi, _ = label(binary_opening(bagnato, iterations=1))
    misure = np.bincount(pezzi.ravel())
    misure[0] = 0
    # I bassifondi piu' chiari sfuggono: si riempiono, senza toccare isole, saline e terraferma.
    terre = terre_e_vasche(rosso.shape, rientro=0)
    bagnato = binary_fill_holes(binary_closing(misure[pezzi] > 10000, iterations=14) | terre) & ~terre
    bagnato &= rosso - blu < 400
    arrivo = np.zeros(forma, "u1")
    reproject(
        bagnato.astype("u1"),
        arrivo,
        src_transform=Affine(CELLA, 0, X0, 0, -CELLA, Y1),
        src_crs=32633,
        dst_transform=griglia,
        dst_crs=3857,
        resampling=Resampling.nearest,
    )
    return arrivo.astype(bool)


def acqua(foto, valida, griglia):
    """Colore medio dell'acqua attorno a ogni punto, in dati/sfondo/acqua.webp. Restituisce dove c'e' acqua.

    Il sito lo sottrae alla foto quando si sceglie lo sfondo "Fondale": spariscono le differenze di luce fra un volo e
    l'altro e restano i contorni di praterie e atolli.
    """
    bagnata = binary_erosion(acqua_satellite(griglia, valida.shape), iterations=2) & valida
    pezzi, _ = label(bagnata)
    misure = np.bincount(pezzi.ravel())
    misure[0] = 0
    bagnata = misure[pezzi] > 4000  # le vasche piccole e le ombre a terra non contano
    peso = bagnata.astype("f4")
    raggio = 9  # celle da 7,5 metri
    denominatore = gaussian_filter(peso, raggio)
    fondo = np.stack([gaussian_filter(foto[..., b] * peso, raggio) for b in range(3)], -1)
    fondo /= np.maximum(denominatore, 1e-3)[..., None]
    bordo = np.clip(distance_transform_edt(bagnata) / 4, 0, 1)
    colori = Image.fromarray(fondo.clip(0, 255).round().astype("u1"))
    piccola = colori.resize((foto.shape[1] // 2, foto.shape[0] // 2), Image.BOX)
    piccola.save(SFONDO / "acqua.webp", quality=92, method=6)
    print("acqua", piccola.size, round((SFONDO / "acqua.webp").stat().st_size / 1e3), "kB")
    return (bordo * 255).round().astype("u1")


if __name__ == "__main__":
    for voce in sys.argv[1:] or ("satellite", "maschera"):
        {"satellite": satellite, "maschera": maschera}[voce]()
