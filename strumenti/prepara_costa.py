"""La riva esterna dal 1984, da Birgi a Capo Lilibeo: dove avanza e dove arretra, dalle immagini di scarica_costa.py.

Metodo:
1. un taglio attraverso la riva ogni 50 metri, dal mare verso terra;
2. ogni immagine si rimette al suo posto con quello che non si muove (strade, case, rocce) e si toglie il riflesso del mare.
   Un taglio salta il giorno se ha nubi entro 750 metri o se li' il mare brilla;
3. di ogni estate si prende la mediana. La riva e' dove l'infrarosso vicino arriva a meta' fra l'acqua e la spiaggia di quel
   punto: con una soglia uguale per tutti le spiagge scure o strette risultavano 10-13 metri piu' indietro delle foto aeree;
4. quello che in un'estate e' uguale per tutti (satellite, livello del mare) si misura sulla costa rocciosa, che non si
   muove, e si toglie;
5. per ogni punto vale la mediana dei sette tagli attorno, cioe' 300 metri di costa. Lo spostamento e' la differenza fra le
   ultime cinque estati e le prime cinque.

La serie viene tutta da Landsat, cosi' lo strumento non cambia a meta'. Sentinel-2, dal 2016, e le linee tracciate da ISPRA
sulle foto aeree del 1999, 2005 e 2019 servono da controllo. Per sapere com'era prima dei satelliti c'e' la linea delle carte
IGM attorno al 1950, molto meno precisa. Punta d'Alga ha la sua misura, in prepara_riva.py.

    python prepara_costa.py                con i profili gia' estratti, se le immagini sono le stesse
    python prepara_costa.py --da-capo      li estrae di nuovo

Scrive in dati/riva/:
    costa_esterna.geojson   la riva di oggi a pezzi di 50 metri, con lo spostamento di ognuno
    costa_esterna.csv       una riga per taglio, una colonna per estate
    costa.json              gli stessi numeri e i controlli, per la sezione Analisi
    estati_isola.webp       le immagini delle estati sul lato mare di Isola Lunga
"""

import csv
import json
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import numpy as np
import rasterio as rio
import shapely
from affine import Affine
from PIL import Image
from rasterio.warp import Resampling, reproject
from scipy.ndimage import (
    distance_transform_edt,
    gaussian_filter,
    gaussian_filter1d,
    label,
    map_coordinates,
    spline_filter,
    uniform_filter,
)
from skimage.registration import phase_cross_correlation

from costa import LARGA
from prepara_riva import BANDE, DATI, SOGLIA, dai_vicini
from raster_web import angoli
from scarica_costa import AREA, CUCITURA, FORMA, FOTO, LAVORO, riva_esterna

warnings.filterwarnings("ignore", "All-NaN|Mean of empty|Degrees of freedom")
PASSO, LISCIO = 50, 150  # metri: distanza fra i tagli e quanto si liscia la costa prima di tracciarli
S = np.arange(-300, 250.1, 2.5)  # metri lungo il taglio: negativi in mare, zero sulla costa di riferimento
LATI = (-15, 0, 15)  # ogni taglio e' la media di tre linee vicine
NORD, SUD = 4204300, 4185300  # UTM 33N
LINGUA = (4187700, 4189500)  # Punta d'Alga e la spiaggia da cui parte
NUBI, BRILLIO, VICINI = 0.12, 0.09, 10
TERRA, LUNGO, CRESTA, MARE = (
    0.08,
    6,
    24,
    0.005,
)  # dove comincia la terra, per quanti passi deve durare, entro quanti sta la cresta
ANNI, PRIMA_SENTINEL = np.arange(1984, 2027), 2016
FINESTRA, MINIMO = 3, 10  # tagli per parte, e metri sotto i quali non si dice niente
ISOLA = 1  # il tratto di Isola Lunga, contando da nord
LUOGHI = {  # tratto: nomi da nord a sud, con la quota nord dove finisce ognuno
    0: [("Birgi", 4200600), ("Davanti all'aeroporto", 4199400), ("San Teodoro", 0)],
    1: [
        ("Isola Lunga, lato nord", 4197300),
        ("Isola Lunga, il cordone", 4196250),
        ("Isola Lunga, sotto il cordone", 4195200),
        ("Isola Lunga, davanti alle saline", 4193900),
        ("Isola Lunga, verso Bocca Sud", 4191900),
        ("Isola Lunga, punta sud", 0),
    ],
    2: [("Vicino a Punta d'Alga", 4187500), ("Capo Lilibeo", 4186700), ("A sud di Capo Lilibeo", 0)],
}
SCELTI = {  # i pulsanti del sito: di ogni luogo si apre il punto che si e' mosso di piu'
    "Cordone": "Isola Lunga, il cordone",
    "Sotto il cordone": "Isola Lunga, sotto il cordone",
    "Verso Bocca Sud": "Isola Lunga, verso Bocca Sud",
    "Aeroporto": "Davanti all'aeroporto",
    "Birgi": "Birgi",
    "Capo Lilibeo": "Capo Lilibeo",
}
QUADRO = (273600, 4191100, 275700, 4197900)  # ovest, sud, est, nord delle immagini di Isola Lunga
COLONNE = 11  # fotogrammi per riga nell'immagine delle estati
CREDIBILE = 15  # metri dalla foto aerea del 2019: oltre, il taglio non vede la riva


# ---------- i tagli ----------


def tagli():
    """Un taglio ogni 50 metri lungo la costa lisciata, da nord a sud: punto sulla costa, direzione verso terra, tratto."""
    mare = gpd.read_file(LARGA).to_crs(32633).geometry.iloc[0]
    pezzi = [p for p in shapely.get_parts(riva_esterna()) if p.length > 1500 and p.bounds[0] > 270000]
    righe = []
    for tratto, linea in enumerate(sorted(pezzi, key=lambda p: -p.bounds[3])):
        punti = shapely.get_coordinates(shapely.line_interpolate_point(linea, np.arange(0, linea.length, 5)))
        c = np.stack([gaussian_filter1d(v, LISCIO / 5, mode="nearest") for v in punti.T], 1)
        verso = np.gradient(c, axis=0)
        verso /= np.hypot(*verso.T)[:, None]
        fuori = np.c_[-verso[:, 1], verso[:, 0]]
        suoi = []
        for i in range(0, len(c), PASSO // 5):
            al_largo = [mare.contains(shapely.Point(c[i] + 200 * segno * fuori[i])) for segno in (1, -1)]
            if SUD <= c[i, 1] <= NORD and any(al_largo):
                suoi.append((tratto, *c[i], *(fuori[i] * (-1 if al_largo[0] else 1))))
        righe += suoi if punti[0, 1] > punti[-1, 1] else suoi[::-1]
    r = np.array(righe)
    return r[:, 0].astype(int), r[:, 1:3], r[:, 3:5]


# ---------- dalle immagini ai profili ----------


def apri(file):
    """L'infrarosso, dove manca, le nubi e le griglie (ovest, nord, passo) di un'immagine."""
    z, famiglia = np.load(file), file.stem.split("_")[1]
    ovest, _, _, nord = AREA[famiglia]
    if famiglia == "landsat":
        maschera, griglia = z["maschera"], (ovest, nord, 30)
        return z["nir"] * 2.75e-5 - 0.2, (maschera & 1) > 0, (maschera & 0b11010) > 0, griglia, griglia
    y = nord - 10 * np.arange(FORMA[0]) - 5
    zero = np.where(y > CUCITURA, *z["zero"])[:, None]
    nubi = np.isin(z["maschera"], (3, 8, 9, 10))
    return (
        (z["nir"].astype("f4") - zero) / 1e4,
        z["nir"] == 0,
        nubi,
        (ovest, nord, 10),
        (ovest // 20 * 20, -(-nord // 20) * 20, 20),
    )


def posto(xy, griglia):
    ovest, nord, passo = griglia
    return [(nord - xy[..., 1]) / passo - 0.5, (xy[..., 0] - ovest) / passo - 0.5]


def contorni(infrarosso, vuoto, passo):
    """Solo i bordi forti: riva, strade e case. I colori che cambiano da un giorno all'altro spariscono."""
    v = np.where(vuoto, np.nan, infrarosso)
    v = np.clip(np.nan_to_num(v, nan=np.nanmedian(v)), 0, 0.4)
    v -= gaussian_filter(v, 300 / passo)
    v[vuoto] = 0
    return v


def riempi(banda, vuoto):
    """I punti mancanti prendono il valore del piu' vicino: serve per interpolare, poi si tolgono."""
    if not vuoto.any():
        return banda
    vicino = distance_transform_edt(vuoto, return_distances=False, return_indices=True)
    return banda[vicino[0], vicino[1]]


def scostamento(infrarosso, vuoto, nubi, passo, riferimento):
    """Di quanti metri, a est e a nord, l'immagine e' fuori posto."""
    if nubi.mean() > 0.3 or vuoto[riferimento != 0].mean() > 0.3:
        return np.zeros(2)
    d = phase_cross_correlation(
        riferimento * ~vuoto, contorni(infrarosso, vuoto, passo), upsample_factor=30, normalization=None
    )[0]
    d = np.array([-d[1], d[0]]) * passo
    return d if np.hypot(*d) < 45 else np.zeros(2)


def profilo(file, xy, costa, riferimenti):
    """L'infrarosso lungo ogni taglio, senza il riflesso del mare. Vuoto dove quel giorno non si puo' usare."""
    famiglia = file.stem.split("_")[1]
    infrarosso, vuoto, nubi, griglia, griglia_nubi = apri(file)
    passo, ordine = griglia[2], 3 if famiglia == "landsat" else 1
    coperto = uniform_filter(nubi.astype("f4"), round(1500 / griglia_nubi[2]))
    coperto = map_coordinates(coperto, posto(costa, griglia_nubi), order=1, mode="nearest")
    sposta = scostamento(infrarosso, vuoto, nubi, passo, riferimenti[famiglia])
    dove = posto(xy + sposta, griglia)
    pesi = riempi(infrarosso, vuoto)
    pesi = spline_filter(pesi, 3) if ordine == 3 else pesi
    v = map_coordinates(pesi, dove, order=ordine, mode="nearest", prefilter=False).astype("f4")
    v[map_coordinates(vuoto.astype("f4"), dove, order=1, mode="nearest") > 0.05] = np.nan
    v = np.nanmean(v, 1)
    fuori = v[:, S <= -200]
    largo = np.array([np.nanmedian(fuori[max(0, k - VICINI) : k + VICINI + 1]) for k in range(len(v))])
    v -= np.maximum(largo - MARE, 0)[:, None]
    v[(coperto > NUBI) | ~(largo < BRILLIO)] = np.nan
    return v, sposta


def riferimento(file, famiglia, anni):
    """I contorni della mediana di molte estati, che cancella nubi, onde e campi arati."""
    scelti = [
        f for f in file if f"_{famiglia}_" in f.name and int(f.name[:4]) in anni and not f.stem.endswith("_7")
    ]
    pila = []
    for f in scelti[::2][:24]:
        infrarosso, vuoto, *_ = apri(f)
        pila.append(np.where(vuoto, np.nan, infrarosso).astype("f4"))
    mediana = np.nanmedian(pila, 0)
    return contorni(mediana, np.isnan(mediana), 30 if famiglia == "landsat" else 10)


def profili(costa, terra):
    """Tutti i profili, con il nome dell'immagine e il suo scostamento. Restano in _lavoro finche' le immagini non cambiano."""
    file, deposito = (
        sorted(f for f in LAVORO.glob("????-??-??_*.npz") if ".tmp" not in f.name),
        LAVORO / "profili.npz",
    )
    nomi = np.array([f.stem for f in file])
    if deposito.exists() and "--da-capo" not in sys.argv:
        z = np.load(deposito)
        if np.array_equal(z["nomi"], nomi) and np.allclose(z["costa"], costa):
            return nomi, z["profili"], z["sposta"]
    di_lato = np.c_[-terra[:, 1], terra[:, 0]]
    xy = costa[:, None, None] + S[None, None, :, None] * terra[:, None, None]
    xy = xy + np.array(LATI)[None, :, None, None] * di_lato[:, None, None]
    riferimenti = {
        "landsat": riferimento(file, "landsat", range(2014, 2024)),
        "sentinel": riferimento(file, "sentinel", range(2018, 2024)),
    }
    with ThreadPoolExecutor(6) as gruppo:
        esiti = list(gruppo.map(lambda f: profilo(f, xy, costa, riferimenti), file))
    p, sposta = np.array([e[0] for e in esiti], "f4"), np.array([e[1] for e in esiti])
    np.savez_compressed(deposito, nomi=nomi, profili=p, sposta=sposta, costa=costa)
    return nomi, p, sposta


# ---------- dai profili alla riva ----------


def riva(v):
    """A che punto del taglio sta la riva: dove l'infrarosso arriva a meta' fra l'acqua e la prima cresta della spiaggia."""
    if not np.isfinite(v).all():
        return np.nan
    dura = np.lib.stride_tricks.sliding_window_view(v > TERRA, LUNGO).all(1)
    inizio = int(dura.argmax())
    if not dura.any() or inizio == 0:
        return np.nan
    cresta = v[inizio]
    for valore in v[inizio : inizio + CRESTA]:
        if valore < 0.9 * cresta:
            break
        cresta = max(cresta, valore)
    livello = MARE + 0.5 * (cresta - MARE)
    k = inizio + int(np.argmax(v[inizio:] >= livello))
    while k > 0 and v[k - 1] >= livello:
        k -= 1
    return np.nan if k == 0 else S[k - 1] + 2.5 * (livello - v[k - 1]) / (v[k] - v[k - 1])


def estati(nomi, p, famiglia):
    """La posizione della riva in ogni taglio e in ogni estate con almeno due immagini."""
    famiglie, anni = np.array([n.split("_")[1] for n in nomi]), np.array([int(n[:4]) for n in nomi])
    esito = np.full((p.shape[1], len(ANNI)), np.nan)
    for j, anno in enumerate(ANNI):
        sue = p[(famiglie == famiglia) & (anni == anno)]
        if len(sue) < 2:
            continue
        mediana = np.nanmedian(sue, 0)
        mediana[np.isfinite(sue).any(2).sum(0) < 2] = np.nan
        esito[:, j] = [riva(v) for v in mediana]
    return senza_salti(esito)


def senza_salti(r):
    """Via le estati isolate oltre 25 metri dalle quattro vicine, quando queste fra loro concordano."""
    esito = r.copy()
    for j in range(r.shape[1]):
        vicine = r[:, [k for k in (j - 2, j - 1, j + 1, j + 2) if 0 <= k < r.shape[1]]]
        concordi = (np.isfinite(vicine).sum(1) >= 3) & (np.nanmax(vicine, 1) - np.nanmin(vicine, 1) < 25)
        esito[concordi & (np.abs(r[:, j] - np.nanmedian(vicine, 1)) > 25), j] = np.nan
    return esito


def dalla_foto(nome, costa, terra):
    """Dove la linea tracciata sulla foto aerea incrocia ogni taglio, il tipo di costa e il giudizio di ISPRA."""
    g = gpd.read_file(LAVORO / f"{nome}.json").set_crs(4326, allow_override=True).to_crs(32633)
    tutte = g.geometry.union_all()
    dove, tipo, giudizio = (
        np.full(len(costa), np.nan),
        np.full(len(costa), "", object),
        np.full(len(costa), "", object),
    )
    for i, (c, v) in enumerate(zip(costa, terra)):
        punti = shapely.get_coordinates(shapely.LineString([c + S[0] * v, c + S[-1] * v]).intersection(tutte))
        if not len(punti):
            continue
        lungo = (punti - c) @ v
        dove[i] = lungo.min()
        r = g.iloc[g.sindex.nearest(shapely.Point(punti[lungo.argmin()]))[1][0]]
        sciolta = {"Sabbiosa": "sabbia", "Rocciosa": "roccia"}.get(r["litologia"], "altro")
        tipo[i] = "opera" if r["tipo_costa"] in (2, 3) else sciolta
        giudizio[i] = r.get("modifica_2006_2020") or ""
    return dove, tipo, giudizio


def verso_il_1950(m):
    """La riva delle carte IGM rispetto al 1984-1988, luogo per luogo. L'errore e' quello che fanno sulla costa rocciosa."""
    linea = (
        gpd.read_file(LAVORO / "igm_1950.json")
        .set_crs(4326, allow_override=True)
        .to_crs(32633)
        .geometry.union_all()
    )
    base, metri = np.nanmedian(m["landsat"][:, :5], 1), np.full(len(m["costa"]), np.nan)
    for i, (c, v) in enumerate(zip(m["costa"], m["terra"])):
        punti = shapely.get_coordinates(shapely.LineString([c - 500 * v, c + 500 * v]).intersection(linea))
        if len(punti):
            lungo = (punti - c) @ v
            metri[i] = base[i] - lungo[np.abs(lungo - base[i]).argmin()]
    luoghi = np.array([luogo(t, y) for t, y in zip(m["tratto"], m["costa"][:, 1])])
    return {
        "errore_m": round(float(np.nanpercentile(np.abs(metri[m["roccia"]]), 90))),
        "metri": {
            n: round(float(np.nanmedian(metri[m["buono"] & (luoghi == n)])))
            for n in dict.fromkeys(luoghi[m["buono"]])
        },
    }


# ---------- quanto si e' spostata ----------


def pendenza(anni, metri, prove=1000):
    """Metri all'anno, con l'intervallo al 95% ricampionando le estati."""
    k = np.random.default_rng(0).integers(0, len(anni), (prove, len(anni)))
    x, y = anni[k] - anni[k].mean(1, keepdims=True), metri[k]
    basso, alto = np.percentile((x * y).sum(1) / (x**2).sum(1), [2.5, 97.5])
    return float(np.polyfit(anni, metri, 1)[0]), float(basso), float(alto)


def si_e_rotta(serie):
    """La riva torna indietro di oltre 50 metri e poi ne recupera almeno 30: un cordone di sabbia che cede e si riforma."""
    liscia = np.array([np.nanmedian(serie[max(0, j - 1) : j + 2]) for j in range(len(serie))])
    for j in range(5, len(liscia) - 5):
        if np.nanmax(liscia[:j]) - liscia[j] > 50 and np.nanmax(liscia[j:]) - liscia[j] > 30:
            return True
    return False


def giudica(i, serie, foto):
    """Avanza o arretra solo se il movimento e' di almeno 10 metri, la tendenza e' certa e le foto aeree vanno nello stesso verso."""
    ci_sono = np.isfinite(serie)
    metri = float(np.nanmedian(serie[-5:]) - np.nanmedian(serie[:5]))
    v, basso, alto = pendenza(ANNI[ci_sono].astype("f8"), serie[ci_sono])
    certo = basso * alto > 0 and np.sign(basso) == np.sign(metri) == np.sign(foto[2] - foto[0])
    if si_e_rotta(serie):
        stato = "rotta"
    elif abs(metri) < MINIMO:
        stato = "ferma"
    else:
        stato = ("avanza" if metri > 0 else "arretra") if certo else "incerta"
    return {
        "taglio": i,
        "metri": metri,
        "velocita": (v, basso, alto),
        "stato": stato,
        "serie": serie,
        "foto": foto,
    }


def misura():
    """Tutto il calcolo, dai tagli ai giudizi."""
    tratto, costa, terra = tagli()
    nomi, p, sposta = profili(costa, terra)
    landsat, sentinel = estati(nomi, p, "landsat"), estati(nomi, p, "sentinel")
    carte = {anno: dalla_foto(nome, costa, terra) for nome, anno in FOTO.items()}
    lingua = (costa[:, 1] > LINGUA[0]) & (costa[:, 1] < LINGUA[1])
    costruita = (carte[2019][1] == "opera") | (
        carte[1999][1] == "opera"
    )  # moli e pontili: li' si vedono anche le barche
    buono = (np.abs(landsat[:, 2019 - ANNI[0]] - carte[2019][0]) <= CREDIBILE) & ~lingua & ~costruita
    roccia = buono & (carte[2019][1] == "roccia") & (carte[1999][1] == "roccia")
    base = np.nanmedian(landsat[:, :5], 1, keepdims=True)  # la riva del 1984-1988
    L, V = base - landsat, base - sentinel  # positivi verso il mare
    F = np.stack([base[:, 0] - carte[a][0] for a in FOTO.values()], 1)
    comune = np.nanmedian(L[roccia], 0)
    L, V, F = L - comune, V - np.nanmedian(V[roccia], 0), F - np.nanmedian(F[roccia], 0)
    esito = {}
    for i in np.flatnonzero(buono):
        k = [
            q
            for q in range(max(0, i - FINESTRA), min(len(L), i + FINESTRA + 1))
            if buono[q] and tratto[q] == tratto[i]
        ]
        serie = np.nanmedian(L[k], 0)
        serie[np.isfinite(L[k]).sum(0) < 3] = np.nan
        if len(k) >= 4 and np.isfinite(serie).sum() >= 30:
            esito[i] = giudica(i, serie, np.nanmedian(F[k], 0)) | {
                "sentinel": np.nanmedian(V[k], 0)[PRIMA_SENTINEL - ANNI[0] :]
            }
    return {
        "tratto": tratto, "costa": costa, "terra": terra, "nomi": nomi, "sposta": sposta, "landsat": landsat, "sentinel": sentinel,
        "L": L, "V": V, "F": F, "buono": buono, "roccia": roccia, "comune": comune, "esito": esito,
        "tipo": carte[2019][1], "tipo_1999": carte[1999][1], "giudizio": carte[2019][2],
    }  # fmt: skip


# ---------- le immagini di Isola Lunga ----------


def quadro():
    ovest, sud, est, nord = QUADRO
    return np.stack(np.meshgrid(np.arange(ovest + 5, est, 10), np.arange(nord - 5, sud, -10)), -1).astype(
        "f8"
    )


def bande(file, sposta, xy):
    """Quattro bande in riflettanza sul quadro di Isola Lunga, senza il riflesso del mare. Vuoto se ci sono nubi."""
    z, famiglia = np.load(file), file.stem.split("_")[1]
    _, vuoto, nubi, griglia, griglia_nubi = apri(file)
    if map_coordinates(nubi.astype("f4"), posto(xy, griglia_nubi), order=0, mode="nearest").mean() > NUBI:
        return None
    dove, esito = posto(xy + sposta, griglia), []
    y = AREA[famiglia][3] - 10 * np.arange(FORMA[0]) - 5
    for nome in BANDE:
        if famiglia == "landsat":
            b = spline_filter(riempi(z[nome] * 2.75e-5 - 0.2, vuoto), 3)
        else:
            b = (z[nome].astype("f4") - np.where(y > CUCITURA, *z["zero"])[:, None]) / 1e4
        esito.append(
            map_coordinates(b, dove, order=3 if famiglia == "landsat" else 1, mode="nearest", prefilter=False)
        )
    esito = np.array(esito, "f4")
    esito[:, map_coordinates(vuoto.astype("f4"), dove, order=1, mode="nearest") > 0.05] = np.nan
    riflesso = np.nanmedian(esito[3][:, :60])  # il mare aperto sta a ovest
    return None if not riflesso < BRILLIO else esito - max(riflesso - MARE, 0)


def mediane(nomi, sposta):
    """La mediana di ogni estate: Landsat fino al 2015, poi Sentinel-2. Con i satelliti e il numero di immagini."""
    xy, esito = quadro(), {}
    for anno in ANNI:
        famiglia = "sentinel" if anno >= PRIMA_SENTINEL else "landsat"
        suoi = [k for k, n in enumerate(nomi) if n.startswith(f"{anno}-") and f"_{famiglia}_" in n]
        with ThreadPoolExecutor(6) as gruppo:
            pila = list(gruppo.map(lambda k: bande(LAVORO / f"{nomi[k]}.npz", sposta[k], xy), suoi))
        buone = [(nomi[k].split("_")[2], b) for k, b in zip(suoi, pila) if b is not None]
        sigle = sorted({"Sentinel-2" if famiglia == "sentinel" else f"Landsat {s}" for s, _ in buone})
        esito[int(anno)] = {
            "bande": np.nanmedian([b for _, b in buone], 0),
            "famiglia": famiglia,
            "satelliti": " e ".join(sigle),
            "immagini": len(buone),
        }
    return esito


def sfondo_del_sito():
    """I colori dello sfondo satellitare del sito, sul quadro di Isola Lunga."""
    ovest, sud, est, nord = QUADRO
    raggio = 20037508.342789244
    lato = 2 * raggio / 2**13
    x, y = rio.warp.transform(32633, 3857, [ovest, est, est, ovest], [nord, nord, sud, sud])
    colonne = range(int((min(x) + raggio) // lato), int((max(x) + raggio) // lato) + 1)
    righe = range(int((raggio - max(y)) // lato), int((raggio - min(y)) // lato) + 1)
    tessere = [
        [np.asarray(Image.open(DATI / f"sfondo/13/{c}/{r}.webp").convert("RGB")) for c in colonne]
        for r in righe
    ]
    tela = np.concatenate([np.concatenate(riga, 1) for riga in tessere])
    passo = lato / 512
    arrivo = np.zeros((3, (nord - sud) // 10, (est - ovest) // 10), "f4")
    reproject(
        np.moveaxis(tela, -1, 0).astype("f4"),
        arrivo,
        src_transform=Affine(passo, 0, colonne[0] * lato - raggio, 0, -passo, raggio - righe[0] * lato),
        src_crs=3857,
        dst_transform=Affine(10, 0, ovest, 0, -10, nord),
        dst_crs=32633,
        resampling=Resampling.average,
    )
    return arrivo


def fotogrammi(scelte, costa):
    """Le estati con i colori dello sfondo del sito: prima tutte come l'ultima, poi da quella allo sfondo."""
    xy, sfondo, ultima = quadro(), sfondo_del_sito(), scelte[max(scelte)]
    lontano = (
        shapely.distance(shapely.points(xy), shapely.multipoints(costa)) > 150
    )  # vicino alla riva i colori cambiano davvero
    quote = np.linspace(0, 1, 60)

    def parti(e):
        """Acqua e terra, sfumate sul bordo, e i punti che sono solo una cosa."""
        infrarosso = np.nan_to_num(e["bande"][3])
        acqua = gaussian_filter(np.clip((0.12 - infrarosso) / 0.06 + 0.5, 0, 1), 0.7)
        visti = np.isfinite(e["bande"]).all(0)
        return (("acqua", acqua, (acqua > 0.97) & visti), ("terra", 1 - acqua, (acqua < 0.03) & visti))

    modello = np.nan_to_num(ultima["bande"])
    curve, di_riferimento = {}, {}
    for tipo, _, puri in parti(ultima):
        di_riferimento[tipo] = lontano & puri
        for c, banda in enumerate((2, 1, 0)):
            da, a = modello[banda][lontano & puri], sfondo[c][lontano & puri]
            curve[c, tipo] = np.quantile(da, quote), np.quantile(a, quote)
    alto, largo = xy.shape[:2]
    tela = np.zeros((-(-len(scelte) // COLONNE) * alto, COLONNE * largo, 3), "u1")
    for k, anno in enumerate(sorted(scelte)):
        e, colori = scelte[anno], []
        valori = np.nan_to_num(e["bande"])
        morbido = {"acqua": 1.8 if e["famiglia"] == "landsat" else 0.4, "terra": 0.4}
        for c, banda in enumerate((2, 1, 0)):
            misto = 0
            for tipo, quanto, puri in parti(e):
                qui = lontano & puri & di_riferimento[tipo]
                da, a = (np.quantile(q[banda][qui], [0.1, 0.5, 0.9]) for q in (valori, modello))
                forza = np.clip((a[2] - a[0]) / max(da[2] - da[0], 1e-4), 0.6, 1.4)
                pari = a[1] + (dai_vicini(valori[banda], puri, morbido[tipo]) - da[1]) * forza
                misto = misto + np.interp(pari, *curve[c, tipo]) * quanto
            colori.append(
                np.where(np.isfinite(e["bande"][3]), misto, sfondo[c])
            )  # dove manca l'immagine resta lo sfondo
        r, q = divmod(k, COLONNE)
        tela[r * alto : (r + 1) * alto, q * largo : (q + 1) * largo] = np.clip(
            np.stack(colori, -1), 0, 255
        ).astype("u1")
    Image.fromarray(tela).save(DATI / "riva" / "estati_isola.webp", quality=80, method=6)
    ovest, sud, est, nord = QUADRO
    return {
        "file": "dati/riva/estati_isola.webp",
        "largo": largo,
        "alto": alto,
        "colonne": COLONNE,
        "angoli": angoli(ovest, nord, est - ovest, nord - sud),
    }


def punta_sud(scelte):
    """Fin dove arriva a sud la terra emersa collegata all'isola: est e nord, estate per estate."""
    x, y = np.moveaxis(quadro(), -1, 0)
    fine = []
    for e in scelte.values():
        emersa = np.nan_to_num(e["bande"][3]) > SOGLIA[e["famiglia"]]
        pezzi, _ = label(emersa, np.ones((3, 3)))
        radice = np.unique(pezzi[emersa & (y > 4191900) & (y < 4192200) & (x > 275150) & (x < 275600)])
        isola = np.isin(pezzi, radice[radice > 0]) & (y < 4192200)
        fine.append((x[isola][y[isola].argmin()], y[isola].min()))
    return np.array(fine)


# ---------- quello che va nel sito ----------


def luogo(tratto, y):
    return next(nome for nome, fine in LUOGHI[tratto] if y > fine)


def gradi(punti):
    x, y = rio.warp.transform(32633, 4326, *np.atleast_2d(punti).T)
    return np.round(np.c_[x, y], 6).tolist()


def oggi(m):
    """Dove la riva delle ultime tre estati incrocia ogni taglio."""
    dove = np.nanmedian(m["sentinel"][:, -3:], 1)
    dove = np.where(np.isfinite(dove), dove, np.nanmedian(m["landsat"][:, -3:], 1))
    return m["costa"] + dove[:, None] * m["terra"]


def a_parole(e):
    metri = f"{abs(round(e['metri']))} m"
    return {
        "avanza": f"Avanzata di {metri}",
        "arretra": f"Arretrata di {metri}",
        "ferma": "Ferma",
        "rotta": "Cordone rotto e riformato",
        "incerta": "Non si può dire",
    }[e["stato"]]


def riva_di_oggi(m):
    """La riva di oggi a pezzi di 50 metri, ognuno con il suo giudizio."""
    q, elementi = oggi(m), []
    for i, e in m["esito"].items():
        vicini = [
            k
            for k in (i - 1, i + 1)
            if 0 <= k < len(q) and m["buono"][k] and m["tratto"][k] == m["tratto"][i]
        ]
        punti = {k: (q[i] + q[k]) / 2 for k in vicini if np.hypot(*(q[i] - q[k])) < 150}
        linea = [punti.get(i - 1), q[i], punti.get(i + 1)]
        linea = gradi([p for p in linea if p is not None])
        if len(linea) > 1:
            dati = {
                "taglio": int(i),
                "luogo": luogo(m["tratto"][i], m["costa"][i, 1]),
                "stato": e["stato"],
                "metri": round(e["metri"]),
                "detto": a_parole(e),
            }
            forma = {"type": "LineString", "coordinates": linea}
            elementi.append({"type": "Feature", "properties": dati, "geometry": forma})
    return {"type": "FeatureCollection", "features": elementi}


def ettari(m, valori):
    """Quanta spiaggia in piu' o in meno sul lato mare dell'isola, dal cordone alla punta sud."""
    lato = np.flatnonzero((m["tratto"] == ISOLA) & (m["costa"][:, 1] < LUOGHI[ISOLA][0][1]))
    v = valori[lato]
    ci_sono = np.flatnonzero(np.isfinite(v))
    return np.interp(np.arange(len(v)), ci_sono, v[ci_sono]) * PASSO / 1e4, lato


def cordone(per_anno, esito, costa):
    """Quando il cordone di sabbia a nord-ovest dell'isola e' stato piu' largo, quando e' sparito e quando la riva e' tornata."""
    massimo = int(per_anno.argmax())
    sparito = next(j for j in range(massimo, len(ANNI)) if per_anno[j] < 0)
    tornato = next(j for j in range(sparito, len(ANNI)) if per_anno[j] >= 0)
    suoi = [e["serie"] for i, e in esito.items() if e["stato"] == "rotta"]
    return {
        "massimo": int(ANNI[massimo]),
        "ettari": round(float(per_anno[massimo]), 1),
        "metri": round(float(np.nanmax(suoi))),
        "sparito": int(ANNI[sparito]),
        "tornato": int(ANNI[tornato]),
    }


def riassunto(m, punte):
    """I numeri che si leggono nel sito."""
    L, F, esito, y = m["L"], m["F"], m["esito"], m["costa"][:, 1]
    stati = [e["stato"] for e in esito.values()]
    caso = np.random.default_rng(0)
    giri = []
    for _ in range(500):
        prime, ultime = caso.integers(0, 5, 5), 38 + caso.integers(0, 5, 5)
        giri.append(ettari(m, np.nanmedian(L[:, ultime], 1) - np.nanmedian(L[:, prime], 1))[0].sum())
    in_piu, lato = ettari(m, np.nanmedian(L[:, -5:], 1) - np.nanmedian(L[:, :5], 1))
    per_anno = np.array([ettari(m, L[:, j])[0] for j in range(len(ANNI))])
    del_cordone = y[lato] > LUOGHI[ISOLA][1][1]
    ultimo = max(i for i, e in esito.items() if e["stato"] == "avanza" and m["tratto"][i] == ISOLA)
    terraferma = [e for i, e in esito.items() if m["tratto"][i] == 0]
    indietro = [e for e in terraferma if e["stato"] == "arretra"]
    tratti = []  # pezzi di costa che arretrano, di seguito
    for e in indietro:
        if not tratti or e["taglio"] - tratti[-1][-1] > 3:
            tratti.append([])
        tratti[-1].append(e["taglio"])
    lungo = max(tratti, key=len)
    roccia = [abs(e["metri"]) for i, e in esito.items() if m["roccia"][i]]
    sette = np.array(
        [np.nanmedian(e["serie"][34:37]) - np.nanmedian(e["serie"][14:17]) for e in esito.values()]
    )
    foto = np.array([e["foto"][2] - e["foto"][0] for e in esito.values()])
    buoni = np.isfinite(sette) & np.isfinite(foto)
    return {
        "km": {
            s: round(stati.count(s) * PASSO / 1000, 1)
            for s in ("avanza", "arretra", "ferma", "rotta", "incerta")
        },
        "ettari": [round(float(v)) for v in (in_piu.sum(), *np.percentile(giri, [2.5, 97.5]))],
        "ettari_per_anno": {
            "cordone": np.round(per_anno[:, del_cordone].sum(1), 1).tolist(),
            "a_sud": np.round(per_anno[:, ~del_cordone].sum(1), 1).tolist(),
        },
        "cordone": cordone(per_anno[:, del_cordone].sum(1), esito, m["costa"]),
        "avanza_fino_a_m": round(float(np.hypot(*(oggi(m)[ultimo] - punte[-1]))) / 50) * 50,
        "punta_sud_m": [int(v) for v in np.median(punte[:5, 1]) - punte[:, 1]],
        "birgi": {
            "ferma": round(sum(e["stato"] == "ferma" for e in terraferma) / len(terraferma), 2),
            "arretra_km": round(len(indietro) * PASSO / 1000, 1),
            "arretra_m": round(float(np.median([e["metri"] for e in indietro]))),
            "tratti": len(tratti),
            "piu_lungo": luogo(0, y[lungo[len(lungo) // 2]]),
        },
        "controlli": {
            "roccia_m": round(float(np.percentile(roccia, 90))),
            "foto_m": round(float(np.median(np.abs(sette - foto)[buoni]))),
            "foto_r": round(float(np.corrcoef(sette[buoni], foto[buoni])[0, 1]), 2),
            "satelliti_m": round(
                float(np.nanmedian([np.abs(e["serie"][32:] - e["sentinel"]) for e in esito.values()]))
            ),
            "ettari_foto": round(float(ettari(m, F[:, 2] - F[:, 0])[0].sum()), 1),
            "ettari_satellite": round(
                float(ettari(m, np.nanmedian(L[:, 34:37], 1) - np.nanmedian(L[:, 14:17], 1))[0].sum()), 1
            ),
        },
        "verso_il_1950": verso_il_1950(m),
        "immagini": len(m["nomi"]),
    }


def quanto_si_muove(e):
    """Lo spostamento; per il cordone, che e' tornato dov'era, l'escursione. I punti incerti vengono per ultimi."""
    if e["stato"] == "rotta":
        return 1000 + np.nanmax(e["serie"]) - np.nanmin(e["serie"])
    return -1 if e["stato"] == "incerta" else abs(e["metri"])


def interi(valori):
    return [None if not np.isfinite(v) else round(float(v)) for v in valori]


def main():
    m = misura()
    cartella = DATI / "riva"
    scelte = mediane(m["nomi"], m["sposta"])
    film, punte, qui = fotogrammi(scelte, m["costa"][m["tratto"] == ISOLA]), punta_sud(scelte), oggi(m)
    (cartella / "costa_esterna.geojson").write_text(
        json.dumps(riva_di_oggi(m), ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    righe, posti = [], []
    for i, e in m["esito"].items():
        (lon, lat), nome = gradi(qui[i])[0], luogo(m["tratto"][i], m["costa"][i, 1])
        righe.append(
            {
                "taglio": int(i), "luogo": nome, "lat": lat, "lon": lon, "stato": e["stato"], "spostamento_m": round(e["metri"]),
                **{k: round(v, 2) for k, v in zip(("velocita_m_anno", "velocita_bassa", "velocita_alta"), e["velocita"])},
                **{f"foto_{a}_m": v for a, v in zip(FOTO.values(), interi(e["foto"]))},
                **{f"m_{a}": v for a, v in zip(ANNI, interi(e["serie"]))},
            }  # fmt: skip
        )
        posti.append([int(i), nome, lon, lat, e["stato"], round(e["metri"]), [round(v, 1) for v in e["velocita"]], interi(e["serie"]), interi(e["sentinel"]), interi(e["foto"])])  # fmt: skip
    with open(cartella / "costa_esterna.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, righe[0], lineterminator="\n")
        w.writeheader()
        w.writerows(righe)
    di_piu = {}
    for nome, dove in SCELTI.items():
        suoi = [i for i in m["esito"] if luogo(m["tratto"][i], m["costa"][i, 1]) == dove]
        di_piu[nome] = int(max(suoi, key=lambda i: quanto_si_muove(m["esito"][i])))
    contenuto = {
        "estati": [[a, e["satelliti"], e["immagini"]] for a, e in scelte.items()],
        "sentinel_dal": PRIMA_SENTINEL,
        "foto": list(FOTO.values()),
        "scelti": di_piu,
        "tagli": posti,
        "riassunto": riassunto(m, punte),
        "fotogrammi": film,
    }
    (cartella / "costa.json").write_text(
        json.dumps(contenuto, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    print(len(posti), "punti,", contenuto["riassunto"])
    print("si aprono:", di_piu)


if __name__ == "__main__":
    main()
