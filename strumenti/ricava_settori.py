"""I cinque settori della laguna, ricavati dai dati: zone unite, il piu' possibile uniformi per profondita' ed eta' dell'acqua.

Fino alla 0.21 erano fasce fra linee dritte tracciate da noi. Qui si parte da celle di 50 metri con la profondita' dal satellite e l'eta'
dell'acqua d'estate, lisciate e portate alla stessa scala, e si uniscono a due a due le zone vicine piu' simili (metodo di Ward) finche' ne
restano otto. Poi se ne uniscono altre tre a mano, perche' non reggono da sole:
- le due parti del nord, che si distinguono solo per qualche giorno;
- la strozzatura della barriera di Posidonia, che in meno di meta' delle prove resta una zona a se';
- il bordo basso del bacino sud, largo quanto una spiaggia, dove il satellite non misura la temperatura.

Quanto reggono i confini si prova rifacendo tutto 48 volte, con l'eta' dell'acqua di ogni mese, errori nella profondita' e nel modello e un
numero diverso di zone di partenza: si conta quante volte un punto resta nella sua. La temperatura non entra nel calcolo e fa da giudice.

    python ricava_settori.py

Oltre a requisiti.txt servono scipy e scikit-learn. Scrive settori_laguna.geojson, che prepara_temperatura.py ritaglia sulla laguna, e
dati/temperatura/settori_prove.json. Si rilancia solo se cambiano molto profondita' o eta' dell'acqua: tutte le statistiche vanno rifatte.
"""

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio as rio
import shapely
from rasterio.features import geometry_mask, shapes
from rasterio.warp import Resampling, reproject
from scipy.ndimage import binary_dilation, distance_transform_edt, gaussian_filter, label, zoom
from scipy.sparse import coo_matrix
from shapely.geometry import shape
from sklearn.cluster import AgglomerativeClustering

from prepara_temperatura import DENTRO, UTM, specchio

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
GEOTIFF = DATI / "geotiff"
MINIMO = 0.6  # chilometri quadrati: i pezzi piu' piccoli passano al vicino
PROVE = 48
ERRORE = 0.13  # metri, quello della profondita' in laguna
MAPPE = ("estate_mattina", "estate_pomeriggio", "estate_notte", "inverno_mattina")


def apri(nome):
    with rio.open(GEOTIFF / nome) as d:
        return np.where(d.read() == d.nodata, np.nan, d.read()).astype("f4"), d.transform, d.crs


def sulle_celle(nome, forma, griglia):
    valori, da, crs = apri(nome)
    uscita = np.full(forma, np.nan, "f4")
    come = Resampling.average if da.a < 50 else Resampling.bilinear
    reproject(
        valori[0],
        uscita,
        src_transform=da,
        src_crs=crs,
        dst_transform=griglia,
        dst_crs=crs,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=come,
    )
    return uscita


class Laguna:
    def __init__(self):
        eta, self.griglia, _ = apri("giorni_in_laguna_estate.tif")
        self.eta, self.forma = eta[0], eta[0].shape
        self.mesi = apri("giorni_in_laguna_mesi.tif")[0]
        self.fondo = sulle_celle("profondita_laguna.tif", self.forma, self.griglia)
        dentro = geometry_mask([specchio()[1]], self.forma, self.griglia, invert=True)
        self.celle = dentro & np.isfinite(self.fondo) & np.isfinite(self.eta)
        numero = np.full(self.forma, -1)
        numero[self.celle] = np.arange(self.celle.sum())
        coppie = [(numero[:, :-1], numero[:, 1:]), (numero[:-1], numero[1:])]
        a, b = (np.concatenate([p[k][(p[0] >= 0) & (p[1] >= 0)] for p in coppie]) for k in (0, 1))
        vicine = coo_matrix((np.ones(len(a)), (a, b)), shape=(self.celle.sum(),) * 2)
        self.vicine = vicine + vicine.T

    def liscia(self, campo, celle):
        peso = gaussian_filter(self.celle.astype(float), celle)
        media = gaussian_filter(np.where(self.celle, campo, 0).astype(float), celle) / np.maximum(peso, 1e-6)
        return np.where(self.celle, media, np.nan)

    def dividi(self, fondo, eta, quante):
        """Zone unite e senza sbavature, numerate da nord a sud."""
        colonne = [(v[self.celle] - v[self.celle].mean()) / v[self.celle].std() for v in (fondo, eta)]
        gruppi = AgglomerativeClustering(quante, connectivity=self.vicine, linkage="ward")
        zone = np.zeros(self.forma, int)
        zone[self.celle] = gruppi.fit_predict(np.column_stack(colonne)) + 1
        numeri = np.unique(zone[zone > 0])
        voti = np.stack([gaussian_filter((zone == i).astype(float), 2) for i in numeri])
        zone = np.where(self.celle, numeri[voti.argmax(0)], 0)
        while True:
            pezzi = []
            for i in np.unique(zone[zone > 0]):
                parti, quanti = label(zone == i)
                pezzi += [((parti == j).sum() * 0.0025, i, j) for j in range(1, quanti + 1)]
            area, i, j = min(pezzi)
            pezzo = label(zone == i)[0] == j
            attorno = binary_dilation(pezzo) & ~pezzo & (zone > 0)
            if area >= MINIMO or not attorno.any():
                break
            zone[pezzo] = np.bincount(zone[attorno]).argmax()
        ordine = sorted(np.unique(zone[zone > 0]), key=lambda i: np.nonzero(zone == i)[0].mean())
        return sum(np.where(zone == i, n, 0) for n, i in enumerate(ordine, 1))


def cinque(l, otto):
    """Le otto zone di partenza diventano cinque: nord con nord, barriera con centro, bordo del bacino sud con la sua conca."""
    assert otto.max() == 8, "le zone di partenza non sono piu' otto: vanno riguardate"
    soglia = min(range(6, 9), key=lambda i: np.nanmean(l.eta[otto == i]))
    dove = {1: 1, 2: 2, 3: 2, 4: 3, 5: 3} | {i: 4 if i == soglia else 5 for i in range(6, 9)}
    return sum(np.where(otto == i, n, 0) for i, n in dove.items())


def prove(l, fondo, zone):
    """Quota di prove in cui ogni cella resta nella sua zona."""
    caso = np.random.default_rng(2)

    def disturbo():
        d = gaussian_filter(caso.normal(size=l.forma), 4)
        return d / d.std()

    resta = np.zeros(l.forma)
    for n in range(PROVE):
        eta = l.liscia(l.mesi[n % 12], 1) * (1 + 0.1 * disturbo())
        altre = l.dividi(fondo + ERRORE * disturbo(), eta, (7, 8, 9, 8)[n // 12])
        for i in np.unique(altre[altre > 0]):
            resta[(altre == i) & (zone == np.bincount(zone[altre == i]).argmax())] += 1
    return resta / PROVE


def spiegata(zone, campo):
    """Quanta parte delle differenze di un campo sta fra una zona e l'altra, invece che dentro le zone."""
    buone = (zone > 0) & np.isfinite(campo)
    v, z = campo[buone], zone[buone]
    return (
        1
        - sum(((v[z == i] - v[z == i].mean()) ** 2).sum() for i in np.unique(z)) / ((v - v.mean()) ** 2).sum()
    )


def disegna(l, zone):
    """I confini lisci, su celle da 10 metri. Le forme coprono tutto il riquadro: la riva la mette prepara_temperatura.py."""
    vicina = distance_transform_edt(zone == 0, return_distances=False, return_indices=True)
    piena = zone[tuple(vicina)]
    voti = [zoom((piena == i).astype(float), 5, order=1, grid_mode=True, mode="nearest") for i in range(1, 6)]
    fine = np.stack([gaussian_filter(v, 7) for v in voti]).argmax(0) + 1
    g = l.griglia
    pezzi = shapes(fine.astype("i2"), transform=rio.Affine(10, 0, g.c, 0, -10, g.f))
    per_zona = {}
    for forma, n in pezzi:
        per_zona.setdefault(int(n), []).append(shape(forma))
    return shapely.coverage_simplify([shapely.union_all(per_zona[n]) for n in range(1, 6)], 25)


def main():
    l = Laguna()
    fondo = l.liscia(l.fondo, 3)
    zone = cinque(l, l.dividi(fondo, l.liscia(l.eta, 1), 8))
    forme = disegna(l, zone)
    tavola = gpd.GeoDataFrame({"id": DENTRO}, geometry=list(forme), crs=UTM).to_crs(4326)
    tavola.geometry = tavola.geometry.set_precision(1e-6)
    uscita = QUI / "settori_laguna.geojson"
    uscita.unlink(missing_ok=True)
    tavola.to_file(uscita, driver="GeoJSON")

    resta = prove(l, fondo, zone)
    calde = {m: sulle_celle(f"temperatura_{m}.tif", l.forma, l.griglia) for m in MAPPE}
    contenuto = {
        "prove": PROVE,
        "settori": {
            nome: {
                "profondita": round(float(np.nanmedian(l.fondo[zone == n])), 2),
                "giorni": round(float(np.nanmedian(l.eta[zone == n])), 1),
                "resta": round(float(np.median(resta[zone == n])), 2),
            }
            for n, nome in enumerate(DENTRO, 1)
        },
        "spiegata": {m: round(float(spiegata(zone, v)), 2) for m, v in calde.items()},
    }
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    (DATI / "temperatura" / "settori_prove.json").write_text(testo, encoding="utf-8")
    print(json.dumps(contenuto, indent=1))


if __name__ == "__main__":
    main()
