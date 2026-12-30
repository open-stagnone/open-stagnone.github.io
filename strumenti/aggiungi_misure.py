"""Trasforma un file di misure ricevuto (contributi/modello_misure.csv) in strati della mappa, uno per grandezza e unita'.
Uso:  python aggiungi_misure.py misure.csv --fonte "Nome dell'ente, anno" --licenza "CC BY 4.0" [--pubblico]
Nasce "da confermare": con --stato si alza a esplorativo o validato, dopo averlo controllato con altri dati.
Se un punto ha misure a profondita' diverse, i valori restano separati. Se lo stesso nome sta in due posti, si ferma.
Senza --pubblico lo strato si vede solo in locale. Dopo, lanciare costruisci.py, miniature.py e controlla.py.
"""

import argparse, hashlib, json, math, re, sys, unicodedata
from pathlib import Path
import geopandas as gpd, pandas as pd

R = Path(__file__).resolve().parents[1]
LOCALI = R / "dati/da_autorizzare"
SERVONO = ["punto", "latitudine", "longitudine", "data_ora_utc", "grandezza", "valore", "unita"]
STESSO_POSTO = 100  # metri: quanto puo' spostarsi una barca restando allo stesso punto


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
    if "profondita_m" not in d:
        d["profondita_m"] = ""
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


def stazioni_doppie(d):
    """Lo stesso nome in due posti diversi: farne la media metterebbe il punto dove nessuno ha misurato."""
    for nome, q in d.groupby("punto"):
        nord = (q.latitudine.max() - q.latitudine.min()) * 111_000
        est = (q.longitudine.max() - q.longitudine.min()) * 87_800
        if (lontani := math.hypot(nord, est)) > STESSO_POSTO:
            yield f"{nome}: posizioni distanti fino a {lontani:.0f} metri"


def riassumi(q, u, it):
    """Una riga per punto. Le misure fatte a profondita' diverse restano separate: superficie e fondo non si mescolano."""
    fondo = pd.to_numeric(q.profondita_m.str.strip().str.replace(",", "."), errors="coerce")
    strati = [(None if pd.isna(p) else p, v) for p, v in q.valore.groupby(fondo, dropna=False)]
    metri = lambda p: f"{p:g}".replace(".", ",")
    a = lambda p: "" if p is None else f" a {metri(p)} m"
    if len(strati) == 1:
        misura = f"{it(q.valore.mean())} {u}"
        dettaglio = (
            "una misura"
            if len(q) == 1
            else f"media di {len(q)} misure, da {it(q.valore.min())} a {it(q.valore.max())}"
        )
        dettaglio += a(strati[0][0]) and f",{a(strati[0][0])} di profondità"
    else:
        misura = " · ".join(f"{it(v.mean())} {u}{a(p) or ', profondità non detta'}" for p, v in strati)
        dettaglio = f"{len(q)} misure a profondità diverse"
    primo, ultimo = q.ora.min(), q.ora.max()
    quando = f"{primo:%d/%m/%Y}" + ("" if primo.date() == ultimo.date() else f" – {ultimo:%d/%m/%Y}")
    return dict(
        misura=misura,
        dettaglio=f"{dettaglio}, {quando}",
        misure=len(q),
        lat=q.latitudine.mean(),
        lon=q.longitudine.mean(),
    )


quanti = lambda n, uno, molti: f"{n} {uno if n == 1 else molti}"


def main():
    a = argparse.ArgumentParser()
    a.add_argument("file")
    a.add_argument("--fonte", required=True)
    a.add_argument("--licenza", required=True)
    a.add_argument("--stato", default="da_confermare", choices=("da_confermare", "esplorativo", "validato"))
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
    d["grandezza"], d["unita"] = d.grandezza.str.strip().str.lower(), d.unita.str.strip()
    d["punto"] = d.punto.str.strip()
    if doppie := list(stazioni_doppie(d)):
        sys.exit("Stesso nome, posti diversi. Correggi i nomi e rilancia:\n  " + "\n  ".join(doppie))
    unita, scritte, fatti = d.groupby("grandezza").unita.nunique(), 0, set()
    for (g, u), q in d.groupby(["grandezza", "unita"]):
        s = pd.DataFrame([{"nome": n, **riassumi(p, u, it)} for n, p in q.groupby("punto")])
        chiave = f"{g}|{u}|{a.fonte}"
        pulito = unicodedata.normalize("NFKD", f"{g} {a.fonte}").encode("ascii", "ignore").decode().lower()
        # Il codice finale distingue le unita' e i nomi lunghi che cominciano uguali: ogni gruppo ha il suo file.
        codice = hashlib.sha256(chiave.encode("utf-8")).hexdigest()[:6]
        i = f"mis_{re.sub(r'[^a-z0-9]+', '_', pulito).strip('_')[:40]}_{codice}"
        if i in fatti:
            sys.exit(f"Due gruppi di misure con lo stesso nome di file, {i}: mi fermo.")
        fatti.add(i)
        f = cart / f"{i}.geojson"
        gpd.GeoDataFrame(
            s[["nome", "misura", "dettaglio", "misure"]], geometry=gpd.points_from_xy(s.lon, s.lat), crs=4326
        ).to_file(f, driver="GeoJSON")
        scritte += sum(
            p["properties"]["misure"] for p in json.loads(f.read_text(encoding="utf-8"))["features"]
        )
        rel = f.relative_to(R).as_posix()
        t = (
            f"{g[0].upper()}{g[1:]} misurata"
            if g.split()[0].endswith("a") or g.startswith(("salinità", "velocità", "torbidità"))
            else f"{g[0].upper()}{g[1:]}, misure"
        ) + (f" ({u})" if unita[g] > 1 else "")
        E = [x for x in E if x["id"] != i] + [
            dict(
                id=i,
                tipo="geojson",
                gruppo="contributi",
                ordine=68,
                pubblico=a.pubblico,
                titolo=t,
                breve=f"{quanti(len(s), 'punto', 'punti')}, {quanti(len(q), 'misura', 'misure')}",
                variabile=f"{g[0].upper()}{g[1:]}, {u}"[:92],
                dato=f"Misure sul posto, {a.fonte}"[:92],
                campione=f"{quanti(len(q), 'misura', 'misure')} in {quanti(len(s), 'punto', 'punti')}",
                testo=f"Misure fatte sul posto da {a.fonte}. Tocca un punto per leggere il valore.",
                file=rel,
                scarica=rel,
                stile=dict(tipo="circle", colore="#c2410c", etichette=12.5),
                popup="{nome}<b>{misura}</b>{dettaglio}",
                legenda=dict(voci=[["#c2410c", "Punti di misura"]]),
                stato=a.stato,
                fonte=a.fonte,
                credito=a.fonte,
                periodo=f"{q.ora.min():%d/%m/%Y} – {q.ora.max():%d/%m/%Y}",
                licenza=a.licenza,
                limite="Misure dirette. Per precisione e strumenti vedere la scheda dei dati.",
            )
        ]
        print(f"{t}: {quanti(len(s), 'punto', 'punti')}, {quanti(len(q), 'misura', 'misure')} -> {rel}")
    if scritte != len(d):
        sys.exit(f"Lette {len(d)} misure ma scritte {scritte}: mi fermo senza toccare l'elenco degli strati.")
    reg.write_text(json.dumps(E, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Ora lancia costruisci.py, miniature.py e controlla.py.")


if __name__ == "__main__":
    main()
