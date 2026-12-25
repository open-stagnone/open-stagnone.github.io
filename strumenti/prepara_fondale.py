"""Il fondale della laguna, dall'ortofoto ATA 2012-2013 della Regione Siciliana (CC BY 4.0).

La foto e' un mosaico di una trentina di scatti del 13 ottobre (a nord), del 21 ottobre (al centro) e del 5 dicembre 2013
(a sud), presi con luci diverse: sull'acqua le giunture si vedono come macchie scure dai bordi netti. Qui si ricuciono.
Dentro ogni scatto si tengono le differenze fra punti vicini, attraverso le giunture si annullano, e da queste si
ricostruisce l'immagine (equazione di Poisson). Poi si pareggiano luce e contrasto.
A Bocca Sud l'aereo e' passato, ma la foto pubblicata ha un vuoto: li' ci sono i colori di Sentinel-2, molto meno
nitidi, trattati allo stesso modo.
Il risultato serve a guardare le forme del fondale, non a misurare i colori.

    python prepara_fondale.py foto       scarica dal servizio della Regione le tessere sull'acqua
    python prepara_fondale.py scatti     precisa i confini degli scatti, partendo da scatti_fondale.png, e li ricuce
    python prepara_fondale.py piena      applica la correzione alla piena definizione, 47 centimetri per punto
    python prepara_fondale.py colori     pareggia luce e contrasto, toglie la grana, assegna i colori
    python prepara_fondale.py tessere    scrive dati/fondale/{z}/{x}/{y}.webp, elenco.json e il GeoTIFF

Senza argomenti fa tutto. Prima servono scarica_sentinel.py e prepara_sfondo.py. I file di lavoro occupano circa 3 GB in _lavoro/fondale, o in LAVORO_FONDALE se indicata.
"""

import io
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import (
    binary_closing,
    binary_dilation,
    binary_erosion,
    binary_opening,
    distance_transform_edt,
    gaussian_filter,
    label,
    median_filter,
    uniform_filter,
)

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
LAVORO = Path(os.environ.get("LAVORO_FONDALE", QUI / "_lavoro" / "fondale"))
FOTO = (
    "https://map.sitr.regione.sicilia.it/gis/rest/services/ortofoto/ortofoto_2013_25cm_sicilia/MapServer/tile"
)
OVERPASS = "https://overpass-api.de/api/interpreter"
AGENTE = {"User-Agent": "static-map-builder/1.0"}
FONTE = (
    "Ortofoto ATA 2012-2013, Regione Siciliana, CC BY 4.0. Scatti del 13 ottobre, 21 ottobre e 5 dicembre 2013, "
    "ricuciti e con luce e contrasto pareggiati. "
    "A Bocca Sud contiene dati Copernicus Sentinel modificati, 2026"
)

# Griglia di lavoro: tessere web a zoom 18, un punto ogni 47 centimetri. Le griglie ridotte ne mediano K x K.
MONDO = 20037508.342789244
COLONNA, RIGA, NX, NY = 140131, 101198, 8704, 23808
PUNTO = 2 * MONDO / 2**18 / 256  # in unita' Web Mercator
METRI = PUNTO * 0.7895  # sul terreno, a questa latitudine
FINE, LARGA = 4, 16
BLOCCO, MARGINE = 1024, 40
OPERAI = 6


def orologio(inizio=time.time()):
    return f"{time.time() - inizio:.0f} s"


def morbido(x):
    """Da 0 a 1 senza spigoli."""
    x = np.clip(x, 0, 1).astype("f4")
    return x * x * (3 - 2 * x)


def apri(nome, modo="r"):
    return np.load(LAVORO / f"{nome}.npy", mmap_mode=modo)


def nuovo(nome, tipo, forma):
    return np.lib.format.open_memmap(LAVORO / f"{nome}.npy", mode="w+", dtype=tipo, shape=forma)


def in_parallelo(funzione):
    blocchi = [(r, c) for r in range(0, NY, BLOCCO) for c in range(0, NX, BLOCCO)]
    with ProcessPoolExecutor(OPERAI) as gruppo:
        return sum(gruppo.map(funzione, blocchi))


# ---------- foto ----------


def coste():
    """Mare e laguna secondo la linea di costa di OpenStreetMap (ODbL), in Web Mercator."""
    import geopandas as gpd
    from shapely.geometry import LineString, Point, box
    from shapely.ops import polygonize, unary_union

    f = LAVORO / "costa.json"
    if not f.exists():
        domanda = '[out:json][timeout:40];way["natural"="coastline"](37.775,12.38,37.935,12.54);out geom;'
        corpo = urllib.parse.urlencode({"data": domanda}).encode()
        f.write_bytes(
            urllib.request.urlopen(urllib.request.Request(OVERPASS, corpo, AGENTE), timeout=60).read()
        )
    linee = [
        LineString([(p["lon"], p["lat"]) for p in v["geometry"]])
        for v in json.loads(f.read_text("utf-8"))["elements"]
    ]
    linee += [LineString(b) for b in BOCCHE]
    pezzi = list(polygonize(unary_union([*linee, box(12.385, 37.785, 12.535, 37.93).exterior])))
    scelti = [next(p for p in pezzi if p.contains(Point(q))) for q in ((12.40, 37.86), (12.46, 37.872))]
    return gpd.GeoSeries(scelti, crs=4326).to_crs(3857)


# Le due aperture verso il mare: il fondale si ferma qui. Le linee finiscono un poco dentro la terra.
BOCCHE = (
    [(12.4549, 37.9046), (12.4593, 37.9080)],
    [(12.4462, 37.8447), (12.4450, 37.8207)],
)


def disegna(forme, k):
    """Le forme sulla griglia ridotta di k."""
    from affine import Affine
    from rasterio.features import rasterize

    griglia = Affine(PUNTO * k, 0, COLONNA * 256 * PUNTO - MONDO, 0, -PUNTO * k, MONDO - RIGA * 256 * PUNTO)
    forma = (NY // k, NX // k)
    return rasterize(list(forme), out_shape=forma, transform=griglia, fill=0, default_value=1).astype(bool)


def volo():
    """Dove la foto ha dati, da 0 a 1, a 7,5 metri: e' la trasparenza che il sito usa gia' per la foto."""
    alfa = Image.open(DATI / "sfondo" / "maschera.png").getchannel("A")
    x, y = (COLONNA - 17513 * 8) * 16, (RIGA - 12647 * 8) * 16
    return np.asarray(alfa.crop((x, y, x + NX // LARGA, y + NY // LARGA))) / 255


def scarica_foto():
    """Tessere a 24 centimetri, mediate a due a due: meno grana e meno difetti di compressione."""
    vicino = disegna([coste()[1].buffer(300)], 32) & disegna(coste().buffer(12), 32) & (volo()[::2, ::2] > 0)
    serve = vicino.reshape(NY // 128, 4, NX // 128, 4).max((1, 3))
    mosaico = nuovo("foto", "u1", (NY, NX, 3))
    perse = []

    def una(posto):
        i, j = posto
        richiesta = urllib.request.Request(f"{FOTO}/19/{RIGA * 2 + i}/{COLONNA * 2 + j}", headers=AGENTE)
        for tentativo in range(5):
            try:
                dati = urllib.request.urlopen(richiesta, timeout=20).read()
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError) as errore:
                if getattr(errore, "code", None) == 404:
                    return
                time.sleep(1 + tentativo)
        else:
            perse.append(posto)
            return
        a = np.asarray(Image.open(io.BytesIO(dati)).convert("RGB")).astype("f4")
        a = a.reshape(128, 2, 128, 2, 3).mean((1, 3))
        mosaico[i * 128 : (i + 1) * 128, j * 128 : (j + 1) * 128] = a.round()

    posti = np.argwhere(serve)
    with ThreadPoolExecutor(8) as gruppo:
        list(gruppo.map(una, posti))
    mosaico.flush()
    print(len(posti), "tessere, perse", len(perse), orologio())


# ---------- scatti ----------


def riduci(k):
    """Media a blocchi di k x k, senza contare i punti senza foto. Restituisce colori e parte coperta."""
    a = apri("foto")
    colori, coperta = np.zeros((NY // k, NX // k, 3), "f4"), np.zeros((NY // k, NX // k), "f4")
    for r in range(0, NY, BLOCCO):
        pezzo = np.asarray(a[r : r + BLOCCO]).astype("f4")
        buono = (pezzo.max(-1) > 0) & (pezzo.min(-1) < 250)
        h = pezzo.shape[0] // k
        quanti = buono.reshape(h, k, -1, k).sum((1, 3))
        somma = (pezzo * buono[..., None]).reshape(h, k, -1, k, 3).sum((1, 3))
        colori[r // k : r // k + h] = somma / np.maximum(quanti, 1)[..., None]
        coperta[r // k : r // k + h] = quanti / k**2
    return colori, coperta


def fino_a_riva(colori, coperta):
    """Dove c'e' acqua, a 1,9 metri: la costa di OpenStreetMap, precisata con il colore della foto."""
    passo = METRI * FINE
    mare = disegna(coste(), FINE)
    dentro, fuori = distance_transform_edt(mare) * passo, distance_transform_edt(~mare) * passo
    azzurra = median_filter(colori[..., 2] - colori[..., 0], 3) > 26
    volata = np.kron(volo() > 0.16, np.ones((4, 4), bool))
    acqua = (coperta > 0.5) & volata & ((dentro > 10) | (azzurra & (fuori < 12)))
    acqua = binary_opening(binary_closing(acqua, iterations=2), iterations=2) & (coperta > 0.5) & volata
    for bianco, minimo in ((True, 4000), (False, 60)):  # via gli isolotti staccati, chiusi i buchi minuti
        pezzi, _ = label(acqua == bianco)
        acqua[(np.bincount(pezzi.ravel())[pezzi] < minimo) & (acqua == bianco) & (coperta > 0.5)] = not bianco
    return acqua


def confini(colori, acqua):
    """A quale scatto appartiene ogni punto: si parte dai nuclei conosciuti e ci si ferma dove cambia la tinta."""
    from skimage.segmentation import watershed

    semi = np.asarray(Image.open(QUI / "scatti_fondale.png"))
    nuclei = np.zeros_like(semi)
    for k in np.unique(semi[semi > 0]):
        nuclei[binary_erosion(semi == k, iterations=2)] = k
    nuclei = np.kron(nuclei, np.ones((2, 2), "u1")).astype("i4")
    nuclei[~acqua] = 0
    righe, colonne = distance_transform_edt(~acqua, return_distances=False, return_indices=True)
    logaritmi = np.log(np.maximum(colori[righe, colonne], 4))
    r, v, b = (median_filter(logaritmi[..., k], 5) for k in range(3))
    salto = 0
    for piano in (r - v, b - v, 0.45 * v):
        for ordine in ((1, 0), (0, 1)):
            salto = salto + gaussian_filter(piano, 1.3, order=ordine) ** 2
    salto = np.sqrt(salto)
    # Le secche chiare hanno bordi netti come una giuntura: li' il salto conta meno.
    chiaro = gaussian_filter(v, 2) > np.percentile(v[acqua], 94)
    salto = np.where(chiaro, np.minimum(salto, np.percentile(salto[acqua], 60)), salto)
    return watershed(salto, nuclei, mask=acqua).astype("u1")


def lungo_le_giunture(scatti, celle):
    """I punti a meno di tante celle da una giuntura: li' la differenza fra vicini mescola due scatti e non vale."""
    bordo = np.zeros(scatti.shape, bool)
    for a, b in VICINI:
        diversi = (scatti[a] != scatti[b]) & (scatti[a] > 0) & (scatti[b] > 0)
        bordo[a] |= diversi
        bordo[b] |= diversi
    return binary_dilation(bordo, iterations=celle) if celle else bordo


VICINI = ((np.s_[:, :-1], np.s_[:, 1:]), (np.s_[:-1], np.s_[1:]))


def poisson(colori, scatti, richiamo=1 / 45**2, tetto=35.0):
    """L'immagine le cui differenze fra vicini sono quelle della foto, nulle sulle giunture.

    Il richiamo verso il colore medio evita derive su lunghe distanze; il tetto limita i salti di barche e scogli.
    """
    from scipy.sparse import coo_matrix, diags
    from scipy.sparse.linalg import cg

    dentro = scatti > 0
    n = int(dentro.sum())
    numero = np.full(scatti.shape, -1, "i8")
    numero[dentro] = np.arange(n)
    medio = np.median(colori[dentro], 0)
    giunture = lungo_le_giunture(scatti, 1)
    diagonale, noto, righe, colonne = np.full(n, richiamo), np.tile(richiamo * medio, (n, 1)), [], []
    for a, b in VICINI:
        coppia = dentro[a] & dentro[b]
        i, j = numero[a][coppia], numero[b][coppia]
        vale = ((scatti[a] == scatti[b]) & ~giunture[a] & ~giunture[b])[coppia]
        passo = np.where(vale[:, None], np.clip((colori[b] - colori[a])[coppia], -tetto, tetto), 0.0)
        diagonale += np.bincount(i, minlength=n) + np.bincount(j, minlength=n)
        righe += [i, j]
        colonne += [j, i]
        for k in range(3):
            noto[:, k] += np.bincount(j, passo[:, k], n) - np.bincount(i, passo[:, k], n)
    righe, colonne = np.concatenate(righe), np.concatenate(colonne)
    sistema = coo_matrix((-np.ones(len(righe)), (righe, colonne)), (n, n)).tocsr() + diags(diagonale)
    ricucita = np.zeros(colori.shape, "f4")
    for k in range(3):
        inizio = np.full(n, medio[k])
        ricucita[dentro, k], _ = cg(
            sistema, noto[:, k], inizio, rtol=1e-5, maxiter=3000, M=diags(1 / diagonale)
        )
    return ricucita


def trova_scatti():
    colori, coperta = riduci(FINE)
    acqua = fino_a_riva(colori, coperta)
    scatti = confini(colori, acqua)
    print(
        "scatti",
        len(np.unique(scatti)) - 1,
        "acqua",
        round(acqua.sum() * (METRI * FINE) ** 2 / 1e6, 1),
        "km2",
    )
    np.save(LAVORO / "scatti.npy", scatti)
    colori, _ = riduci(LARGA)
    blocchi = scatti.reshape(NY // LARGA, 4, NX // LARGA, 4).transpose(0, 2, 1, 3).reshape(-1, 16)
    larghi = np.array([np.bincount(b).argmax() if b.any() else 0 for b in blocchi], "u1")
    larghi = larghi.reshape(NY // LARGA, NX // LARGA)
    ricucita = poisson(colori, larghi)
    np.save(LAVORO / "ricucita.npy", ricucita)

    # Per ogni scatto, quanto aggiungere alla foto: liscia, e definita anche appena fuori dal suo confine.
    giunture = lungo_le_giunture(larghi, 1)
    correzione = nuovo("correzione", "f4", (int(larghi.max()) + 1, *ricucita.shape))
    for k in np.unique(larghi[larghi > 0]):
        sicuro = (larghi == k) & ~giunture
        if sicuro.sum() < 30:
            sicuro = larghi == k
        i, j = distance_transform_edt(~sicuro, return_distances=False, return_indices=True)
        peso = np.where(sicuro, 1.0, 0.05)[..., None]
        somma = gaussian_filter((ricucita - colori)[i, j] * peso, (2, 2, 0))
        correzione[k] = somma / gaussian_filter(peso, (2, 2, 0))
    correzione.flush()
    print("ricucita", orologio())


# ---------- piena definizione ----------


def ingrandisci(a, r0, c0, h, w, k):
    """Un riquadro della griglia ridotta di k riportato alla piena definizione, con interpolazione lineare."""
    y, x = (np.arange(r0, r0 + h) + 0.5) / k - 0.5, (np.arange(c0, c0 + w) + 0.5) / k - 0.5
    i, j = np.floor(y).astype(int), np.floor(x).astype(int)
    fy, fx = (y - i)[:, None, None].astype("f4"), (x - j)[None, :, None].astype("f4")

    def preso(di, dj):
        righe, colonne = np.clip(i + di, 0, a.shape[0] - 1), np.clip(j + dj, 0, a.shape[1] - 1)
        pezzo = np.asarray(a[righe[0] : righe[-1] + 1, colonne[0] : colonne[-1] + 1])
        pezzo = pezzo[righe - righe[0]][:, colonne - colonne[0]]
        return pezzo if pezzo.ndim == 3 else pezzo[..., None]

    sopra = preso(0, 0) * (1 - fx) + preso(0, 1) * fx
    sotto = preso(1, 0) * (1 - fx) + preso(1, 1) * fx
    return sopra * (1 - fy) + sotto * fy


def con_margine(r, c):
    r0, c0 = max(0, r - MARGINE), max(0, c - MARGINE)
    return r0, c0, min(NY, r + BLOCCO + MARGINE) - r0, min(NX, c + BLOCCO + MARGINE) - c0


def correggi(posto):
    r0, c0, h, w = con_margine(*posto)
    fini = np.asarray(apri("scatti")[r0 // FINE : (r0 + h + 3) // FINE, c0 // FINE : (c0 + w + 3) // FINE])
    if not fini.any():
        return 0
    scatti = np.kron(fini, np.ones((FINE, FINE), "u1"))[:h, :w]
    foto = np.asarray(apri("foto")[r0 : r0 + h, c0 : c0 + w]).astype("f4")
    buono = (foto.max(-1) > 0) & (foto.min(-1) < 250) & (scatti > 0)
    correzione = apri("correzione")
    presenti = [int(k) for k in np.unique(scatti) if k]
    aggiunte = {k: ingrandisci(correzione[k], r0, c0, h, w, LARGA) for k in presenti}
    if len(presenti) == 1:
        foto += aggiunte[presenti[0]]
    else:
        # Presso una giuntura vale lo scatto che, corretto, somiglia di piu' all'immagine ricucita.
        attesa = ingrandisci(apri("ricucita"), r0, c0, h, w, LARGA)
        vero, scarto = scatti.copy(), np.full((h, w), np.inf, "f4")
        for k in presenti:
            diverso = foto + aggiunte[k] - attesa
            quanto = sum(
                p * np.abs(uniform_filter(diverso[..., b], 11)) for b, p in enumerate((0.3, 0.5, 0.4))
            )
            meglio = (distance_transform_edt(scatti != k) <= 14) & (scatti > 0) & (quanto < scarto)
            vero[meglio], scarto[meglio] = k, quanto[meglio]
        # La Regione sfuma uno scatto nell'altro su circa 23 punti: la correzione sfuma allo stesso modo.
        totale = np.maximum(uniform_filter((scatti > 0).astype("f4"), 23), 1e-3)
        for k in presenti:
            peso = ((vero == k) & (scatti > 0)).astype("f4")
            foto += aggiunte[k] * (uniform_filter(uniform_filter(peso, 3), 23) / totale)[..., None]
    r, c = posto
    dentro = np.s_[r - r0 : r - r0 + BLOCCO, c - c0 : c - c0 + BLOCCO]
    esito = np.clip(np.round(foto[dentro] * 64), -32000, 32000)
    esito[~buono[dentro]] = -32768
    apri("piena", "r+")[r : r + esito.shape[0], c : c + esito.shape[1]] = esito
    return int(buono[dentro].sum())


def piena_definizione():
    nuovo("piena", "i2", (NY, NX, 3))[:] = -32768
    print("punti corretti", round(in_parallelo(correggi) / 1e6, 1), "milioni", orologio())


# ---------- colori ----------

# Quanto un punto e' piu' chiaro della media attorno, in deviazioni standard, e il colore che prende.
SCALA = [
    (-3, (5, 24, 44)),
    (-1.2, (9, 44, 70)),
    (0, (17, 73, 98)),
    (1, (41, 118, 132)),
    (2.1, (104, 171, 163)),
    (3.6, (172, 211, 190)),
    (6, (229, 237, 222)),
]


def luce_e_tinta(a):
    return np.stack([a @ np.array([0.25, 0.5, 0.25], "f4"), a[..., 0] - a[..., 2]], -1)


def statistiche():
    """Media e contrasto di luce e tinta nei 300 metri attorno, senza farsi tirare dalle secche piu' chiare."""
    k = LARGA
    piena = apri("piena")
    somma, quadrati = np.zeros((2, NY // k, NX // k, 2), "f4")
    quanti = np.zeros((NY // k, NX // k), "f4")
    for r in range(0, NY, BLOCCO):
        a = np.asarray(piena[r : r + BLOCCO]).astype("f4")
        buono = a[..., 0] > -32000
        s = luce_e_tinta(a / 64) * buono[..., None]
        riga = np.s_[r // k : r // k + s.shape[0] // k]
        somma[riga] = s.reshape(-1, k, NX // k, k, 2).sum((1, 3))
        quadrati[riga] = (s * s).reshape(-1, k, NX // k, k, 2).sum((1, 3))
        quanti[riga] = buono.reshape(-1, k, NX // k, k).sum((1, 3))
    presenza = quanti / k**2
    media, quadrato = (x / np.maximum(quanti, 1)[..., None] for x in (somma, quadrati))

    def attorno(x, peso):
        liscio = [uniform_filter(uniform_filter(y, 31), 31) for y in (x * peso, peso)]
        return liscio[0] / np.maximum(liscio[1], 1e-4)

    centro, scarto = np.zeros_like(media), np.zeros_like(media)
    for b in range(2):
        m, q = media[..., b], quadrato[..., b]
        c = attorno(m, presenza)
        s = np.sqrt(np.maximum(attorno(q, presenza) - c * c, 1e-3))
        for _ in range(3):
            peso = presenza / (1 + ((m - c) / (1.2 * s)) ** 4)
            c = attorno(m, peso)
            s = np.sqrt(np.maximum(attorno(q - 2 * c * m + c * c, peso), 1e-3))
        tipico_c, tipico_s = np.median(c[presenza > 0.6]), np.median(s[presenza > 0.6])
        centro[..., b] = 0.86 * c + 0.14 * tipico_c
        scarto[..., b] = np.clip(s, 0.45 * tipico_s, 3 * tipico_s) ** 0.8 * tipico_s**0.2
    np.save(LAVORO / "centro.npy", centro)
    np.save(LAVORO / "scarto.npy", scarto)
    np.save(LAVORO / "satellite.npy", dal_satellite((media - centro) / scarto, presenza, attorno))


def dal_satellite(foto, presenza, attorno):
    """Luce e tinta di Sentinel-2 sulla stessa scala della foto, per il pezzo di Bocca Sud che alla foto manca."""
    from affine import Affine
    from prepara_sfondo import CELLA, X0, Y1, unisci
    from rasterio.warp import Resampling, reproject

    passo = PUNTO * LARGA
    arrivo = np.zeros((3, NY // LARGA, NX // LARGA), "f4")
    reproject(
        unisci().astype("f4"),
        arrivo,
        src_transform=Affine(CELLA, 0, X0, 0, -CELLA, Y1),
        src_crs=32633,
        dst_transform=Affine(passo, 0, COLONNA * 256 * PUNTO - MONDO, 0, -passo, MONDO - RIGA * 256 * PUNTO),
        dst_crs=3857,
        resampling=Resampling.cubic,
    )
    mare = disegna(coste().buffer(-15), LARGA).astype("f4")
    s = luce_e_tinta(np.moveaxis(arrivo, 0, -1))
    uscita = np.zeros_like(s)
    # Si tara dove ci sono tutti e due, nella parte sud: stessa media e stesso contrasto della foto a 7,5 metri.
    comune = (presenza > 0.95) & (mare > 0)
    comune[: int(NY // LARGA * 0.66)] = False
    for b in range(2):
        distacco = s[..., b] - attorno(s[..., b], mare)
        a, f = distacco[comune], foto[..., b][comune]
        uscita[..., b] = np.clip((distacco - np.median(a)) / a.std() * f.std() + np.median(f), -3, 5)
    return uscita * mare[..., None]


def senza_grana(x, raggio, soglia):
    """Filtro guidato: liscia dove il contrasto e' piccolo, lascia netti i bordi di praterie e atolli."""
    lato = 2 * raggio + 1
    m = uniform_filter(x, lato)
    v = uniform_filter(x * x, lato) - m * m
    a = v / (v + soglia)
    return uniform_filter(a, lato) * x + uniform_filter(m * (1 - a), lato)


def assegna(luce, tinta):
    valori = np.array([v for v, _ in SCALA], "f4")
    colore = np.stack([np.interp(luce, valori, [c[b] for _, c in SCALA]) for b in range(3)], -1)
    forza = np.clip(0.35 + luce * 0.2, 0.15, 0.9) * np.clip(1.6 - luce * 0.2, 0.25, 1)
    colore += (np.clip(tinta, -2.2, 2.2) * forza)[..., None] * np.array([13, 3, -12.0])
    return np.clip(colore, 0, 255)


def colora(posto):
    r0, c0, h, w = con_margine(*posto)
    a = np.asarray(apri("piena")[r0 : r0 + h, c0 : c0 + w]).astype("f4")
    buono = a[..., 0] > -32000
    alfa = ingrandisci(apri("riva"), r0, c0, h, w, FINE)[..., 0]
    if not alfa.any():
        return 0
    centro, scarto = (ingrandisci(apri(n), r0, c0, h, w, LARGA) for n in ("centro", "scarto"))
    s = np.where(buono[..., None], (luce_e_tinta(a / 64) - centro) / scarto, 0)
    luce = senza_grana(senza_grana(np.clip(s[..., 0], -6, 9), 2, 0.30), 4, 0.10)
    tinta = senza_grana(uniform_filter(np.clip(s[..., 1], -5, 5), 5), 6, 0.5)
    # Dove la foto finisce si passa ai colori del satellite.
    foto = ingrandisci(np.clip(volo() / 0.78, 0, 1), r0, c0, h, w, LARGA)[..., 0]
    foto = np.minimum(foto, np.clip(distance_transform_edt(buono) / 8, 0, 1))
    if foto.min() < 1:
        satellite = ingrandisci(apri("satellite"), r0, c0, h, w, LARGA)
        senza_volo = ingrandisci((volo() < 0.78).astype("f4"), r0, c0, h, w, LARGA)[..., 0]
        luce = luce * foto + satellite[..., 0] * (1 - foto)
        tinta = tinta * foto + satellite[..., 1] * (1 - foto)
        alfa = alfa * np.maximum(foto, np.clip(senza_volo * 2, 0, 1))
    r, c = posto
    dentro = np.s_[r - r0 : r - r0 + BLOCCO, c - c0 : c - c0 + BLOCCO]
    esito = np.dstack([assegna(luce, tinta), alfa * 255])[dentro].round().astype("u1")
    esito[esito[..., 3] == 0] = 0
    apri("colori", "r+")[r : r + esito.shape[0], c : c + esito.shape[1]] = esito
    return int((esito[..., 3] > 0).sum())


def trasparenza():
    """Sfuma in pochi metri sulla riva e in trecento oltre le bocche. Dove la foto manca vale la costa disegnata."""
    senza_volo = np.kron(binary_dilation(volo() <= 0.16, iterations=5), np.ones((4, 4), bool))
    bagnato = (np.asarray(apri("scatti")) > 0) | (disegna(coste(), FINE) & senza_volo)
    riva = morbido((distance_transform_edt(bagnato) * METRI * FINE - 1) / 7)
    dalla_laguna = distance_transform_edt(~disegna([coste()[1]], LARGA)) * METRI * LARGA
    np.save(LAVORO / "riva.npy", riva * np.kron(morbido(1 - dalla_laguna / 300), np.ones((4, 4), "f4")))


def tutti_i_colori():
    statistiche()
    trasparenza()
    nuovo("colori", "u1", (NY, NX, 4)).flush()
    print("punti colorati", round(in_parallelo(colora) / 1e6, 1), "milioni", orologio())


# ---------- tessere ----------


def dimezza(a):
    a = a[: a.shape[0] // 2 * 2, : a.shape[1] // 2 * 2]
    return (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4


def togli_peso(a):
    """Da colori moltiplicati per la trasparenza a colori normali."""
    b = a.copy()
    b[..., :3] /= np.maximum(b[..., 3:] / 255, 1e-3)
    return b.clip(0, 255).round().astype("u1")


def scrivi_tessere(qualita=62):
    uscita = DATI / "fondale"
    if uscita.exists():
        shutil.rmtree(uscita)
    colori = apri("colori")
    # Colori pesati con la trasparenza: cosi' le medie agli zoom piu' larghi non sporcano i bordi.
    mezza = np.zeros((NY // 2, NX // 2, 4), "f4")
    for r in range(0, NY, 2 * BLOCCO):
        a = np.asarray(colori[r : r + 2 * BLOCCO]).astype("f4")
        a[..., :3] *= a[..., 3:] / 255
        mezza[r // 2 : r // 2 + a.shape[0] // 2] = dimezza(a)

    elenco, pesi = {}, []

    def salva(z, x, y, a):
        if a[..., 3].max() < 8:
            return None
        f = uscita / str(z) / str(x) / f"{y}.webp"
        f.parent.mkdir(parents=True, exist_ok=True)
        immagine = Image.fromarray(a, "RGBA")
        if a[..., 3].min() == 255:
            immagine = immagine.convert("RGB")
        immagine.save(f, quality=qualita, method=4, alpha_quality=70)
        pesi.append(f.stat().st_size)
        return y, x

    def livello(z, x0, y0, tela):
        posti = [(x, y) for y in range(tela.shape[0] // 256) for x in range(tela.shape[1] // 256)]

        def una(p):
            x, y = p
            return salva(z, x0 + x, y0 + y, np.array(tela[y * 256 : (y + 1) * 256, x * 256 : (x + 1) * 256]))

        with ThreadPoolExecutor(8) as gruppo:
            fatte = sorted(p for p in gruppo.map(una, posti) if p)
        righe = elenco[z] = {}
        for y, x in fatte:  # per ogni riga, i tratti di colonne che esistono
            tratti = righe.setdefault(y, [])
            if tratti and tratti[-1][1] == x - 1:
                tratti[-1][1] = x
            else:
                tratti.append([x, x])

    livello(18, COLONNA, RIGA, colori)
    for z in range(17, 11, -1):
        ox, oy = COLONNA * 256 >> (18 - z), RIGA * 256 >> (18 - z)
        dx, dy = ox % 256, oy % 256
        h, w = mezza.shape[:2]
        tela = np.zeros((-(-(h + dy) // 256) * 256, -(-(w + dx) // 256) * 256, 4), "u1")
        tela[dy : dy + h, dx : dx + w] = togli_peso(mezza)
        if z == 16:
            scrivi_geotiff(tela, ox - dx, oy - dy)
        livello(z, ox // 256, oy // 256, tela)
        mezza = dimezza(mezza)
    (uscita / "elenco.json").write_text(json.dumps(elenco, separators=(",", ":")))
    print(len(pesi), "tessere", round(sum(pesi) / 1e6, 1), "MB", orologio())


def scrivi_geotiff(tela, ox, oy):
    """La stessa immagine a 2 metri, da scaricare e aprire in un GIS."""
    import rasterio as rio
    from affine import Affine
    from rasterio.warp import Resampling, calculate_default_transform, reproject

    h, w = tela.shape[:2]
    passo = PUNTO * 4
    partenza = Affine(passo, 0, ox * passo - MONDO, 0, -passo, MONDO - oy * passo)
    estremi = rio.transform.array_bounds(h, w, partenza)
    arrivo, larga, alta = calculate_default_transform(3857, 32633, w, h, *estremi, resolution=2)
    piani = np.zeros((4, alta, larga), "u1")
    reproject(
        np.moveaxis(tela, -1, 0),
        piani,
        src_transform=partenza,
        src_crs=3857,
        dst_transform=arrivo,
        dst_crs=32633,
        resampling=Resampling.bilinear,
    )
    f = DATI / "geotiff" / "fondale_2013.tif"
    opzioni = dict(driver="GTiff", count=3, dtype="uint8", crs="EPSG:32633", tiled=True, compress="jpeg")
    opzioni |= dict(photometric="ycbcr", jpeg_quality=85, height=alta, width=larga, transform=arrivo)
    with rio.Env(GDAL_TIFF_INTERNAL_MASK=True), rio.open(f, "w", **opzioni) as d:
        d.write(piani[:3])
        d.write_mask(piani[3] > 127)
        d.update_tags(
            fonte=FONTE,
            licenza="CC BY 4.0, Open Stagnone",
        )
        d.build_overviews([2, 4, 8], Resampling.average)
    print("geotiff", (larga, alta), round(f.stat().st_size / 1e6, 1), "MB")


PASSI = {
    "foto": scarica_foto,
    "scatti": trova_scatti,
    "piena": piena_definizione,
    "colori": tutti_i_colori,
    "tessere": scrivi_tessere,
}

if __name__ == "__main__":
    LAVORO.mkdir(parents=True, exist_ok=True)
    for passo in sys.argv[1:] or PASSI:
        PASSI[passo]()
