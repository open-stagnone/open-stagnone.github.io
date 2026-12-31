"""Le schede di metodo in PDF: come e' fatto ogni strato, con dati, formule, esempi svolti, errori e limiti.

Il testo sta in metodi/*.html. I numeri vengono dagli stessi file che usa il sito, cosi' la scheda e la mappa non possono dire due cose
diverse; se cambia una mappa si rilancia questo script, e finche' non lo si fa controlla.py lo segnala. Per stampare usa Microsoft Edge, senza aprirlo.

    python schede_metodo.py

Oltre a requisiti.txt servono jinja2 e matplotlib. Scrive dati/metodi/*.pdf.
"""

import base64
import hashlib
import io
import json
import re
import subprocess
import tempfile
import tomllib
from datetime import date
from pathlib import Path

import geopandas as gpd
import jinja2
import numpy as np
import pandas as pd
import rasterio as rio
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image
from pyproj import Transformer
from rasterio.features import geometry_mask

from costa import costa_egadi
from prepara_profondita import in_lettere

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
EDGE = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
BLU, VERDE, ROSSO, INCHIOSTRO, RIGA = "#2b5fc0", "#1c7c5a", "#c23a5a", "#0a2c33", "#d5e1df"
BORDO = "#6a1f4e"
IMMAGINI_LAGUNA = 139  # quelle scaricate da scarica_sentinel_laguna.py, prima di scartare i giorni


usati = (
    set()
)  # i file da cui vengono i numeri della scheda: controlla.py guarda che non siano cambiati dopo la stampa


def leggi(nome):
    usati.add(nome)
    return json.loads((DATI / nome).read_text(encoding="utf-8"))


# -------------------- COME SI SCRIVONO I NUMERI --------------------


def numero(x, decimali=1):
    return f"{x:,.{decimali}f}".replace(",", " ").replace(".", ",").replace(" ", ".").replace("-", "−")


def con_segno(x, decimali=3):
    testo = numero(x, decimali)
    return testo if testo.startswith("−") or not float(f"{x:.{decimali}f}") else f"+{testo}"


def fascia(f, unita):
    da, a = (f"{x:g}".replace(".", ",") for x in f[:2])
    return f"oltre {da} {unita}" if f[1] == 9 else f"{da}–{a} {unita}"


# -------------------- I GRAFICI --------------------


class Grafico:
    """Un riquadro con due assi, in SVG: pochi segni, scritte vicine a quello che spiegano."""

    def __init__(self, largo, alto, x, y, margini=(12, 8, 34, 40)):
        self.largo, self.alto, self.x, self.y = largo, alto, x, y
        self.sopra, self.destra, self.sotto, self.sinistra = margini
        self.pezzi = []

    def px(self, v):
        a, b = self.x
        return self.sinistra + (v - a) / (b - a) * (self.largo - self.sinistra - self.destra)

    def py(self, v):
        a, b = self.y
        return self.sopra + (b - v) / (b - a) * (self.alto - self.sopra - self.sotto)

    def testo(self, x, y, cosa, stile="", ancora="start", grandezza=9):
        self.pezzi.append(
            f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{ancora}" font-size="{grandezza}" style="{stile}">{cosa}</text>'
        )

    def assi(self, tacche_x, tacche_y, nome_x, nome_y, scrivi_y=str):
        a, b = self.x
        for v in tacche_y:
            y = self.py(v)
            self.pezzi.append(
                f'<path d="M{self.px(a):.1f} {y:.1f}H{self.px(b):.1f}" stroke="{RIGA}" stroke-width=".7"/>'
            )
            self.testo(self.sinistra - 5, y + 3, scrivi_y(v), ancora="end")
        for v in tacche_x:
            self.testo(self.px(v), self.alto - self.sotto + 13, numero(v, 0), ancora="middle")
        self.testo((self.px(a) + self.px(b)) / 2, self.alto - 6, nome_x, ancora="middle")
        self.testo(self.sinistra - 5, self.sopra - 9, nome_y, ancora="start")

    def linea(self, punti, colore, spessore=1.8, tratto=""):
        d = "M" + "L".join(f"{self.px(x):.1f} {self.py(y):.1f}" for x, y in punti)
        self.pezzi.append(
            f'<path d="{d}" fill="none" stroke="{colore}" stroke-width="{spessore}" stroke-dasharray="{tratto}" stroke-linejoin="round"/>'
        )

    def punti(self, xs, ys, colore, raggio=1.1, opaco=0.35):
        cerchi = "".join(
            f'<circle cx="{self.px(x):.1f}" cy="{self.py(y):.1f}" r="{raggio}"/>' for x, y in zip(xs, ys)
        )
        self.pezzi.append(f'<g fill="{colore}" fill-opacity="{opaco}">{cerchi}</g>')

    def svg(self):
        return f'<svg viewBox="0 0 {self.largo} {self.alto}" role="img">{"".join(self.pezzi)}</svg>'


def quanto_si_spegne(k, in_piu):
    g = Grafico(520, 150, (0, 25), (0, 100), (20, 76, 34, 34))
    g.assi((0, 5, 10, 15, 20, 25), (0, 25, 50, 75, 100), "Profondità, metri", "Luce rimasta, %")
    z = np.linspace(0, 25, 120)
    for nome, colore in (("blu", BLU), ("verde", VERDE), ("rosso", ROSSO)):
        g.linea(list(zip(z, 100 * np.exp(-k[f"k_{nome}"] * z))), colore, 2)
    fitto = np.linspace(0, 6, 80)
    g.linea(list(zip(fitto, 100 * np.exp(-(k["k_rosso"] + in_piu) * fitto))), BORDO, 2, "4 3")
    for nome, colore, x, y in (
        ("B02 blu", BLU, 25, 100 * np.exp(-k["k_blu"] * 25)),
        ("B03 verde", VERDE, 25, 100 * np.exp(-k["k_verde"] * 25)),
        ("B04 rosso", ROSSO, 1.75, 18),
    ):
        g.testo(g.px(x) + 5, g.py(y) + 3, nome, f"fill:{colore};font-weight:650")
    # Il red edge sta attaccato all'asse: il nome va fuori, con un filo.
    x, y = g.px(0.7), g.py(100 * np.exp(-(k["k_rosso"] + in_piu) * 0.7))
    g.pezzi.append(
        f'<path d="M{x:.1f} {y:.1f}L{g.px(1.9):.1f} {g.py(41):.1f}" stroke="{BORDO}" stroke-width=".8"/>'
    )
    g.testo(
        g.px(2.0),
        g.py(41) + 3,
        "B05 red edge",
        f"fill:{BORDO};font-weight:650;paint-order:stroke;stroke:#fff;stroke-width:3",
    )
    return g.svg()


def la_ricerca(e):
    """Quanto verde manca o avanza a ogni profondita' di prova: dove la curva passa per lo zero, il colore torna."""
    curva = [(z, v) for z, v, _ in e["curva"] if 3 <= z <= 25]
    alto = 10 * np.ceil(max(v for _, v in curva) / 10)
    g = Grafico(520, 170, (3, 25), (-20, alto), (20, 12, 34, 34))
    g.assi(
        (5, 10, 15, 20, 25),
        range(-20, int(alto) + 1, 20),
        "Profondità di prova, metri",
        "Verde previsto meno verde misurato",
        lambda v: numero(v, 0),
    )
    g.linea([(3, 0), (25, 0)], INCHIOSTRO, 0.9)
    g.linea(curva, VERDE, 2)
    x, y = g.px(e["modello"]), g.py(0)
    g.pezzi.append(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#fff" stroke="{ROSSO}" stroke-width="2"/>'
    )
    g.testo(x, y - 12, f"Torna a {numero(e['modello'])} m", f"fill:{ROSSO};font-weight:650", "middle")
    return g.svg()


def confronti(errori):
    """Stima contro laser nelle tre zone."""
    laguna = pd.read_csv(DATI / "profondita" / "profondita_laser.csv").profondita_m.to_numpy()
    alla_cieca = np.array(leggi("profondita/mappa.json")["stime"], float)
    riva, largo = (pd.read_csv(DATI / "profondita" / f"laser_{n}.csv") for n in ("mare", "largo"))
    pezzi = []
    for k, (nome, vera, stima, fine, passo) in enumerate(
        (
            ("Laguna", laguna, alla_cieca, 3.5, 1),
            ("Vicino a riva", riva.profondita_m, riva.stima_m, 6, 2),
            ("Al largo", largo.profondita_m, largo.stima_m, 18, 6),
        )
    ):
        g = Grafico(170, 178, (0, fine), (0, fine), (30, 6, 34, 20))
        tacche = np.arange(0, fine + 0.01, passo)
        g.assi(tacche, tacche, "Laser, m", "Mappa, m", lambda v: numero(v, 0))
        g.linea([(0, 0), (fine, fine)], INCHIOSTRO, 0.8, "3 2")
        c_e = np.isfinite(stima)
        g.punti(
            vera[c_e],
            np.minimum(stima[c_e], fine),
            "#0e6e78",
            1.3 if k == 2 else 0.9,
            0.45 if k == 2 else 0.3,
        )
        g.testo(
            g.sinistra - 5,
            10,
            f"{nome}, errore {errori[k]}",
            f"fill:{INCHIOSTRO};font-weight:700",
            grandezza=9.5,
        )
        pezzi.append(f'<g transform="translate({k * 176},0)">{"".join(g.pezzi)}</g>')
    return f'<svg viewBox="0 0 522 178" role="img">{"".join(pezzi)}</svg>'


def la_mappa(esempi):
    """La mappa completa con la terra in grigio, le isobate, i luoghi e i punti degli esempi."""
    stile = tomllib.loads((QUI / "strati.toml").read_text(encoding="utf-8"))
    scala = next(s for s in stile["strato"] if s["id"] == "batimetria_completa")
    soglie, colori = scala["mappa"]["soglie"], scala["mappa"]["colori"]
    with rio.open(DATI / "geotiff" / "profondita_completa.tif") as d:
        z = np.where(d.read(1) == d.nodata, np.nan, d.read(1))
        griglia, (alto, largo) = d.transform, d.shape
    posto = np.interp(np.nan_to_num(z), soglie, np.linspace(0, 1, len(soglie)))
    foto = (LinearSegmentedColormap.from_list("z", colori, 1024)(posto)[..., :3] * 255).astype("u1")
    mare = gpd.GeoSeries([costa_egadi()], crs=3857).to_crs(32633)
    acqua = geometry_mask(mare, (alto, largo), griglia, invert=True) | np.isfinite(z)
    foto[~np.isfinite(z)] = (226, 235, 238)
    foto[~acqua] = (201, 208, 205)
    # Sulla pagina sta coricata: si tiene la parte con le isole, la laguna e Trapani.
    memoria = io.BytesIO()
    Image.fromarray(foto).resize((largo // 2, alto // 2), Image.LANCZOS).save(memoria, "JPEG", quality=90)
    in_metri = Transformer.from_crs(4326, 32633, always_xy=True)

    def dove(lon, lat):
        x, y = ~griglia * in_metri.transform(lon, lat)
        return x / largo * 300, y / alto * 300 * alto / largo

    h = 300 * alto / largo
    pezzi = [
        f'<image href="data:image/jpeg;base64,{base64.b64encode(memoria.getvalue()).decode()}" width="300" height="{h:.1f}"/>'
    ]
    for f in leggi("profondita/isobate.geojson")["features"]:
        punti = "L".join("{:.1f} {:.1f}".format(*dove(*c)) for c in f["geometry"]["coordinates"])
        pezzi.append(f'<path d="M{punti}" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width=".4"/>')
    for nome, lon, lat in (
        ("Favignana", 12.325, 37.931),
        ("Levanzo", 12.336, 37.998),
        ("Trapani", 12.497, 38.021),
        ("Birgi", 12.487, 37.905),
        ("Marsala", 12.452, 37.7985),
    ):
        x, y = dove(lon, lat)
        pezzi.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="8.5" text-anchor="middle" style="fill:{INCHIOSTRO};font-weight:650;paint-order:stroke;stroke:#fff;stroke-opacity:.8;stroke-width:2.5;stroke-linejoin:round">{nome}</text>'
        )
    for lettera, p in zip("ABC", (*esempi["laguna"]["punti"], esempi["largo"])):
        x, y = dove(p["lon"], p["lat"])
        pezzi.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="#fff" stroke="{ROSSO}" stroke-width="1.6"/><text x="{x:.1f}" y="{y + 3:.1f}" font-size="8" text-anchor="middle" style="fill:{ROSSO};font-weight:800">{lettera}</text>'
        )
    # La scala dei colori, accanto alla mappa.
    x0, y0, lungo = 322, 40, 190
    n = len(soglie) - 1
    fermate = "".join(f'<stop offset="{i / n:.3f}" stop-color="{c}"/>' for i, c in enumerate(colori))
    pezzi.append(
        f'<defs><linearGradient id="scala" x1="0" y1="0" x2="0" y2="1">{fermate}</linearGradient></defs>'
    )
    pezzi.append(
        f'<text x="{x0}" y="{y0 - 20}" font-size="9.5" style="fill:{INCHIOSTRO};font-weight:700">Profondità, metri</text>'
    )
    pezzi.append(f'<rect x="{x0}" y="{y0 - 8}" width="13" height="{lungo}" rx="3" fill="url(#scala)"/>')
    for i, s in enumerate(soglie):
        if s in (0, 1, 2, 3, 5, 10, 15, 20, 25):
            pezzi.append(f'<text x="{x0 + 20}" y="{y0 - 5 + lungo * i / n:.1f}" font-size="9">{s}</text>')
    for i, (colore, testo) in enumerate((("#e2ebee", "Oltre 25 metri"), ("#c9d0cd", "Terra"))):
        y = y0 + lungo + 14 + i * 17
        pezzi.append(
            f'<rect x="{x0}" y="{y}" width="13" height="10" rx="2" fill="{colore}" stroke="#b4cac8" stroke-width=".5"/><text x="{x0 + 20}" y="{y + 8.5}" font-size="9">{testo}</text>'
        )
    metri = griglia.a * largo
    y = h - 14
    pezzi.append(
        f'<path d="M{x0} {y:.1f}h{5000 / metri * 300:.1f}" stroke="{INCHIOSTRO}" stroke-width="1.6"/><text x="{x0}" y="{y - 5:.1f}" font-size="9">5 km</text>'
    )
    return f'<svg viewBox="0 0 420 {h:.1f}" role="img" style="width:73%;margin:0 auto">{"".join(pezzi)}</svg>'


# -------------------- LE SCHEDE --------------------


def batimetria():
    mappa, riva, largo, esempi = (
        leggi(f)
        for f in (
            "profondita/mappa.json",
            "profondita/mare.json",
            "profondita/largo.json",
            "metodi/batimetria.json",
        )
    )
    errori = [
        f"{mappa['errore']['medio_cm']} cm",
        f"{riva['errore']['medio_cm']} cm",
        f"{largo['laser']['medio_cm']} cm",
    ]
    return dict(
        m=mappa,
        r=riva,
        g=largo,
        e=esempi,
        N=largo["numeri"],
        immagini_laguna=IMMAGINI_LAGUNA,
        laser_laguna=leggi("profondita/profili.json")["ripetute"]["mediana_cm"],
        mappa=la_mappa(esempi),
        spegne=quanto_si_spegne(largo["numeri"], esempi["laguna"]["red_edge_in_piu"]),
        ricerca=la_ricerca(esempi["largo"]),
        confronti=confronti(errori),
    )


SCHEDE = {"batimetria": batimetria}


def stampa(nome, contenuto):
    versione = tomllib.loads((QUI / "strati.toml").read_text(encoding="utf-8"))
    versione = versione.get("versione") or versione["sito"]["versione"]
    modelli = jinja2.Environment(
        loader=jinja2.FileSystemLoader(QUI / "metodi"), undefined=jinja2.StrictUndefined
    )
    oggi = date.today().isoformat()
    pagina = modelli.get_template(f"{nome}.html").render(
        v=numero,
        s=con_segno,
        mila=lambda x: numero(x, 0),
        data=in_lettere,
        fascia=fascia,
        cm=lambda a, b: round(abs(a - b) * 100),
        versione=versione,
        oggi=in_lettere(oggi),
        anno=oggi[:4],
        **contenuto,
    )
    # Il file va accanto al modello, perche' trovi stile e caratteri.
    bozza = QUI / "metodi" / f"_{nome}.html"
    bozza.write_text(pagina, encoding="utf-8")
    uscita = DATI / "metodi" / f"{nome}.pdf"
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profilo:
            comando = [
                EDGE,
                "--headless=new",
                "--disable-gpu",
                f"--user-data-dir={profilo}",
                "--no-pdf-header-footer",
            ]
            comando += ["--generate-pdf-document-outline", f"--print-to-pdf={uscita}", bozza.as_uri()]
            subprocess.run(comando, check=True, timeout=60, capture_output=True)
    finally:
        bozza.unlink()
    print(
        f"{uscita.name}: {len(re.findall(rb'/Type */Page[^s]', uscita.read_bytes()))} pagine, {uscita.stat().st_size / 1e3:.0f} kB"
    )


def main():
    impronte = {}
    for nome, prepara in SCHEDE.items():
        usati.clear()
        stampa(nome, prepara())
        impronte[nome] = {f: hashlib.md5((DATI / f).read_bytes()).hexdigest() for f in sorted(usati)}
    (DATI / "metodi" / "schede.json").write_text(
        json.dumps(impronte, indent=1), encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
