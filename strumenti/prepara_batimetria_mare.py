"""Profondita' del mare vicino a riva, da Capo Lilibeo a Trapani, Favignana e Levanzo: Sentinel-2 tarato sul laser di ICESat-2.

L'idea e' quella di prepara_batimetria.py, ma in mare cambiano quattro cose:
1. si usa un'altra orbita di Sentinel-2, che ha piu' riflesso del sole. Il riflesso si legge nella B11 (1.610 nm), che
   l'acqua assorbe del tutto; vicino a riva la B11 e' sporcata dalla terra, quindi si prende ad almeno 40 metri dalla riva e si
   porta verso terra con una media larga;
2. la foschia cambia da un giorno all'altro e fra le due tessere: si toglie il colore dell'acqua al largo, giorno per giorno.
   Quello che resta e' la luce che torna dal fondo;
3. il fondo cambia in pochi metri da sabbia chiara a prateria scura. La retta della laguna qui sbaglia in media di 23
   centimetri; aggiungendo una correzione liscia che dipende dai colori (regressione gaussiana) di 19;
4. dove il fondo e' troppo profondo o troppo scuro non torna piu' luce rossa, e venti metri d'acqua hanno lo stesso colore di
   tre metri di prateria. Li' la mappa resta vuota: si tiene solo il mare in cui il rosso supera di cinque volte il rumore.

Il laser: in mare i falsi fondi sono molti di piu' che in laguna. Oltre alle regole di prepara_profondita.py si scartano i tratti
con gli echi sparsi su piu' di un metro (acqua torbida, non fondo) e quelli che non somigliano ai vicini lungo la traccia.

Alla Bocca Sud la mappa entra in laguna per 400 metri e si raccorda poco a poco con quella di prepara_batimetria.py. Accostate
facevano un gradino di 25 centimetri, e li' vicino il laser da' ragione a questa: scarto di 2 centimetri contro 15. Alla Bocca
Nord il gradino non c'e': si ripetono solo tre celle dell'altra mappa, perche' nel sito le due immagini si sfumino bene.

L'errore si misura dove la taratura non ha guardato: riquadri di 2 chilometri esclusi a turno, poi passaggi interi del laser.

Piu' giu', fino a 25 metri, ci pensa prepara_batimetria_largo.py con il blu e il verde.

Prima serve scarica_batimetria_mare.py. Scrive:
    dati/geotiff/profondita_mare.tif       profondita' e, nella seconda banda, la sua incertezza: la costa da Capo Lilibeo a Trapani
    _lavoro/batimetria_egadi/riva.tif      la stessa con Favignana e Levanzo: entra nella mappa di prepara_batimetria_largo.py
    dati/profondita/laser_mare.csv         i tratti del laser usati, ognuno con la stima fatta senza conoscerlo
    dati/profondita/mare.json              errori e numeri per il sito
"""

import json
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio as rio
import shapely
from affine import Affine
from pyproj import Transformer
from rasterio.features import geometry_mask
from scipy.linalg import cho_factor, cho_solve
from scipy.ndimage import binary_dilation, distance_transform_edt, gaussian_filter, label, median_filter, zoom
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from costa import BOCCHE, costa_egadi
from prepara_batimetria import COPERTA, DATI, DUBBIO, incertezza
from prepara_batimetria import RIVA as RIVA_LAGUNA
from prepara_profondita import FIDUCIA, FONDO_PH, FOTONI, SUPERFICIE_PH, TRATTO, VICINI
from prepara_temperatura import UTM, confini
from scarica_batimetria_mare import AREA, LAVORO, TAGLIO
from scarica_icesat import FASCI

CELLA = 10  # metri
FORMA = (AREA[3] - AREA[1]) // CELLA, (AREA[2] - AREA[0]) // CELLA
GRIGLIA = Affine(CELLA, 0, AREA[0], 0, -CELLA, AREA[3])
PORTI = unary_union(  # moli, ombre e acqua torbida: Marsala, Trapani e Favignana
    [
        Polygon(
            ((273700, 4184950), (273700, 4186150), (274900, 4186150), (275150, 4185250), (274500, 4184700))
        ),
        Polygon(
            (
                (279350, 4209950),
                (279850, 4210900),
                (281300, 4210900),
                (281300, 4208700),
                (280300, 4208700),
                (280250, 4209950),
            )
        ),
        Polygon(((264880, 4201250), (264880, 4201900), (265100, 4201900), (265100, 4201250))),
    ]
)
BANDE = ("blue", "green", "red", "rededge1", "nir")
RESTO = np.array(
    [60, 40, 25, 20, 20], "f4"
)  # si aggiunge prima del logaritmo, perche' l'acqua scura resti sopra lo zero
RIVA = 20  # metri
VICINO = 2200  # metri dalla riva: piu' lontano il fondo non si vede mai
OVEST_LARGO = 2000  # metri dal bordo ovest dell'area: li' si legge il colore dell'acqua profonda
RIFLESSO = 1500  # riflettanza per 10.000 a 1.610 nm: oltre, la superficie brilla
LIMPIDA = (
    -20,
    90,
)  # il rosso al largo, meno il riflesso: fuori di qui l'acqua e' torbida o la foschia non e' tolta bene
ROSSO = 8  # riflettanza per 10.000: cinque volte il rumore al largo
FONDO = 30  # metri
SPARSI = 1.0  # metri fra il 10 e il 90 per cento degli echi di un tratto
FASCE = (1, 2, 3, 4)  # metri: nella taratura le fasce con pochi punti pesano un po' di piu'
ZONA = 2000  # metri
MACCHIA = 1.0  # ettari: i pezzi di mappa piu' piccoli si tolgono
RACCORDO = 400  # metri: quanto si entra in laguna dalla Bocca Sud
ISOLE = 271000  # metri est: a ovest ci sono Favignana e Levanzo


def forme():
    """Tutta l'acqua, la parte che copre gia' la mappa della laguna, quella da mappare qui e le linee delle due bocche.

    Le due bocche sono linee tirate da noi, non riva: si toglie qualche metro solo dalla riva vera, e la mappa arriva fino a toccare
    quella della laguna, senza lasciare una striscia vuota.
    """
    mare = gpd.GeoSeries([costa_egadi()], crs=3857).to_crs(UTM).iloc[0]
    laguna = confini()[0]["laguna"]
    tutta = mare.buffer(5).union(laguna.buffer(5)).buffer(-5)
    nord, sud = gpd.GeoSeries([LineString(b) for b in BOCCHE], crs=4326).to_crs(UTM)
    fatta = laguna.buffer(-RIVA_LAGUNA).difference(sud.buffer(RACCORDO))
    return tutta, fatta, tutta.buffer(-RIVA).difference(fatta).difference(PORTI), (nord, sud)


def maschera(forma, passo=CELLA):
    griglia = GRIGLIA * Affine.scale(passo // CELLA)
    return geometry_mask(
        [forma], (FORMA[0] * CELLA // passo, FORMA[1] * CELLA // passo), griglia, invert=True
    )


# -------------------- IL LASER --------------------


def echi(file, forma):
    """I tratti da 10 metri di un passaggio: mediana di almeno tre echi, stretti attorno allo stesso fondo."""
    d = np.load(file)
    if not d.files:
        return None
    q = pd.DataFrame({k: d[k] for k in d.files})
    q = q[q.classe.isin((FONDO_PH, SUPERFICIE_PH))]
    if q.empty:
        return None
    q["x"], q["y"] = Transformer.from_crs(4326, UTM, always_xy=True).transform(
        q.lon.to_numpy(), q.lat.to_numpy()
    )
    q = q[shapely.contains_xy(forma, q.x, q.y)]
    superficie = q[q.classe == SUPERFICIE_PH]
    b = q[(q.classe == FONDO_PH) & (q.fiducia >= FIDUCIA) & (q.qualita == 0)].copy()
    if len(superficie) < 200 or len(b) < 30:
        return None
    b["acqua"] = b.superficie - b.quota
    b = b[(b.acqua > 0.2) & (b.acqua < FONDO)]
    b["tratto"] = (b.y // TRATTO).astype(int)
    t = (
        b.groupby(["fascio", "tratto"])
        .agg(
            x=("x", "median"),
            y=("y", "median"),
            acqua=("acqua", "median"),
            quota=("quota", "median"),
            fotoni=("quota", "size"),
            sparsi=("acqua", lambda v: np.subtract(*np.percentile(v, [90, 10]))),
        )
        .reset_index()
    )
    t = t[(t.fotoni >= FOTONI) & (t.sparsi <= SPARSI)]
    _, quando, orbita = file.stem.split("_")[:3]
    data = f"{quando[:4]}-{quando[4:6]}-{quando[6:8]}"
    return t.assign(livello=float(superficie.quota.median()), data=data, orbita=int(orbita[:4]))


def somiglia(t):
    """Restano i tratti con almeno quattro vicini entro 45 metri, e una profondita' simile alla loro mediana."""
    t = t.sort_values("y")
    y, acqua = t.y.to_numpy(), t.acqua.to_numpy()
    tieni = np.zeros(len(t), bool)
    for i in range(len(t)):
        vicini = np.abs(y - y[i]) <= 45
        mediana = np.median(acqua[vicini])
        tieni[i] = vicini.sum() >= 5 and abs(acqua[i] - mediana) <= max(0.6, 0.15 * mediana)
    return t[tieni]


def laser(forma):
    """Tutti i tratti buoni, con la profondita' riferita al livello mediano dell'acqua fra le date."""
    shapely.prepare(forma)
    file = sorted((LAVORO / "icesat").glob("ATL24_*[0-9].npz"))
    with ThreadPoolExecutor(6) as gruppo:
        letti = [t for t in gruppo.map(lambda f: echi(f, forma), file) if t is not None]
    t = pd.concat([somiglia(g) for q in letti for _, g in q.groupby("fascio")], ignore_index=True)
    t = t[t.groupby(["data", "orbita"]).y.transform("size") >= 30].reset_index(drop=True)
    t["profondita"] = float(t.groupby("data").livello.first().median()) - t.quota
    return t


def ripetizioni(t):
    """Quanto cambia la quota del fondo fra due date, dove i passaggi cadono entro 15 metri uno dall'altro."""
    coppie = cKDTree(t[["x", "y"]].to_numpy()).query_pairs(VICINI, output_type="ndarray")
    a, b = (t.iloc[coppie[:, k]] for k in (0, 1))
    return np.abs(a.quota.to_numpy() - b.quota.to_numpy())[a.data.to_numpy() != b.data.to_numpy()]


# -------------------- IL COLORE DEL MARE --------------------


def a_dieci_metri(valori):
    if valori.shape == FORMA:
        return valori.astype("f4")
    quanto = (FORMA[0] / valori.shape[0], FORMA[1] / valori.shape[1])
    return zoom(valori.astype("f4"), quanto, order=1, grid_mode=True, mode="nearest")


def media_larga(valori, buoni, raggio):
    """Media pesata dei soli punti buoni, portata anche dove di buoni non ce ne sono. Il raggio e' in celle."""
    peso = gaussian_filter(buoni.astype("f4"), raggio)
    return gaussian_filter(np.where(buoni, valori, 0).astype("f4"), raggio) / np.maximum(peso, 1e-6), peso


class Mare:
    """Dove stanno i punti che servono: quelli vicini a riva e quelli al largo, che dicono il colore dell'acqua profonda."""

    def __init__(self, tutta, fatta):
        acqua = maschera(tutta.buffer(-15)) & ~maschera(fatta)
        riva = maschera(tutta)
        self.distanza = distance_transform_edt(np.pad(riva, 1, mode="edge"))[1:-1, 1:-1] * CELLA
        self.vicini = acqua & (self.distanza < VICINO)
        self.lontana_da_terra = maschera(tutta.buffer(-40), 20)
        righe, colonne = np.indices(FORMA)
        largo, nord = acqua & (colonne < OVEST_LARGO // CELLA), righe < (AREA[3] - TAGLIO) // CELLA
        self.tessere = [(nord, largo & nord), (~nord, largo & ~nord)]

    def giorno(self, file):
        """La luce che torna dal fondo in un giorno, nei punti vicini a riva. Vuoto se il mare brilla o e' torbido."""
        d = np.load(file)
        coperta = binary_dilation(np.isin(d["scl"], COPERTA), iterations=2)
        visibile = ~np.repeat(np.repeat(coperta, 2, 0), 2, 1)
        for banda in BANDE:
            if d[banda].shape == FORMA:
                visibile &= d[banda] > -32768
        infrarosso = np.maximum(d["swir16"], -1000).astype("f4")
        riflesso, peso = media_larga(
            infrarosso, self.lontana_da_terra & ~coperta & (infrarosso < RIFLESSO), 8
        )
        riflesso = a_dieci_metri(riflesso)
        visibile &= a_dieci_metri(peso) > 0.02
        valori = np.stack([a_dieci_metri(np.maximum(d[b], -1000)) - riflesso for b in BANDE])
        for parte, largo in self.tessere:
            al_largo = largo & visibile
            if al_largo.sum() < 5000:
                return None
            profonda = np.median(valori[:, al_largo], 1)
            if not LIMPIDA[0] <= profonda[BANDE.index("red")] <= LIMPIDA[1]:
                return None
            valori[:, parte] -= profonda[:, None]
        if visibile[self.vicini].mean() < 0.8:
            return None
        quanti = np.clip(np.round(valori[:, self.vicini]), -30000, 30000)
        return np.where(visibile[self.vicini], quanti, -32768).astype("i2")

    def pila(self):
        """Tutti i giorni buoni, uno sopra l'altro."""
        file = sorted((LAVORO / "sentinel").glob("20??-??-??.npz"))
        with ThreadPoolExecutor(5) as gruppo:
            letti = {f.stem: v for f, v in zip(file, gruppo.map(self.giorno, file)) if v is not None}
        return list(letti), np.stack(list(letti.values()))

    def fondo(self, pila):
        """Mediana dei giorni e poi dei nove punti attorno, meno quello che resta di foschia: l'acqua scura li' vicino."""

        def mediana(k):
            esito = np.empty(pila.shape[2], "f4")
            for a in range(0, len(esito), 100000):
                pezzo = pila[:, k, a : a + 100000].astype("f4")
                pezzo[pezzo == -32768] = np.nan
                esito[a : a + 100000] = np.nanmedian(pezzo, 0)
            griglia = np.zeros(FORMA, "f4")
            griglia[self.vicini] = np.nan_to_num(esito)
            return median_filter(griglia, 3)

        with ThreadPoolExecutor(5) as gruppo:
            bande = list(gruppo.map(mediana, range(len(BANDE))))
        scura = self.vicini & (self.distanza > 150) & (bande[BANDE.index("rededge1")] < 40)
        return np.stack([b - media_larga(b, scura, 40)[0] for b in bande])


def logaritmi(luce):
    """Le cinque bande di una fila di punti, pronte per la regressione."""
    return np.log(np.maximum(luce.T + RESTO, 4))


# -------------------- LA REGRESSIONE --------------------


class Regressione:
    """Una retta sulle cinque bande piu' una correzione liscia. I tre parametri non contano molto: raddoppiandoli o
    dimezzandoli l'errore cambia di un centimetro."""

    LISCIA, RUMORE, PESO = 2.5, 0.3, 0.5

    def __init__(self, x, y):
        self.centro, self.scala = x.mean(0), x.std(0)
        self.x = (x - self.centro) / self.scala
        self.media, self.ampiezza = y.mean(), y.std()
        fascia = np.digitize(y, FASCE)
        pesi = (1 / np.bincount(fascia, minlength=len(FASCE) + 1)[fascia]) ** self.PESO
        matrice = self.somiglianza(self.x) + np.diag(self.RUMORE * pesi.mean() / pesi)
        self.pesi = cho_solve(cho_factor(matrice), (y - self.media) / self.ampiezza)

    def somiglianza(self, x):
        return np.exp(-0.5 * cdist(x, self.x, "sqeuclidean") / self.LISCIA**2) + x @ self.x.T

    def __call__(self, x):
        pezzi = [
            self.somiglianza((x[a : a + 20000] - self.centro) / self.scala) @ self.pesi
            for a in range(0, len(x), 20000)
        ]
        return self.media + self.ampiezza * np.concatenate(pezzi)


def alla_cieca(x, y, gruppi):
    """La stima di ogni gruppo fatta con una taratura che non l'ha mai visto."""
    esito = np.empty(len(y))
    for g in np.unique(gruppi):
        suo = gruppi == g
        esito[suo] = Regressione(x[~suo], y[~suo])(x[suo])
    return esito


def errori(stima, vera):
    e = stima - vera
    return {
        "medio_cm": round(float(np.abs(e).mean()) * 100),
        "rmse_cm": round(float(np.sqrt((e**2).mean())) * 100),
        "scarto_cm": round(float(e.mean()) * 100),
        "r": round(float(np.corrcoef(stima, vera)[0, 1]), 2),
        "tratti": len(e),
    }


def raccorda(mappa, bocche):
    """Dentro la laguna la mappa si mescola con quella che c'e' gia': tutta questa alla Bocca Sud, tutta l'altra a 400 metri."""
    nord, sud = bocche
    with rio.open(DATI / "geotiff" / "profondita_laguna.tif") as d:
        altra = np.full(FORMA, np.nan)
        riga, colonna = round((AREA[3] - d.transform.f) / CELLA), round((d.transform.c - AREA[0]) / CELLA)
        altra[riga : riga + d.height, colonna : colonna + d.width] = (
            d.read(1, masked=True).astype(float).filled(np.nan)
        )
    lontano = (
        distance_transform_edt(~geometry_mask([sud], FORMA, GRIGLIA, invert=True, all_touched=True)) * CELLA
    )
    t = np.clip(lontano / RACCORDO, 0, 1)
    peso = t * t * (3 - 2 * t)
    dentro = np.isfinite(altra) & np.isfinite(mappa)
    mappa[dentro] = ((1 - peso) * mappa + peso * altra)[dentro]
    copiate = maschera(nord.buffer(RIVA_LAGUNA + 3 * CELLA)) & np.isfinite(altra) & np.isnan(mappa)
    mappa[copiate] = altra[copiate]
    return dentro | copiate


def senza_macchie(valida):
    """Toglie i pezzi di mappa piu' piccoli di un ettaro."""
    pezzi, _ = label(valida)
    grandi = np.bincount(pezzi.ravel()) * CELLA**2 / 1e4 >= MACCHIA
    grandi[0] = False
    return grandi[pezzi]


# -------------------- USCITE --------------------


def scrivi_mappa(file, mappa, dubbio, giorni):
    righe, colonne = (np.flatnonzero(np.isfinite(mappa).any(k)) for k in (1, 0))
    alto, lato = righe[0], colonne[0]
    taglio = np.s_[alto : righe[-1] + 1, lato : colonne[-1] + 1]
    bande = [
        (mappa[taglio], "Profondita', metri sotto il livello tipico dell'acqua"),
        (dubbio[taglio], DUBBIO),
    ]
    profilo = dict(
        driver="GTiff",
        height=bande[0][0].shape[0],
        width=bande[0][0].shape[1],
        count=2,
        dtype="float32",
        crs=f"EPSG:{UTM}",
        transform=GRIGLIA * Affine.translation(lato, alto),
        nodata=-9999,
        compress="deflate",
        predictor=3,
    )
    with rio.open(file, "w", **profilo) as d:
        for k, (valori, testo) in enumerate(bande, 1):
            d.write(np.where(np.isfinite(valori), valori, -9999).astype("f4"), k)
            d.set_band_description(k, testo)
        d.update_tags(passaggi=len(giorni))


def scrivi_laser(t):
    lon, lat = Transformer.from_crs(UTM, 4326, always_xy=True).transform(t.x.to_numpy(), t.y.to_numpy())
    pd.DataFrame(
        {
            "data": t.data,
            "orbita": t.orbita,
            "fascio": [FASCI[k] for k in t.fascio],
            "lon": np.round(lon, 6),
            "lat": np.round(lat, 6),
            "profondita_m": t.profondita.round(2),
            "quota_fondo_m": t.quota.round(2),
            "livello_acqua_m": t.livello.round(2),
            "fotoni": t.fotoni,
            "stima_m": t.stima.round(2),
        }
    ).to_csv(DATI / "profondita" / "laser_mare.csv", index=False, encoding="utf-8", lineterminator="\n")


def main():
    tutta, fatta, forma, bocche = forme()
    t = laser(forma)
    posti = Mare(tutta, fatta)
    giorni, pila = posti.pila()
    luce = posti.fondo(pila)
    dentro = maschera(forma) & posti.vicini
    valida = dentro & (luce[BANDE.index("red")] > ROSSO)

    riga, colonna = ((AREA[3] - t.y) // CELLA).astype(int), ((t.x - AREA[0]) // CELLA).astype(int)
    si_vede = valida[riga, colonna]
    t["zona"] = riga // (ZONA // CELLA) * 1000 + colonna // (ZONA // CELLA)
    tutti, t = dentro[riga, colonna].sum(), t[si_vede].reset_index(drop=True)
    riga, colonna = riga[si_vede], colonna[si_vede]
    x, y = logaritmi(luce[:, riga, colonna]), t.profondita.to_numpy()
    t["stima"] = alla_cieca(x, y, t.zona.to_numpy())
    altrove = alla_cieca(x, y, (t.data + t.orbita.astype(str)).to_numpy())

    # Due mappe da meta' dei giorni ciascuna: quanto si somigliano dice quanto conta la scelta delle immagini.
    ricetta = Regressione(x, y)
    a, b = (
        Regressione(logaritmi(m[:, riga, colonna]), y)(logaritmi(m[:, valida]))
        for m in (posti.fondo(pila[k::2]) for k in (0, 1))
    )

    mappa = np.full(FORMA, np.nan)
    mappa[valida] = np.maximum(ricetta(logaritmi(luce[:, valida])), 0.05)
    mappa[~senza_macchie(valida)] = np.nan
    in_laguna = raccorda(mappa, bocche)
    dubbio = incertezza(t.stima.to_numpy(), y, mappa)
    scrivi_mappa(LAVORO / "riva.tif", mappa, dubbio, giorni)
    mappa[:, : (ISOLE - AREA[0]) // CELLA] = np.nan
    scrivi_mappa(DATI / "geotiff" / "profondita_mare.tif", mappa, dubbio, giorni)
    scrivi_laser(t)

    fasce = []
    for da, a_ in zip((0, *FASCE), (*FASCE, 9)):
        e = (t.stima - y)[(y >= da) & (y < a_)]
        fasce.append([da, a_, round(float(e.abs().mean()) * 100), round(float(e.mean()) * 100), len(e)])
    ripetute = ripetizioni(t)
    contenuto = {
        "giorni": len(giorni),
        "primo": giorni[0],
        "ultimo": giorni[-1],
        "errore": {**errori(t.stima.to_numpy(), y), "zone": int(t.zona.nunique())},
        "passaggio_escluso": errori(altrove, y),
        "fasce": fasce,
        "meta_cm": round(float(np.median(np.abs(a - b))) * 100),
        "km2": round(float((np.isfinite(mappa) & ~in_laguna).sum()) * CELLA**2 / 1e6, 1),  # solo il mare
        "raccordo_km2": round(float(in_laguna.sum()) * CELLA**2 / 1e6, 1),
        "massima": round(float(np.nanpercentile(mappa[~in_laguna], 99)), 1),
        "laser": {
            "date": int(t.data.nunique()),
            "primo": t.data.min(),
            "ultimo": t.data.max(),
            "non_visti": int(tutti - len(t)),  # tratti buoni dove pero' il satellite non vede il fondo
            "confronti": len(ripetute),
            "ripetute_cm": round(float(np.median(ripetute)) * 100),
        },
    }
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    (DATI / "profondita" / "mare.json").write_text(testo, encoding="utf-8")
    print(json.dumps(contenuto, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
