"""Profondita' del mare fino a 25 metri, da Capo Lilibeo a Trapani, Favignana e Levanzo: il blu e il verde di Sentinel-2.

Vicino a riva comanda la luce rossa (prepara_batimetria_mare.py), che pero' oltre i 4 metri non torna piu'. Restano blu e verde: arrivano
a 25 metri, ma cambiano anche con il fondo. Una prateria a 8 metri e' piu' scura dell'acqua profonda, la sabbia piu' chiara. Una formula
che lega il colore alla profondita' qui sbaglia di 5-10 metri sulla sabbia. Si usa invece un piccolo modello dell'acqua, con tre incognite
per ogni punto: la profondita', quanta sabbia c'e' (il resto e' prateria) e quanto l'acqua e' torbida.

    colore = (sabbia * S + (1 - sabbia) * P) * exp(-k * profondita') + torbido * T          per il blu, il verde e il rosso

I colori sono differenze dall'acqua profonda, dove il fondo non si vede. S, P, k e T sono i numeri del fondo e dell'acqua: dodici in tutto,
gli stessi ovunque. Si tarano sui rilievi raccolti da EMODnet (Istituto Idrografico della Marina, CoNISMa e Universita' di Palermo), solo
nelle celle misurate davvero: dove mancano rilievi EMODnet ripiega su GEBCO, che qui sbaglia di molti metri.

Poi, dove i rilievi sono vicini e l'acqua e' piu' fonda di 5-10 metri, si aggiunge la differenza media fra rilievi e satellite nei
500 metri attorno. Verso riva la mappa si raccorda con quella tarata sul laser, che li' e' molto piu' precisa.

Chi giudica:
- i rilievi stessi, in riquadri di 3 e di 6 chilometri tolti a turno dalla taratura;
- il laser di ICESat-2, che qui non entra mai nella taratura.

Prima servono scarica_batimetria_mare.py e prepara_batimetria_mare.py. Oltre a requisiti.txt serve scipy. Scrive:
    dati/geotiff/profondita_largo.tif      profondita' e, nella seconda banda, la sua incertezza
    dati/profondita/laser_largo.csv        i tratti del laser oltre i 3 metri, con la stima della mappa
    dati/profondita/largo.json             errori e numeri per il sito
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio as rio
from affine import Affine
from pyproj import Transformer
from rasterio.features import geometry_mask, rasterize
from rasterio.warp import Resampling, reproject
from scipy.ndimage import (
    binary_closing,
    binary_dilation,
    distance_transform_edt,
    gaussian_filter,
    label,
    uniform_filter,
    zoom,
)
from scipy.optimize import least_squares

from costa import costa_egadi
from prepara_batimetria import COPERTA, DATI, DUBBIO, incertezza
from prepara_batimetria_mare import PORTI, laser
from prepara_temperatura import UTM, confini
from scarica_batimetria_mare import AREA, LAVORO, TAGLIO
from scarica_icesat import FASCI

CELLA = 20  # metri
FORMA = (AREA[3] - AREA[1]) // CELLA, (AREA[2] - AREA[0]) // CELLA
GRIGLIA = Affine(CELLA, 0, AREA[0], 0, -CELLA, AREA[3])
RIGA_TAGLIO = (AREA[3] - TAGLIO) // CELLA
BANDE = ("blue", "green", "red", "nir")
PROFONDA = 60  # metri: oltre, dal fondo non torna niente. Li' si legge il colore dell'acqua
BLOCCO = 5  # celle: la taratura si fa su quadrati di 100 metri, come le celle di EMODnet
RILIEVI = ("IIM_", "CoNISMa", "italy2006")  # le fonti di EMODnet che sono misure
LIMITE = 25  # metri
RIVA = 40
MACCHIA = 4.0  # ettari
VICINI = 500  # metri: attorno a questa distanza un rilievo corregge il satellite. Con 1.000 l'errore sui rilievi stessi e' piu' alto
FASCE = (3, 6, 10, 15, 20, 25)

# I numeri dell'acqua e del fondo: valore di partenza, minimo e massimo. Colori in riflettanza per 10.000, k in 1 / metro.
NUMERI = {
    "S_blu": (330, 120, 1500),
    "P_blu": (-105, -260, -20),
    "k_blu": (0.08, 0.04, 0.15),
    "S_verde": (470, 200, 2500),
    "P_verde": (65, 5, 260),
    "k_verde": (0.117, 0.08, 0.25),
    "S_rosso": (700, 100, 3000),
    "P_rosso": (20, -80, 300),
    "k_rosso": (0.75, 0.4, 1.4),
    "T_blu": (0.8, -1, 4),
    "T_verde": (1.1, -0.5, 5),
    "infrarosso": (
        0.6,
        0,
        1.3,
    ),  # quanto togliere dell'infrarosso vicino, che nell'acqua profonda dovrebbe essere zero
}
INIZIO, MINIMO, MASSIMO = np.array(list(NUMERI.values())).T
SCALA = np.maximum(np.abs(INIZIO), 0.05)
SABBIA = (
    -0.35,
    8,
)  # quota possibile: S e' la sabbia comune davanti allo Stagnone, quella bianca di Favignana riflette molto di piu'
PROVE = np.concatenate([np.arange(0.5, 6, 0.2), np.arange(6, 45.1, 0.3)])  # le profondita' fra cui si cerca


# -------------------- IL MODELLO --------------------


def verde_di_troppo(z, blu, verde, rosso, p):
    """Se il fondo fosse a z: quanto verde si aspetta il modello oltre a quello misurato, e con quale quota di sabbia."""
    sb, pb, kb, sv, pv, kv, sr, pr, kr, tb, tv, _ = p
    luce, luce_rossa = np.exp(-kb * z), np.exp(-kr * z)
    sabbia = np.clip((blu / luce - pb) / (sb - pb), *SABBIA)
    for _ in range(2):
        torbido = rosso - (sabbia * sr + (1 - sabbia) * pr) * luce_rossa
        sabbia = ((blu - tb * torbido) / luce - pb) / (sb - pb)
    atteso = (sabbia * sv + (1 - sabbia) * pv) * np.exp(-kv * z) + tv * torbido
    return atteso - verde, sabbia


def profondita(colori, p, pezzo=60000, dimmi_quali=False):
    """La profondita' di ogni punto. Si parte dal largo e si sale: vale la prima in cui il verde torna, con una quota di sabbia possibile.

    Se non torna da nessuna parte vale la piu' vicina, e chi vuole puo' sapere quali punti sono cosi'.
    """
    esito, trovate = np.full(len(colori), np.nan), np.zeros(len(colori), bool)
    for a in range(0, len(colori), pezzo):
        c = np.asarray(colori[a : a + pezzo], float)
        blu, verde, rosso = (c[:, i : i + 1] - p[-1] * c[:, 3:4] for i in range(3))
        troppo, sabbia = verde_di_troppo(PROVE[None], blu, verde, rosso, p)
        possibile = (sabbia > SABBIA[0]) & (sabbia < SABBIA[1])
        passa = (troppo[:, :-1] >= 0) & (troppo[:, 1:] < 0) & possibile[:, :-1] & possibile[:, 1:]
        k = np.arange(len(c))
        qui = passa.shape[1] - 1 - passa[:, ::-1].argmax(1)
        sopra, sotto = troppo[k, qui], troppo[k, qui + 1]
        esatta = PROVE[qui] + (PROVE[qui + 1] - PROVE[qui]) * sopra / np.where(
            sopra == sotto, 1, sopra - sotto
        )
        piu_vicina = PROVE[np.where(possibile, np.abs(troppo), 1e9).argmin(1)]
        esito[a : a + pezzo] = np.where(passa.any(1), esatta, piu_vicina)
        trovate[a : a + pezzo] = passa.any(1)
    return (esito, trovate) if dimmi_quali else esito


def tara(colori, vera, giri=40):
    """I dodici numeri che fanno tornare i rilievi. I pochi molto lontani contano poco."""

    def scarto(q):
        return np.clip(profondita(colori, q * SCALA) - np.minimum(vera, 40), -12, 12)

    trovati = least_squares(
        scarto,
        INIZIO / SCALA,
        loss="soft_l1",
        f_scale=1.2,
        diff_step=0.02,
        max_nfev=giri,
        bounds=(MINIMO / SCALA, MASSIMO / SCALA),
    )
    return trovati.x * SCALA


# -------------------- IL COLORE DEL MARE --------------------


def acqua():
    """Il mare di ogni cella, quello un po' lontano da terra e la laguna, che ha la sua mappa."""
    mare = gpd.GeoSeries([costa_egadi()], crs=3857).to_crs(UTM).iloc[0]
    laguna = confini()[0]["laguna"]
    tutta = mare.buffer(5).union(laguna.buffer(5)).buffer(-5)
    maschera = lambda forma: geometry_mask([forma], FORMA, GRIGLIA, invert=True)
    return maschera(tutta.buffer(-25)), maschera(tutta.buffer(-60)), maschera(laguna.buffer(100))


def emodnet():
    """La profondita' di EMODnet sulla nostra griglia e le celle che vengono da un rilievo."""
    fondale = np.full(FORMA, np.nan, "f4")
    with rio.open(LAVORO / "emodnet.tif") as d:
        reproject(
            -d.read(1).astype("f4"),
            fondale,
            src_transform=d.transform,
            src_crs=d.crs,
            dst_transform=GRIGLIA,
            dst_crs=f"EPSG:{UTM}",
            resampling=Resampling.bilinear,
        )
    fonti = gpd.read_file(LAVORO / "emodnet_fonti.geojson")
    fonti = fonti[(fonti.release == "2024") & fonti.identifier.str.startswith(RILIEVI)].to_crs(UTM)
    return fondale, rasterize(fonti.geometry, FORMA, transform=GRIGLIA).astype(bool)


def a_venti_metri(valori):
    if valori.shape == FORMA:
        return valori.astype("f4")
    quattro = valori.astype("f4").reshape(FORMA[0], 2, FORMA[1], 2)
    return np.where((quattro > -30000).all((1, 3)), quattro.mean((1, 3)), -32768)


def giorno(file):
    """I colori di un giorno senza riflesso (B11) e senza foschia (il mare profondo). Vuoto se di mare profondo se ne vede poco."""
    d, (bagnata, lontana, _), (fondale, _) = np.load(file), _comune["acqua"], _comune["emodnet"]
    coperta = binary_dilation(np.isin(d["scl"], COPERTA), iterations=4)
    infrarosso = a_venti_metri(d["swir16"])
    vista = bagnata & ~coperta & (infrarosso > -30000) & (infrarosso < 1200)
    pulita = lontana & ~coperta & (infrarosso < 800)
    peso = gaussian_filter(pulita.astype("f4"), 4)
    riflesso = gaussian_filter(np.where(pulita, infrarosso, 0), 4) / np.maximum(peso, 1e-3)
    vista &= peso > 0.02
    fonda, nord = vista & (fondale > PROFONDA), np.indices(FORMA)[0] < RIGA_TAGLIO
    if min((fonda & nord).sum(), (fonda & ~nord).sum()) < 3000:
        return None
    colori = []
    for banda in BANDE:
        v = a_venti_metri(d[banda])
        v = np.where(vista & (v > -30000), v - riflesso, np.nan)
        for lato in (nord, ~nord):
            v[lato] -= np.nanmedian(v[fonda & lato])
        colori.append(v)
    rumore = float(np.nanstd(colori[BANDE.index("green")][fonda]))
    return file.stem, np.stack(colori).astype("f4"), rumore, vista.sum() / bagnata.sum()


def senza_scalino(colori, fascia=15, largo=60, respiro=250):
    """Le due tessere di Sentinel-2 si toccano lungo una linea, e il cielo di ognuna e' corretto un po' a modo suo.

    Lo scalino si misura lungo la linea, dove l'acqua e' fonda, e si spande su qualche chilometro da una parte e dall'altra.
    """
    r = np.arange(FORMA[0]) - RIGA_TAGLIO + 0.5
    forma = 0.5 * np.sign(r) * np.exp(-np.abs(r) / respiro)
    verde = colori[BANDE.index("green"), RIGA_TAGLIO]
    for banda in colori:
        sopra, sotto = banda[RIGA_TAGLIO - fascia : RIGA_TAGLIO], banda[RIGA_TAGLIO : RIGA_TAGLIO + fascia]
        buone = np.isfinite(sopra).all(0) & np.isfinite(sotto).all(0) & (np.abs(verde) < 60)
        salto = np.where(buone, np.nan_to_num(sotto.mean(0) - sopra.mean(0)), 0)
        salto = gaussian_filter(salto, largo) / np.maximum(gaussian_filter(buone.astype(float), largo), 0.02)
        banda -= forma[:, None] * salto[None]
    return colori


def composito():
    """La mediana dei giorni con il mare profondo piu' uniforme: onde, riflessi e velature li fanno scartare."""
    file = sorted((LAVORO / "sentinel").glob("20??-??-??.npz"))
    with ProcessPoolExecutor(6, initializer=prepara) as gruppo:
        letti = [r for r in gruppo.map(giorno, file) if r]
    soglia = 1.8 * np.median([rumore for _, _, rumore, _ in letti])
    buoni = [(nome, c) for nome, c, rumore, vista in letti if rumore < soglia and vista > 0.5]
    return [n for n, _ in buoni], senza_scalino(np.nanmedian(np.stack([c for _, c in buoni]), 0))


def media(valori, buoni, lato):
    peso = uniform_filter(buoni.astype(float), lato)
    return uniform_filter(np.where(buoni, valori, 0).astype(float), lato) / np.maximum(peso, 1e-6)


def liscia(colori, buoni, lato):
    """Blu, verde e rosso su `lato` celle; l'infrarosso, che serve solo a correggere, su piu' celle."""
    return np.stack([media(b, buoni, lato if k < 3 else 9) for k, b in enumerate(colori)], -1)


# -------------------- LA TARATURA E CHI LA GIUDICA --------------------


class Rilievi:
    """I quadrati di 100 metri in cui EMODnet viene da una misura, con il loro colore."""

    def __init__(self, colori, buoni, fondale, misurate):
        taglio = np.s_[BLOCCO // 2 :: BLOCCO, BLOCCO // 2 :: BLOCCO]
        vera = media(np.nan_to_num(fondale), buoni, BLOCCO)[taglio]
        pieni = (uniform_filter(buoni.astype(float), BLOCCO) > 0.99)[taglio]
        dove = pieni & misurate[taglio] & (vera > 2.5) & (vera < PROFONDA)
        self.forma, (self.riga, self.colonna) = vera.shape, np.nonzero(dove)
        self.vera, self.colori = vera[dove], liscia(colori, buoni, BLOCCO)[taglio][dove]

    def campione(self, quali, quanti):
        """Quadrati presi a caso, ma tanti per ogni fascia di cinque metri."""
        q = np.flatnonzero(quali)
        fascia = np.minimum(self.vera[q] // 5, 7).astype(int)
        peso = 1 / np.bincount(fascia, minlength=8)[fascia]
        caso = np.random.default_rng(0)
        return caso.choice(q, min(quanti, len(q)), replace=False, p=peso / peso.sum())

    def differenza(self, stima, quali):
        """Rilievi meno satellite, mediata nei 500 metri attorno; dove non ci sono rilievi si spegne."""
        q = quali & (self.vera < 33)
        somma, peso = np.zeros(self.forma), np.zeros(self.forma)
        somma[self.riga[q], self.colonna[q]] = np.clip(self.vera - stima, -8, 8)[q]
        peso[self.riga[q], self.colonna[q]] = 1
        raggio = VICINI / (CELLA * BLOCCO)
        return gaussian_filter(somma, raggio) / (gaussian_filter(peso, raggio) + 0.08)

    def alla_cieca(self, lavoro):
        """Un riquadro stimato senza averlo visto: solo con il satellite, e corretto con i rilievi attorno."""
        lato, riquadro = lavoro
        fuori = self.riquadri(lato) != riquadro
        q = self.campione(fuori, 1800)
        stima = profondita(self.colori, tara(self.colori[q], self.vera[q], 25))
        corretta = stima + quanto_correggere(stima) * self.differenza(stima, fuori)[self.riga, self.colonna]
        return lato, ~fuori, stima[~fuori], corretta[~fuori]

    def riquadri(self, lato):
        n = lato // (CELLA * BLOCCO)
        return self.riga // n * 1000 + self.colonna // n


def quanto_correggere(z):
    """Niente fino a 5 metri, dove il satellite da solo e' piu' preciso delle celle da 100 metri; tutto da 10 in giu'."""
    return np.clip((z - 5) / 5, 0, 1)


def tabella(stima, vera):
    """Per ogni fascia di profondita': da, a, errore medio e scarto in metri, quanti."""
    righe = []
    for da, a in zip(FASCE, FASCE[1:]):
        e = (stima - vera)[(vera >= da) & (vera < a)]
        righe.append([da, a, round(float(np.abs(e).mean()), 1), round(float(e.mean()), 1), len(e)])
    return righe


# -------------------- USCITE --------------------


def vicina_a_riva():
    """La mappa di prepara_batimetria_mare.py, isole comprese, sulle nostre celle."""
    vicina = np.full(FORMA, np.nan, "f4")
    with rio.open(LAVORO / "riva.tif") as d:
        reproject(
            d.read(1, masked=True).filled(np.nan).astype("f4"),
            vicina,
            src_transform=d.transform,
            src_crs=d.crs,
            dst_transform=GRIGLIA,
            dst_crs=d.crs,
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=Resampling.average,
        )
    return vicina


def plausibile(mappa, certa):
    """Dove il modello non trova una soluzione esatta il valore piu' vicino vale solo se somiglia a quelli attorno."""
    vicina = vicina_a_riva()
    sicura = np.where(np.isfinite(vicina), vicina, np.where(certa, mappa, np.nan))
    c_e = np.isfinite(sicura)
    peso = gaussian_filter(c_e.astype(float), 8)
    attorno = gaussian_filter(np.where(c_e, sicura, 0), 8) / np.maximum(peso, 1e-6)
    somiglia = (peso > 0.02) & (np.abs(mappa - attorno) < np.maximum(2, 0.25 * attorno))
    return np.where(certa | somiglia, mappa, np.nan)


def raccorda(mappa, bagnata):
    """Verso riva la mappa tarata sul laser vale di piu': qui si prende quella, e nei 300 metri dopo ci si arriva poco a poco."""
    vicina = vicina_a_riva()
    c_e = np.isfinite(vicina) & np.isfinite(mappa)
    peso = gaussian_filter(c_e.astype(float), 6)
    salto = gaussian_filter(np.where(c_e, vicina - mappa, 0), 6) / np.maximum(peso, 1e-3)
    lontano = distance_transform_edt(~c_e) * CELLA
    mappa = mappa + np.where(peso > 1e-3, salto, 0) * np.clip(1 - lontano / 300, 0, 1) ** 2
    return np.where(c_e, vicina, np.where(bagnata, mappa, np.nan)), c_e


def pulisci(mappa):
    """Solo fino a 25 metri, senza pezzetti isolati."""
    larga = media(np.nan_to_num(mappa, nan=40), np.isfinite(mappa), 7)
    tieni = np.isfinite(mappa) & (larga <= LIMITE) & (mappa <= LIMITE + 3)
    tieni = binary_closing(tieni, iterations=3) & np.isfinite(mappa)
    pezzi, _ = label(tieni)
    grandi = np.bincount(pezzi.ravel()) * CELLA**2 / 1e4 >= MACCHIA
    grandi[0] = False
    return np.where(grandi[pezzi], np.clip(mappa, 0.05, LIMITE), np.nan)


def scrivi(mappa, dubbio, giorni):
    righe, colonne = (np.flatnonzero(np.isfinite(mappa).any(k)) for k in (1, 0))
    alto, lato = righe[0], colonne[0]
    taglio = np.s_[alto : righe[-1] + 1, lato : colonne[-1] + 1]
    profilo = dict(
        driver="GTiff",
        height=mappa[taglio].shape[0],
        width=mappa[taglio].shape[1],
        count=2,
        dtype="float32",
        crs=f"EPSG:{UTM}",
        transform=GRIGLIA * Affine.translation(lato, alto),
        nodata=-9999,
        compress="deflate",
        predictor=3,
    )
    testi = "Profondita', metri sotto il livello tipico dell'acqua", DUBBIO
    with rio.open(DATI / "geotiff" / "profondita_largo.tif", "w", **profilo) as d:
        for k, (valori, testo) in enumerate(zip((mappa, dubbio), testi), 1):
            v = valori[taglio]
            d.write(np.where(np.isfinite(v), v, -9999).astype("f4"), k)
            d.set_band_description(k, testo)
        d.update_tags(passaggi=len(giorni))


_comune = {}


def prepara(altro=None):
    """Quello che serve anche nei processi figli."""
    if altro is None:
        _comune.update(acqua=acqua(), emodnet=emodnet())
    else:
        _comune.update(altro)


def _pezzo(lavoro):
    return np.stack(profondita(*lavoro, dimmi_quali=True))


def _riquadro(lavoro):
    return _comune["rilievi"].alla_cieca(lavoro)


def main():
    prepara()
    (bagnata, _, laguna), (fondale, misurate) = _comune["acqua"], _comune["emodnet"]
    porti = geometry_mask([PORTI], FORMA, GRIGLIA, invert=True)
    if "--ricomponi" in sys.argv or not (LAVORO / "composito.npz").exists():
        giorni, colori = composito()
        np.savez(LAVORO / "composito.npz", giorni=giorni, colori=colori)
    salvato = np.load(LAVORO / "composito.npz")
    giorni, colori = salvato["giorni"].tolist(), salvato["colori"]
    buoni = bagnata & np.isfinite(colori).all(0)
    rilievi = Rilievi(colori, buoni, fondale, misurate)
    print(len(giorni), "giorni,", len(rilievi.vera), "quadrati con un rilievo", flush=True)

    q = rilievi.campione(np.ones(len(rilievi.vera), bool), 3000)
    lavori = [(lato, r) for lato in (6000, 3000) for r in np.unique(rilievi.riquadri(lato))]
    punti = liscia(colori, buoni, 3)[buoni]
    with ProcessPoolExecutor(8, initializer=prepara, initargs=({"rilievi": rilievi},)) as gruppo:
        attesi = list(gruppo.map(_riquadro, lavori))
        numeri = tara(rilievi.colori[q], rilievi.vera[q])
        pezzi = list(gruppo.map(_pezzo, [(p, numeri) for p in np.array_split(punti, 40)]))
    stima, esatte = np.concatenate(pezzi, 1)
    cieche = {lato: np.full((2, len(rilievi.vera)), np.nan) for lato in (6000, 3000)}
    for lato, dentro, sola, corretta in attesi:
        cieche[lato][:, dentro] = sola, corretta

    mappa = np.full(FORMA, np.nan)
    mappa[buoni] = stima
    certa = np.zeros(FORMA, bool)
    certa[buoni] = esatte.astype(bool)
    differenza = rilievi.differenza(profondita(rilievi.colori, numeri), np.ones(len(rilievi.vera), bool))
    differenza = zoom(differenza, BLOCCO, order=1, grid_mode=True, mode="nearest")
    larga = np.zeros(FORMA)
    larga[: differenza.shape[0], : differenza.shape[1]] = differenza[: FORMA[0], : FORMA[1]]
    mappa = mappa + quanto_correggere(mappa) * larga

    # Il laser, che la taratura non ha mai visto. EMODnet parte da un altro zero: lo scarto si misura sulle sue celle basse.
    t = laser(gpd.GeoSeries([costa_egadi()], crs=3857).to_crs(UTM).iloc[0].buffer(-RIVA).difference(PORTI))
    riga, colonna = ((AREA[3] - t.y) // CELLA).astype(int), ((t.x - AREA[0]) // CELLA).astype(int)
    dentro = (riga >= 0) & (riga < FORMA[0]) & (colonna >= 0) & (colonna < FORMA[1])
    t, riga, colonna = t[dentro], riga[dentro], colonna[dentro]
    basse = misurate[riga, colonna] & t.profondita.between(2, 8).to_numpy() & ~laguna[riga, colonna]
    zero = float(np.median((t.profondita.to_numpy() - fondale[riga, colonna])[basse]))
    mappa = plausibile(mappa + zero, certa)
    t["stima"], t["emodnet"] = mappa[riga, colonna], fondale[riga, colonna] + zero
    t = t[np.isfinite(t.stima) & ~laguna[riga, colonna] & (t.profondita > 3) & (t.profondita < LIMITE)]

    mappa[~buoni | laguna | porti] = np.nan
    mappa, presa = raccorda(mappa, buoni & ~laguna & ~porti)
    mappa = pulisci(mappa)
    vera, (_, corretta) = rilievi.vera, cieche[3000]
    basse = (vera >= FASCE[0]) & (vera < LIMITE)
    dubbio = incertezza(corretta[basse], vera[basse], mappa)
    scrivi(mappa, dubbio, giorni)

    t = t[np.isfinite(mappa[((AREA[3] - t.y) // CELLA).astype(int), ((t.x - AREA[0]) // CELLA).astype(int)])]
    e = t.stima - t.profondita
    solo_largo = np.isfinite(mappa) & ~presa
    contenuto = {
        "giorni": len(giorni),
        "primo": giorni[0],
        "ultimo": giorni[-1],
        "quadrati": len(vera),
        "zero_cm": round(zero * 100),
        "numeri": {n: round(float(v), 3) for n, v in zip(NUMERI, numeri)},
        "riquadri_3km": tabella(corretta, vera),
        "riquadri_6km": tabella(cieche[6000][1], vera),
        "solo_satellite_6km": tabella(cieche[6000][0], vera),
        "fino_a_20": round(float(np.abs(corretta - vera)[(vera >= 5) & (vera < 20)].mean()), 1),
        "da_20_a_25": round(float(np.abs(corretta - vera)[(vera >= 20) & (vera < LIMITE)].mean()), 1),
        "r": round(float(np.corrcoef(corretta[basse], vera[basse])[0, 1]), 2),
        "km2": round(float(solo_largo.sum()) * CELLA**2 / 1e6),  # senza la fascia vicino a riva
        "km2_file": round(float(np.isfinite(mappa).sum()) * CELLA**2 / 1e6, 1),
        "laser": {
            "tratti": len(t),
            "date": int(t.data.nunique()),
            "medio_cm": round(float(e.abs().mean()) * 100),
            "tipico_cm": round(float(e.abs().median()) * 100),
            "scarto_cm": round(float(e.median()) * 100),
            "scarto_medio_cm": round(float(e.mean()) * 100),
            "emodnet_medio_cm": round(float((t.emodnet - t.profondita).abs().mean()) * 100),
        },
    }
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    (DATI / "profondita" / "largo.json").write_text(testo, encoding="utf-8")
    print(json.dumps(contenuto, ensure_ascii=False, indent=1))
    lon, lat = Transformer.from_crs(UTM, 4326, always_xy=True).transform(t.x.to_numpy(), t.y.to_numpy())
    tabella_laser = {
        "data": t.data,
        "orbita": t.orbita,
        "fascio": [FASCI[k] for k in t.fascio],
        "lon": np.round(lon, 6),
        "lat": np.round(lat, 6),
        "profondita_m": t.profondita.round(2),
        "stima_m": t.stima.round(2),
        "emodnet_m": t.emodnet.round(2),
    }
    file = DATI / "profondita" / "laser_largo.csv"
    pd.DataFrame(tabella_laser).to_csv(file, index=False, encoding="utf-8", lineterminator="\n")


if __name__ == "__main__":
    main()
