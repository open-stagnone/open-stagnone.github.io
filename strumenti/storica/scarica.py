"""Scarica i ritagli di Landsat 4, 5 e 7 sulla laguna, dal 1984 al 2023: temperatura, maschera delle nubi, incertezza.
Stessa griglia e stesso formato dei ritagli di Landsat 8 e 9 del sito (strumenti/scarica_landsat.py), cosi' si leggono con le stesse funzioni.
Si riprende da dove si era interrotto. Uso: python scarica.py"""

import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI.parent))
import numpy as np, scarica_landsat as s

FUORI = QUI / "ingressi/ritagli"
FUORI.mkdir(parents=True, exist_ok=True)


def elenco():
    """Tutti i passaggi di qualita' migliore (T1) sulla traccia 190/034, la stessa di Landsat 8 e 9. Si cerca una volta sola."""
    f = QUI / "ingressi/archivio.json"
    if f.exists():
        return json.loads(f.read_text())

    def anno(a):
        r = s.chiedi(
            f"{s.ARCHIVIO}/stac/v1/search",
            {
                "collections": ["landsat-c2-l2"],
                "bbox": s.AREA,
                "datetime": f"{a}-01-01T00:00:00Z/{a}-12-31T23:59:59Z",
                "limit": 200,
                "query": {
                    "platform": {"in": ["landsat-4", "landsat-5", "landsat-7"]},
                    "landsat:wrs_path": {"eq": "190"},
                    "landsat:wrs_row": {"eq": "034"},
                    "landsat:collection_category": {"eq": "T1"},
                },
            },
        )["features"]
        assert len(r) < 200, a
        return r

    with ThreadPoolExecutor(4) as g:
        R = [p for q in g.map(anno, range(1984, 2024)) for p in q]
    A = sorted(
        (
            {
                "id": p["id"],
                **{
                    k: p["properties"][k]
                    for k in ("datetime", "platform", "landsat:wrs_path", "landsat:wrs_row")
                },
                **{
                    n: p["assets"][b]["href"]
                    for n, b in (("termico", "lwir"), ("maschera", "qa_pixel"), ("incertezza", "qa"))
                },
            }
            for p in R
        ),
        key=lambda p: p["datetime"],
    )
    f.write_text(json.dumps(A))
    return A


def uno(p, chiave):
    f = FUORI / f"{p['id']}.npz"
    for k in range(4):
        try:
            d = {n: s.leggi(f"{p[n]}?{chiave}") for n in ("termico", "maschera", "incertezza")}
            break
        except AssertionError as e:
            return p["id"], f"griglia diversa {e}"
        except Exception as e:
            if k == 3:
                return p["id"], type(e).__name__
            time.sleep(2 * (k + 1))
    t = f.with_suffix(".tmp.npz")
    np.savez_compressed(
        t,
        quando=p["datetime"],
        satellite=p["platform"][-1],
        temperatura=d["termico"],
        maschera=d["maschera"],
        incertezza=d["incertezza"],
    )
    t.replace(f)
    return p["id"], ""


def larghi(scene):
    """I ritagli fino alle Egadi, per le zone di mare: solo temperatura e maschera, dei passaggi chiesti."""
    from zone_mare import STORICHE

    STORICHE.mkdir(parents=True, exist_ok=True)
    m = [
        p
        for p in elenco()
        if p["id"].removesuffix("_02_T1") in set(scene) and not (STORICHE / f"{p['id']}.npz").exists()
    ]
    male = []
    print("ritagli larghi da scaricare", len(m), flush=True)

    def prendi(p, chiave):
        for k in range(4):
            try:
                d = {
                    n: s.leggi(f"{p[c]}?{chiave}", mappe=True)
                    for n, c in (("temperatura", "termico"), ("maschera", "maschera"))
                }
                break
            except Exception:
                if k == 3:
                    return p["id"]
                time.sleep(2 * (k + 1))
        t = STORICHE / f"{p['id']}.tmp.npz"
        np.savez_compressed(t, quando=p["datetime"], satellite=p["platform"][-1], **d)
        t.replace(STORICHE / f"{p['id']}.npz")

    for i in range(0, len(m), 60):
        chiave = s.chiedi(f"{s.ARCHIVIO}/sas/v1/token/landsat-c2-l2")["token"]
        with ThreadPoolExecutor(8) as g:
            male += [r for r in g.map(lambda p: prendi(p, chiave), m[i : i + 60]) if r]
    if male:
        raise SystemExit(f"ritagli larghi non riusciti: {male}")
    return STORICHE


def main():
    A = [p for p in elenco() if p["landsat:wrs_path"] == "190" and p["landsat:wrs_row"] == "034"]
    m = [p for p in A if not (FUORI / f"{p['id']}.npz").exists()]
    print("passaggi", len(A), "da scaricare", len(m), flush=True)
    male = []
    t0 = time.time()
    for i in range(0, len(m), 60):  # la chiave dell'archivio scade: se ne chiede una nuova ogni gruppo
        chiave = s.chiedi(f"{s.ARCHIVIO}/sas/v1/token/landsat-c2-l2")["token"]
        with ThreadPoolExecutor(10) as g:
            male += [r for r in g.map(lambda p: uno(p, chiave), m[i : i + 60]) if r[1]]
        print(
            f"{min(i + 60, len(m))} su {len(m)}, {time.time() - t0:.0f} s, non riusciti {len(male)}",
            flush=True,
        )
    (QUI / "ingressi/non_letti.json").write_text(json.dumps(male))
    print("fine;", male[:20], flush=True)


if __name__ == "__main__":
    s.esegui(main)
