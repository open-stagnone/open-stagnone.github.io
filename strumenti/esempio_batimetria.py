"""Gli esempi svolti per la scheda di metodo della batimetria: punti veri, passo per passo, dai colori ai metri.

I punti non si scelgono a mano: per ogni fascia di profondita' si prende la misura in cui la mappa sbaglia quanto sbaglia di solito (la
mediana degli errori fatti alla cieca). In laguna la misura e' del laser, al largo e' un rilievo nel canale fra lo Stagnone e Favignana. Cosi' l'esempio non e' ne' il piu' bello ne' il piu' brutto.

    python esempio_batimetria.py
    python esempio_batimetria.py laguna     solo la laguna, senza il composito del mare

Servono le immagini di scarica_sentinel_laguna.py e il composito di prepara_batimetria_largo.py. Scrive dati/metodi/batimetria.json, da
cui schede_metodo.py impagina la scheda senza bisogno delle immagini.
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio as rio
from pyproj import Transformer

import prepara_batimetria as laguna
import prepara_batimetria_largo as largo
from prepara_temperatura import UTM, confini

DATI = laguna.DATI
USCITA = DATI / "metodi"
A_METRI = Transformer.from_crs(4326, UTM, always_xy=True)
IN_LAGUNA = ((0.8, 1.2), (2.0, 2.6))  # metri: un punto basso e uno fondo
AL_LARGO = (10, 15)
CANALE = (12.36, 37.80, 12.43, 37.92)  # gradi: ovest, sud, est, nord


def sul_file(nome, lon, lat):
    x, y = A_METRI.transform(lon, lat)
    with rio.open(DATI / "geotiff" / f"{nome}.tif") as d:
        return float(next(d.sample([(x, y)]))[0])


def tipico(t, errore, da, a):
    """Il tratto della fascia in cui la mappa sbaglia quanto sbaglia di solito."""
    qui = t.profondita_m.between(da, a) & errore.notna()
    solito = errore[qui].abs().median()
    return (errore[qui].abs() - solito).abs().idxmin(), float(solito)


def esempio_laguna():
    acqua = laguna.maschera(confini()[0]["laguna"])
    x, giorni = laguna.colori(sorted(laguna.LAVORO.glob("*.npz")), acqua)
    t = pd.read_csv(DATI / "profondita" / "profondita_laser.csv")
    alla_cieca = pd.Series(
        json.loads((DATI / "profondita" / "mappa.json").read_text("utf-8"))["stime"], dtype=float
    )
    e, n = A_METRI.transform(t.lon.to_numpy(), t.lat.to_numpy())
    riga, colonna = ((laguna.AREA[3] - n) // 10).astype(int), ((e - laguna.AREA[0]) // 10).astype(int)
    posto = np.full(laguna.FORMA, -1)
    posto[acqua] = np.arange(len(x))
    quale = posto[riga, colonna]
    dentro = quale >= 0
    pesi = laguna.tara(x[quale[dentro]], t.profondita_m.to_numpy()[dentro])
    punti = []
    for fascia in IN_LAGUNA:
        k, solito = tipico(t, alla_cieca - t.profondita_m, *fascia)
        logaritmi = x[quale[k]]
        stima = float(laguna.calcola(pesi, logaritmi[None])[0])
        sulla_mappa = sul_file("profondita_laguna", t.lon[k], t.lat[k])
        assert abs(stima - sulla_mappa) < 0.01, (stima, sulla_mappa)
        punti.append(
            {
                "lon": round(float(t.lon[k]), 5),
                "lat": round(float(t.lat[k]), 5),
                "data": t.data[k],
                "luce": np.round(np.exp(logaritmi) - laguna.RESTO, 1).tolist(),
                "logaritmi": np.round(logaritmi, 4).tolist(),
                "contributi": np.round(pesi[1:] * logaritmi, 3).tolist(),
                "stima": round(stima, 3),
                "alla_cieca": round(float(alla_cieca[k]), 2),
                "laser": float(t.profondita_m[k]),
                "solito_cm": round(solito * 100),
            }
        )
    # Quanto il red edge si spegne piu' in fretta del rosso: nel rapporto fra le due bande il colore del fondo quasi sparisce.
    rosso, bordo = (np.maximum(np.exp(x[quale[dentro], k]) - laguna.RESTO, 1) for k in (2, 3))
    in_piu = -np.polyfit(t.profondita_m.to_numpy()[dentro], np.log(bordo / rosso), 1)[0]
    return {
        "red_edge_in_piu": round(float(in_piu), 2),
        "giorni": len(giorni),
        "pesi": np.round(pesi, 4).tolist(),
        "punti": punti,
    }


def esempio_largo():
    scheda = json.loads((DATI / "profondita" / "largo.json").read_text("utf-8"))
    numeri, zero = np.array(list(scheda["numeri"].values())), scheda["zero_cm"] / 100
    largo.prepara()
    (bagnata, _, _), (fondale, misurate) = largo._comune["acqua"], largo._comune["emodnet"]
    colori = np.load(largo.LAVORO / "composito.npz")["colori"]
    rilievi = largo.Rilievi(colori, bagnata & np.isfinite(colori).all(0), fondale, misurate)
    lavori = [(3000, r) for r in np.unique(rilievi.riquadri(3000))]
    cieca = np.full(len(rilievi.vera), np.nan)
    with ProcessPoolExecutor(6, initializer=largo.prepara, initargs=({"rilievi": rilievi},)) as gruppo:
        for _, dentro, _, corretta in gruppo.map(largo._riquadro, lavori):
            cieca[dentro] = corretta
    lato = largo.CELLA * largo.BLOCCO
    e = largo.AREA[0] + (rilievi.colonna * largo.BLOCCO + largo.BLOCCO // 2 + 0.5) * largo.CELLA
    n = largo.AREA[3] - (rilievi.riga * largo.BLOCCO + largo.BLOCCO // 2 + 0.5) * largo.CELLA
    lon, lat = A_METRI.transform(e, n, direction="INVERSE")
    ovest, sud, est, nord = CANALE
    nel_canale = (lon > ovest) & (lon < est) & (lat > sud) & (lat < nord)
    t = pd.DataFrame({"profondita_m": np.where(nel_canale, rilievi.vera, np.nan)})
    k, solito = tipico(t, pd.Series(cieca - rilievi.vera), *AL_LARGO)

    colore = rilievi.colori[k]
    stime = largo.profondita(rilievi.colori, numeri)
    z = float(stime[k])
    blu, verde, rosso = (colore[i] - numeri[-1] * colore[3] for i in range(3))
    prove = np.arange(1, 30.01, 0.25)
    troppo, sabbia = largo.verde_di_troppo(prove, blu, verde, rosso, numeri)
    _, quota = largo.verde_di_troppo(np.array([z]), blu, verde, rosso, numeri)
    sr, pr, kr = numeri[6:9]
    torbido = rosso - (quota[0] * sr + (1 - quota[0]) * pr) * np.exp(-kr * z)
    differenza = rilievi.differenza(stime, np.ones(len(stime), bool))[rilievi.riga[k], rilievi.colonna[k]]
    corretto = float(largo.quanto_correggere(z) * differenza)
    finale = z + corretto + zero
    with rio.open(DATI / "geotiff" / "profondita_largo.tif") as d:
        finestra = rio.windows.from_bounds(*(e[k] - 50, n[k] - 50, e[k] + 50, n[k] + 50), d.transform)
        sulla_mappa = float(d.read(1, window=finestra.round_offsets().round_lengths(), masked=True).mean())
    assert abs(finale - sulla_mappa) < 0.5, (z, corretto, zero, finale, sulla_mappa)
    return {
        "lon": round(float(lon[k]), 4),
        "lat": round(float(lat[k]), 4),
        "lato": lato,
        "luce": np.round(colore.astype(float), 1).tolist(),
        "senza_foschia": [round(float(v), 1) for v in (blu, verde, rosso)],
        "sabbia": round(float(quota[0]), 2),
        "torbido": round(float(torbido), 1),
        "modello": round(z, 2),
        "corretto": round(corretto, 2),
        "zero": zero,
        "stima": round(finale, 2),
        "alla_cieca": round(float(cieca[k]) + zero, 2),
        "rilievo": round(float(rilievi.vera[k]) + zero, 2),
        "solito_cm": round(solito * 100),
        "curva": [
            [round(float(a), 2), round(float(b), 1), round(float(q), 2)]
            for a, b, q in zip(prove, troppo, sabbia)
        ],
    }


def main():
    USCITA.mkdir(exist_ok=True)
    if sys.argv[1:] == ["laguna"]:
        contenuto = json.loads((USCITA / "batimetria.json").read_text("utf-8")) | {"laguna": esempio_laguna()}
    else:
        contenuto = {"laguna": esempio_laguna(), "largo": esempio_largo()}
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    (USCITA / "batimetria.json").write_text(testo, encoding="utf-8")
    print(
        json.dumps(
            {**contenuto, "largo": {k: v for k, v in contenuto["largo"].items() if k != "curva"}}, indent=1
        )
    )
    print(contenuto["largo"]["curva"][::8])


if __name__ == "__main__":
    main()
