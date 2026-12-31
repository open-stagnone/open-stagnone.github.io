"""Il laser di ICESat-2 anche fuori dalla laguna: dove e' passato e dove ha letto il fondo, fino alle Egadi.

Le mappe usano solo una parte di queste misure: quelle in cui anche il satellite vede il fondo. Qui ci sono tutte quelle buone, con
le stesse regole (prepara_batimetria_mare.py) e una in piu', falsi(), e le linee dei passaggi: dove c'e' la linea senza punti il laser ha visto la
superficie ma non il fondo, dove non c'e' la linea non e' mai passato con il cielo sereno.

    python prepara_laser_fuori.py

Prima servono scarica_batimetria_mare.py, prepara_profondita.py e unisci_batimetria.py. Scrive in dati/profondita/:
    laser_fuori.csv             i tratti da 10 metri fuori dalla laguna, da scaricare
    laser_tutti.geojson         laguna e fuori insieme, per la mappa
    laser_passaggi.geojson      le linee: una per ogni coppia di fasci e per ogni data
    laser_fuori.json            quanti sono, dal quando al quando, e quanto tornano le misure ripetute
"""

import json
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
import rasterio as rio
from pyproj import Transformer
from scipy.ndimage import minimum_filter

from costa import costa_egadi
from prepara_batimetria import DATI
from prepara_batimetria_mare import PORTI, laser, ripetizioni
from prepara_profondita import RIVA, SUPERFICIE_PH, in_lettere
from prepara_temperatura import UTM, confini
from scarica_batimetria_mare import AREA, LAVORO
from scarica_icesat import FASCI

USCITA = DATI / "profondita"
PASSO = 100  # metri: un vertice della linea ogni tanto
ECHI = 5  # echi della superficie in quei metri: con meno il cielo era coperto
VUOTO = 400  # metri senza superficie: la linea si interrompe
CORTA = 500  # metri: i pezzi di linea piu' corti si tolgono
BASSA = 2.5  # metri: i falsi fondi stanno poco sotto la superficie
ATTORNO = 100  # metri: qui attorno si cerca un fondo o una riva che spieghi l'acqua bassa
SALTO = 2  # metri

A_GRADI = Transformer.from_crs(UTM, 4326, always_xy=True)
A_METRI = Transformer.from_crs(4326, UTM, always_xy=True)


def linee(file, acqua):
    """Dove una coppia di fasci, a 90 metri uno dall'altro, ha visto la superficie dell'acqua.

    Il satellite va quasi dritto: la linea e' una parabola appena curva che passa in mezzo ai due fasci.
    """
    d = np.load(file)
    if not d.files:
        return []
    superficie = d["classe"] == SUPERFICIE_PH
    x, y = A_METRI.transform(d["lon"][superficie], d["lat"][superficie])
    fascio = d["fascio"][superficie]
    dentro = shapely.contains_xy(acqua, x, y)
    x, y, fascio = x[dentro], y[dentro], fascio[dentro]
    quando = file.stem.split("_")[1]
    data, trovate = f"{quando[:4]}-{quando[4:6]}-{quando[6:8]}", []
    for k in np.unique(fascio // 2):
        qui = fascio // 2 == k
        q = pd.DataFrame({"x": x[qui], "y": y[qui], "destro": fascio[qui] % 2})
        g = q.groupby((q.y // PASSO).astype(int)).agg(y=("y", "median"), n=("y", "size"))
        g = g[g.n >= ECHI]
        if len(g) < 2:
            continue
        z = (q.y - q.y.mean()) / 1e4
        due = q.destro.nunique() == 2
        colonne = [np.ones(len(q)), z, z**2] + ([q.destro - 0.5] if due else [])
        pesi = np.linalg.lstsq(np.column_stack(colonne), q.x, rcond=None)[0]
        z = (g.y - q.y.mean()) / 1e4
        g["x"] = pesi[0] + pesi[1] * z + pesi[2] * z**2
        for _, pezzo in g.groupby((g.y.diff() > VUOTO).cumsum()):
            if len(pezzo) > 1 and pezzo.y.iloc[-1] - pezzo.y.iloc[0] >= CORTA:
                linea = shapely.LineString(pezzo[["x", "y"]].to_numpy())
                trovate.append({"data": data, "coppia": int(k), "linea": linea.simplify(5)})
    return trovate


def falsi(t, mare):
    """Mezzo metro d'acqua in mare aperto non e' il fondo: e' luce tornata da appena sotto la superficie.

    Un tratto basso resta solo se entro 100 metri c'e' la riva, oppure se li' attorno anche la mappa del satellite trova un fondo
    non piu' di due metri piu' giu'. Dove la mappa manca il fondo sta oltre i 25 metri.
    """
    with rio.open(DATI / "geotiff" / "profondita_completa.tif") as d:
        mappa = np.where(d.read(1) == d.nodata, 99, d.read(1))
        lato = 2 * round(ATTORNO / d.res[0]) + 1
        riga, colonna = (
            np.floor(v).astype(int) for v in (~d.transform * (t.x.to_numpy(), t.y.to_numpy()))[::-1]
        )
    righe, colonne = mappa.shape
    dentro = (riga >= 0) & (riga < righe) & (colonna >= 0) & (colonna < colonne)
    minima = np.full(len(t), 99.0)
    minima[dentro] = minimum_filter(mappa, lato, mode="nearest")[riga[dentro], colonna[dentro]]
    riva = shapely.distance(shapely.points(t.x, t.y), mare.boundary) <= ATTORNO
    return ((t.profondita < BASSA) & (minima > t.profondita + SALTO) & ~riva).to_numpy()


def elemento(proprieta, tipo, coordinate):
    return {"type": "Feature", "properties": proprieta, "geometry": {"type": tipo, "coordinates": coordinate}}


def scrivi(nome, cosa):
    testo = json.dumps(cosa, ensure_ascii=False, separators=(",", ":"))
    (USCITA / nome).write_text(testo, encoding="utf-8")
    print(f"{nome}: {len(testo) / 1e3:.0f} kB")


def main():
    mare = gpd.GeoSeries([costa_egadi()], crs=3857).to_crs(UTM).iloc[0]
    mare = mare.intersection(shapely.box(*AREA))
    laguna = confini()[0]["laguna"]
    t = laser(mare.buffer(-RIVA).difference(PORTI).difference(laguna.buffer(-RIVA)))
    gia = pd.read_csv(USCITA / "laser_mare.csv")  # lo stesso zero della tabella usata per le mappe
    t["profondita"] = float((gia.profondita_m + gia.quota_fondo_m).median()) - t.quota
    via = falsi(t, mare)
    print(f"{len(t)} tratti, {via.sum()} falsi fondi tolti, da {t.data[via].nunique()} date")
    t = t[~via].sort_values(["data", "orbita", "fascio", "y"]).reset_index(drop=True)
    lon, lat = A_GRADI.transform(t.x.to_numpy(), t.y.to_numpy())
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
        }
    ).to_csv(USCITA / "laser_fuori.csv", index=False, encoding="utf-8", lineterminator="\n")

    dentro = json.loads((USCITA / "profondita_laser.geojson").read_text(encoding="utf-8"))["features"]
    punti = [
        elemento(
            {k: f["properties"][k] for k in ("p", "metri", "data")}, "Point", f["geometry"]["coordinates"]
        )
        for f in dentro
    ]
    for a, b, p, data in zip(lon, lat, t.profondita, t.data):
        testi = {"p": round(p, 2), "metri": f"{p:.2f} m".replace(".", ","), "data": in_lettere(data)}
        punti.append(elemento(testi, "Point", [round(a, 5), round(b, 5)]))

    acqua = mare.union(laguna)
    shapely.prepare(acqua)
    file = sorted((LAVORO / "icesat").glob("ATL24_*[0-9].npz"))
    with ThreadPoolExecutor(6) as gruppo:
        tracce = [v for elenco in gruppo.map(lambda f: linee(f, acqua), file) for v in elenco]
    disegni = []
    for v in tracce:
        a, b = A_GRADI.transform(*np.array(v["linea"].coords).T)
        coordinate = [[round(i, 5), round(j, 5)] for i, j in zip(a, b)]
        disegni.append(elemento({"data": in_lettere(v["data"])}, "LineString", coordinate))

    ripetute = ripetizioni(t)
    scrivi("laser_tutti.geojson", {"type": "FeatureCollection", "features": punti})
    scrivi("laser_passaggi.geojson", {"type": "FeatureCollection", "features": disegni})
    scrivi(
        "laser_fuori.json",
        {
            "tratti": len(t),
            "falsi": int(via.sum()),
            "date": int(t.data.nunique()),
            "primo": t.data.min(),
            "ultimo": t.data.max(),
            "massima": round(float(t.profondita.max()), 1),
            "oltre_5": int((t.profondita > 5).sum()),
            "confronti": len(ripetute),
            "ripetute_cm": round(float(np.median(ripetute)) * 100),
            "passaggi": len({v["data"] for v in tracce}),
            "passaggio_primo": min(v["data"] for v in tracce),
            "passaggio_ultimo": max(v["data"] for v in tracce),
            "km": round(sum(v["linea"].length for v in tracce) / 1000),
        },
    )
    print((USCITA / "laser_fuori.json").read_text(encoding="utf-8"))
    print(t.profondita.describe(percentiles=[0.05, 0.5, 0.95, 0.99]).round(2).to_dict())
    print(np.histogram(t.profondita, [0, 1, 2, 3, 5, 10, 15, 20, 30]))


if __name__ == "__main__":
    main()
