"""Le cinque zone di mare, ricavate dai dati: parti in cui la temperatura si comporta allo stesso modo lungo l'anno, da Marsala alle Egadi.

Fino alla 0.24 erano quattro riquadri tracciati da noi, che coprivano meno di meta' del mare vicino e lasciavano fuori la Bocca Sud. Qui
si parte dai passaggi Landsat 8 e 9 della serie. Da ognuno si toglie la mediana di tutto il mare; per ogni punto si prende lo scarto
mediano di ciascuna stagione, e si uniscono a due a due i pezzi vicini piu' simili (metodo di Ward) finche' ne restano otto. Tre si
sistemano a mano, perche' alla laguna non servono da soli:
- le due strisce lungo la costa bassa fino a Trapani diventano una fascia costiera sola;
- i due pezzi fra la lingua fredda e il mare aperto a ovest di Favignana sono acqua di passaggio, e restano senza zona.

Poi si rifa' tutto con gli anni ripescati a caso: resta nella zona soltanto l'acqua che ci torna almeno una volta su due. Il resto e'
acqua di passaggio anche quella. A giudicare e' Landsat 5 e 7, dal 1984: altri satelliti e altri anni, che non hanno deciso niente.

    python ricava_mare.py

Oltre a requisiti.txt servono scipy e scikit-learn, e i ritagli larghi di tutti i passaggi: landsat_mappe (scarica_landsat.py) e
landsat_mappe_storiche (storica/scarica.py). Scrive zone_mare.geojson e dati/temperatura/zone_mare_prove.json. Se cambiano i confini
vanno rifatte tutte le statistiche del mare.
"""

import json
import warnings
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from affine import Affine
from rasterio.features import shapes
from scipy.ndimage import binary_opening, distance_transform_edt, gaussian_filter, label, zoom
from scipy.sparse import coo_matrix
from shapely.geometry import shape
from sklearn.cluster import AgglomerativeClustering

import zone_mare as zm
from prepara_temperatura import DATI, UTM

warnings.filterwarnings("ignore", message="All-NaN|Mean of empty")

STAGIONI = {"inverno": (12, 1, 2), "primavera": (3, 4, 5), "estate": (6, 7, 8), "autunno": (9, 10, 11)}
INSIEME = 2  # celle da 90 metri: i confini si cercano su quadrati da 180
PEZZI = 8
PROVE = 24
REGGE = 0.5  # quota di prove in cui un punto deve restare nella sua zona
ISOLE = (
    500  # metri attorno a Favignana e Levanzo: l'acqua scaldata dalla riva non dice niente del mare aperto
)


def scarti(cartella):
    """Ogni passaggio meno la mediana del mare, su quadrati da 180 metri, con il suo mese e il suo anno."""
    piene = zm.celle_d_acqua()
    file = sorted(cartella.glob("L*_T1.npz"))
    ny, nx = (n // INSIEME for n in piene.shape)

    def uno(f):
        quando, valori = zm.leggi(f, piene)
        gradi = np.full(piene.shape, np.nan, "f4")
        gradi[piene] = valori / 100
        gradi -= np.nanmedian(gradi)
        quadrati = gradi[: ny * INSIEME, : nx * INSIEME].reshape(ny, INSIEME, nx, INSIEME)
        return quando, np.nanmean(quadrati, (1, 3))

    with ThreadPoolExecutor(6) as gruppo:
        letti = list(gruppo.map(uno, file))
    return pd.DatetimeIndex([q for q, _ in letti]), np.stack([v for _, v in letti])


def per_stagione(quando, cubo):
    return np.stack([np.nanmedian(cubo[quando.month.isin(mesi)], 0) for mesi in STAGIONI.values()])


def dividi(mare, campi, quante=PEZZI):
    peso = np.maximum(gaussian_filter(mare.astype(float), 1), 1e-6)
    lisci = [gaussian_filter(np.where(mare, c, 0), 1) / peso for c in campi]
    numero = np.full(mare.shape, -1)
    numero[mare] = np.arange(mare.sum())
    coppie = [(numero[:, :-1], numero[:, 1:]), (numero[:-1], numero[1:])]
    a, b = (np.concatenate([p[k][(p[0] >= 0) & (p[1] >= 0)] for p in coppie]) for k in (0, 1))
    vicine = coo_matrix((np.ones(len(a)), (a, b)), shape=(mare.sum(),) * 2)
    gruppi = AgglomerativeClustering(quante, connectivity=vicine + vicine.T, linkage="ward")
    zone = np.zeros(mare.shape, int)
    zone[mare] = gruppi.fit_predict(np.column_stack([c[mare] for c in lisci])) + 1
    return zone


def cinque(otto, campi):
    """Riconosce gli otto pezzi da quello che fanno e da dove stanno, e li mette nelle zone. Zero: acqua di passaggio."""
    assert otto.max() == PEZZI, "i pezzi di partenza non sono piu' otto: vanno riguardati"
    estate = {i: np.nanmedian(campi[2][otto == i]) for i in range(1, PEZZI + 1)}
    primavera = {i: np.nanmedian(campi[1][otto == i]) for i in estate}
    colonna = {i: np.nonzero(otto == i)[1].mean() for i in estate}
    riva = sorted(estate, key=lambda i: -primavera[i])[:3]  # a primavera l'acqua bassa e' gia' calda
    largo = [i for i in estate if i not in riva]
    lingua, egadi = min(largo, key=estate.get), max(largo, key=estate.get)
    nord = max((i for i in largo if i not in (lingua, egadi)), key=colonna.get)
    dove = {riva[0]: 1, riva[1]: 2, riva[2]: 2, nord: 3, lingua: 4, egadi: 5}
    return sum(np.where(otto == i, n, 0) for i, n in dove.items())


def spiegata(zone, campi):
    """Quanta parte delle differenze fra i posti sta fra una zona e l'altra, invece che dentro le zone."""
    dentro = tutto = 0
    for c in campi:
        buone = (zone > 0) & np.isfinite(c)
        v, z = c[buone], zone[buone]
        tutto += ((v - v.mean()) ** 2).sum()
        dentro += sum(((v[z == i] - v[z == i].mean()) ** 2).sum() for i in np.unique(z))
    return 1 - dentro / tutto


def intera(zona, apri):
    """Il pezzo piu' grande, senza code sottili."""
    larga = binary_opening(zona, iterations=apri) if apri else zona
    pezzi, _ = label(larga)
    return pezzi == np.bincount(pezzi[pezzi > 0]).argmax()


def pulite(zone):
    esito = np.zeros(zone.shape, int)
    for n, apri in ((5, 3), (3, 3), (4, 2), (2, 0), (1, 0)):
        esito[intera(zone == n, apri)] = n
    return esito


def prove(quando, cubo, mare, zone):
    """Quota di prove in cui ogni punto resta nella sua zona, ripescando gli anni interi."""
    caso, resta = np.random.default_rng(3), np.zeros(mare.shape)
    anni = np.unique(quando.year)
    for _ in range(PROVE):
        scelti = np.concatenate([np.flatnonzero(quando.year == a) for a in caso.choice(anni, len(anni))])
        campi = np.nan_to_num(per_stagione(quando[scelti], cubo[scelti]))
        altre = dividi(mare, campi)
        for i in range(1, PEZZI + 1):
            sua = np.bincount(zone[altre == i], minlength=6).argmax()
            resta[(altre == i) & (zone == sua)] += 1
    return resta / PROVE


def disegna(zone):
    """I confini lisci, tagliati a 200 metri dalla riva e a 500 dalle isole."""
    lato = zm.CELLA * INSIEME
    ny, nx = zone.shape
    # Lungo la riva i quadrati a meta' sulla terra sono vuoti: si danno alla zona piu' vicina, poi taglia la costa.
    vicina = distance_transform_edt(zone == 0, return_distances=False, return_indices=True)
    fuori = distance_transform_edt(zone == 0) * lato
    piena = np.where(fuori <= 1.5 * lato, zone[tuple(vicina)], 0)
    voti = [zoom((piena == i).astype(float), 6, order=1, grid_mode=True, mode="nearest") for i in range(6)]
    fine = np.stack([gaussian_filter(v, 5) for v in voti]).argmax(0).astype("i2")
    griglia = Affine(lato / 6, 0, zm.OVEST, 0, -lato / 6, zm.NORD)
    per_zona = {}
    for forma, n in shapes(fine, mask=fine > 0, transform=griglia):
        per_zona.setdefault(int(n), []).append(shape(forma))
    forme = shapely.coverage_simplify([shapely.union_all(per_zona[n]) for n in range(1, 6)], 30)
    mare, isole = zm.costa()
    lontano = mare.buffer(-zm.SICURA).difference(isole.buffer(ISOLE))
    pezzi = [getattr(f.intersection(lontano), "geoms", [f.intersection(lontano)]) for f in forme]
    # Vicino a riva una zona puo' essere spezzata da un promontorio; al largo i pezzi piccoli sono briciole.
    return [shapely.union_all([p for p in q if p.area > 0.3 * max(g.area for g in q)]) for q in pezzi]


def main():
    quando, cubo = scarti(zm.MAPPE)
    prima, storico = scarti(zm.STORICHE)
    campi, giudici = per_stagione(quando, cubo), per_stagione(prima, storico)
    mare = (np.isfinite(cubo).mean(0) > 0.4) & np.isfinite(campi).all(0)
    mare = intera(mare, 0)
    campi, giudici = (np.where(mare, c, np.nan) for c in (campi, giudici))
    otto = dividi(mare, campi)
    zone = pulite(cinque(otto, campi))
    resta = prove(quando, cubo, mare, zone)
    zone = pulite(np.where(resta >= REGGE, zone, 0))

    forme = disegna(zone)
    tavola = gpd.GeoDataFrame({"id": list(zm.ZONE)}, geometry=forme, crs=UTM).to_crs(4326)
    tavola.geometry = tavola.geometry.set_precision(1e-6)
    zm.FORME.unlink(missing_ok=True)
    tavola.to_file(zm.FORME, driver="GeoJSON")
    contenuto = {
        "prove": PROVE,
        "passaggi": len(quando),
        "giudici": len(prima),
        "mare_km2": round(float(mare.sum()) * (zm.CELLA * INSIEME) ** 2 / 1e6),
        "spiegata": {
            "otto": round(float(spiegata(otto, campi)), 2),
            "otto_giudici": round(float(spiegata(otto, giudici)), 2),
            "zone": round(float(spiegata(zone, campi)), 2),
            "zone_giudici": round(float(spiegata(zone, giudici)), 2),
        },
        "zone": {
            nome: {
                "km2": round(forme[n - 1].area / 1e6, 1),
                "resta": round(float(np.median(resta[zone == n])), 2),
                **{s: round(float(np.nanmedian(c[zone == n])), 1) + 0.0 for s, c in zip(STAGIONI, campi)},
                "estate_prima": round(float(np.nanmedian(giudici[2][zone == n])), 1),
            }
            for n, nome in enumerate(zm.ZONE, 1)
        },
    }
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    (DATI / "temperatura" / "zone_mare_prove.json").write_text(testo, encoding="utf-8")
    print(json.dumps(contenuto, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
