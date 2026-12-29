"""Per tutti i passaggi buoni, vecchi e nuovi: la radiazione termica misurata dal satellite prima di ogni correzione (ST_TRAD) e quello che l'archivio ha usato per correggerla (trasmissione e radiazione dell'atmosfera).
Serve a rifare la temperatura con la stessa atmosfera per tutti gli anni. Scrive ingressi/radianza/SCENA.npz. Uso: python radianza.py
"""

import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

QUI = Path(__file__).resolve().parent
SITO = QUI.parents[1]
sys.path.insert(0, str(QUI.parent))
import numpy as np, pandas as pd, scarica_landsat as s

FUORI = QUI / "ingressi/radianza"
FUORI.mkdir(parents=True, exist_ok=True)
BANDE = ("trad", "atran", "urad", "drad")


def elenco():
    """Indirizzo della cartella di ogni scena: le bande hanno tutte lo stesso nome con la fine diversa."""
    a = pd.read_csv(QUI / "risultati/passaggi_storici.csv")
    vecchie = set(a[a.esito == "usato"].scena)
    E = {
        p["id"].removesuffix("_02_T1"): p["termico"]
        for p in json.loads((QUI / "ingressi/archivio.json").read_text())
    }
    R = {k: E[k] for k in vecchie}
    b = pd.read_csv(SITO / "dati/temperatura/passaggi.csv")
    nuove = set(b[b.esito == "usato"].scena)
    f = QUI / "ingressi/archivio_89.json"
    if not f.exists():
        f.write_text(
            json.dumps(
                {k.removesuffix("_02_T1"): p["assets"]["lwir11"]["href"] for k, p in s.archivio().items()}
            )
        )
    N = json.loads(f.read_text())
    return {**R, **{k: N[k] for k in nuove}}


def uno(k, u, chiave):
    f = FUORI / f"{k}.npz"
    for n in range(4):
        try:
            d = {b: s.leggi(f"{u.rsplit('_ST_', 1)[0]}_ST_{b.upper()}.TIF?{chiave}") for b in BANDE}
            break
        except Exception as e:
            if n == 3:
                return k, type(e).__name__
            time.sleep(2 * (n + 1))
    t = f.with_suffix(".tmp.npz")
    np.savez_compressed(t, **d)
    t.replace(f)
    return k, ""


def main():
    E = elenco()
    m = [(k, u) for k, u in E.items() if not (FUORI / f"{k}.npz").exists()]
    print("scene", len(E), "da scaricare", len(m), flush=True)
    male = []
    t0 = time.time()
    for i in range(0, len(m), 60):
        chiave = s.chiedi(f"{s.ARCHIVIO}/sas/v1/token/landsat-c2-l2")["token"]
        with ThreadPoolExecutor(10) as g:
            male += [r for r in g.map(lambda q: uno(*q, chiave), m[i : i + 60]) if r[1]]
        print(
            f"{min(i + 60, len(m))} su {len(m)}, {time.time() - t0:.0f} s, non riusciti {len(male)}",
            flush=True,
        )
    print("fine;", male[:10], flush=True)


if __name__ == "__main__":
    s.esegui(main)
