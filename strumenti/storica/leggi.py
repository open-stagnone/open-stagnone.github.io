"""Ogni passaggio di Landsat 4, 5 e 7 trattato esattamente come quelli di Landsat 8 e 9 nel sito: stesse celle da 90 metri, stesse distanze da riva, stesse soglie contro le nubi.
Scrive risultati/passaggi_storici.csv (tutti, con il motivo degli scarti) e risultati/celle_storiche.npz (i valori cella per cella di quelli buoni). Uso: python leggi.py
"""

import importlib, json, sys, warnings

warnings.filterwarnings("ignore")
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

QUI = Path(__file__).resolve().parent
SITO = QUI.parents[1]
sys.path.insert(0, str(QUI.parent))
import numpy as np, pandas as pd, prepara_temperatura as P, zone_mare as zm


def main():
    (QUI / "risultati").mkdir(exist_ok=True)
    g = P.griglia()
    soglie = P.leggi_soglie(g)
    F = [f for f in sorted((QUI / "ingressi/ritagli").glob("L*.npz")) if f.stem.endswith("_T1")]

    def uno(f):
        riga, v = P.leggi(f, g)
        return P.giudica(riga, v, g, soglie)

    with ThreadPoolExecutor(8) as e:
        R = list(e.map(uno, F))
    r = pd.DataFrame([a for a, _ in R])
    cubo = np.stack([v for _, v in R])
    m = P.mediane(cubo, g)
    usate = r.scena[r.esito == "usato"].tolist()
    sys.path.insert(0, str(QUI))
    cartella = importlib.import_module("scarica").larghi(usate)
    zm.zone()
    with ThreadPoolExecutor(6) as e:
        larghi = list(e.map(lambda s: zm.passaggio(cartella / f"{s}_02_T1.npz"), usate))
        q = np.stack([x.pop("quadrati") for x in larghi])
        np.savez_compressed(
            QUI / "risultati/quadrati_storici.npz",
            scene=np.array(usate),
            valori=np.where(np.isfinite(q), q, P.VUOTO).astype("i2"),
        )
        fuori = (
            pd.DataFrame(dict(zip(usate, larghi))).T.reindex(r.scena).reset_index(drop=True)
        )  # le zone di mare, dai ritagli larghi
    T = pd.concat(
        [r, pd.DataFrame({f"{n}_c": m[n] for n in P.DALLE_CELLE}), fuori.add_suffix("_c")], axis=1
    ).sort_values("data_utc")
    T.round(3).to_csv(QUI / "risultati/passaggi_storici.csv", index=False)
    ok = (r.esito == "usato").to_numpy()
    np.savez_compressed(
        QUI / "risultati/celle_storiche.npz",
        scene=r.scena[ok].to_numpy(str),
        valori=np.where(np.isfinite(cubo[ok]), cubo[ok], P.VUOTO).astype("i2"),
    )
    print("passaggi T1", len(r), "| esiti", r.esito.value_counts().to_dict())
    y = T[T.esito == "usato"]
    print(
        "usati per satellite",
        y.satellite.value_counts().to_dict(),
        "| per anno",
        y.groupby(y.data_utc.dt.year).size().to_dict(),
    )


if __name__ == "__main__":
    main()
