"""Trasforma un file di misure ricevuto (contributi/modello_misure.csv) in strati della mappa, uno per grandezza.
Uso:  python aggiungi_misure.py misure.csv --fonte "Nome dell'ente, anno" --licenza "CC BY 4.0" [--pubblico]
Senza --pubblico lo strato si vede solo in locale. Dopo, lanciare costruisci.py, miniature.py e controlla.py.
"""

import argparse, json, re, sys, unicodedata
from pathlib import Path
import geopandas as gpd, pandas as pd

R = Path(__file__).resolve().parents[1]
LOCALI = R / "dati/da_autorizzare"
SERVONO = ["punto", "latitudine", "longitudine", "data_ora_utc", "grandezza", "valore", "unita"]


def leggi(f):
    """Accetta virgola o punto e virgola come separatore, punto o virgola nei decimali."""
    t = Path(f).read_text(encoding="utf-8-sig", errors="replace")
    sep = ";" if t.split("\n")[0].count(";") > t.split("\n")[0].count(",") else ","
    d = pd.read_csv(f, sep=sep, dtype=str, encoding="utf-8-sig", encoding_errors="replace").fillna("")
    d.columns = [c.strip().lower() for c in d.columns]
    manca = [c for c in SERVONO if c not in d.columns]
    if manca:
        sys.exit("Mancano le colonne: " + ", ".join(manca))
    d = d[~d.punto.str.upper().str.startswith("ESEMPIO")].copy()
    for c in ("latitudine", "longitudine", "valore"):
        d[c] = pd.to_numeric(d[c].str.strip().str.replace(",", "."), errors="coerce")
    g = d.data_ora_utc.str.strip()
    x = pd.to_datetime(g, errors="coerce", utc=True, format="ISO8601")
    m = x.isna()  # 2025-07-16 oppure 2025-07-16T09:30:00Z
    if m.any():
        x[m] = pd.to_datetime(
            g[m], errors="coerce", utc=True, format="mixed", dayfirst=True
        )  # 16/07/2025 09:30
    d["ora"] = x
    return d


def controlla(d):
    p = [
        (
            "valore, coordinate o data non leggibili",
            d[["latitudine", "longitudine", "valore"]].isna().any(axis=1) | d.ora.isna(),
        ),
        (
            "coordinate fuori dallo Stagnone",
            ~(d.latitudine.between(37.70, 38.02) & d.longitudine.between(12.25, 12.62)),
        ),
        ("unità mancante", d.unita.str.strip() == ""),
        ("data nel futuro", d.ora > pd.Timestamp.now(tz="UTC")),
    ]
    via = pd.Series(False, d.index)
    for motivo, m in p:
        m = m.fillna(True) & ~via
        if m.any():
            print(
                f"Scarto {quanti(int(m.sum()), 'riga', 'righe')}, {motivo}. La prima è la riga {int(m.idxmax()) + 2} del file."
            )
        via |= m
    return d[~via]


quanti = lambda n, uno, molti: f"{n} {uno if n == 1 else molti}"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("file")
    a.add_argument("--fonte", required=True)
    a.add_argument("--licenza", required=True)
    a.add_argument("--pubblico", action="store_true")
    a = a.parse_args()
    d = controlla(leggi(a.file))
    if d.empty:
        sys.exit("Nessuna misura utilizzabile.")
    it = lambda v: f"{v:.3g}".replace(".", ",") if abs(v) < 1 else f"{v:.1f}".replace(".", ",")
    cart = R / "dati/contributi" if a.pubblico else LOCALI
    cart.mkdir(parents=True, exist_ok=True)
    reg = (R / "contributi" if a.pubblico else LOCALI) / "strati_aggiunti.json"
    E = json.loads(reg.read_text(encoding="utf-8")) if reg.exists() else []
    for (g, u), q in d.groupby([d.grandezza.str.strip().str.lower(), d.unita.str.strip()]):
        s = (
            q.groupby("punto")
            .agg(
                lat=("latitudine", "mean"),
                lon=("longitudine", "mean"),
                n=("valore", "size"),
                media=("valore", "mean"),
                minimo=("valore", "min"),
                massimo=("valore", "max"),
                primo=("ora", "min"),
                ultimo=("ora", "max"),
            )
            .reset_index()
        )
        s["nome"] = s.punto
        s["misura"] = [f"{it(m)} {u}" for m in s.media]
        s["dettaglio"] = [
            (
                f"una misura, {p:%d/%m/%Y}"
                if n == 1
                else f"media di {n} misure, da {it(x)} a {it(y)}, {p:%d/%m/%Y}"
                + ("" if p.date() == z.date() else f" – {z:%d/%m/%Y}")
            )
            for n, x, y, p, z in zip(s.n, s.minimo, s.massimo, s.primo, s.ultimo)
        ]
        i = (
            "mis_"
            + re.sub(
                r"[^a-z0-9]+",
                "_",
                unicodedata.normalize("NFKD", f"{g} {a.fonte}").encode("ascii", "ignore").decode().lower(),
            ).strip("_")[:48]
        )
        f = cart / f"{i}.geojson"
        gpd.GeoDataFrame(
            s[["nome", "misura", "dettaglio"]], geometry=gpd.points_from_xy(s.lon, s.lat), crs=4326
        ).to_file(f, driver="GeoJSON")
        rel = f.relative_to(R).as_posix()
        t = (
            f"{g[0].upper()}{g[1:]} misurata"
            if g.split()[0].endswith("a") or g.startswith(("salinità", "velocità", "torbidità"))
            else f"{g[0].upper()}{g[1:]}, misure"
        )
        E = [x for x in E if x["id"] != i] + [
            dict(
                id=i,
                tipo="geojson",
                gruppo="contributi",
                ordine=68,
                pubblico=a.pubblico,
                titolo=t,
                breve=f"{quanti(len(s), 'punto', 'punti')}, {quanti(len(q), 'misura', 'misure')}",
                testo=f"Misure fatte sul posto da {a.fonte}. Tocca un punto per leggere il valore.",
                file=rel,
                scarica=rel,
                stile=dict(tipo="circle", colore="#c2410c", etichette=12.5),
                popup="{nome}<b>{misura}</b>{dettaglio}",
                legenda=dict(voci=[["#c2410c", "Punti di misura"]]),
                stato="solido",
                fonte=a.fonte,
                credito=a.fonte,
                periodo=f"{q.ora.min():%d/%m/%Y} – {q.ora.max():%d/%m/%Y}",
                licenza=a.licenza,
                limite="Misure dirette. Per precisione e strumenti vedere la scheda dei dati.",
            )
        ]
        print(f"{t}: {quanti(len(s), 'punto', 'punti')}, {quanti(len(q), 'misura', 'misure')} -> {rel}")
    reg.write_text(json.dumps(E, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Ora lancia costruisci.py, miniature.py e controlla.py.")


if __name__ == "__main__":
    main()
