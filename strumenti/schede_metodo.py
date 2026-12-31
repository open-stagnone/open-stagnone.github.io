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
import netCDF4
import numpy as np
import pandas as pd
import rasterio as rio
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject

import zone_mare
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


# -------------------- I GRAFICI DELLA TEMPERATURA --------------------

ACQUA = "#0e6e78"
MOMENTI = (
    ("mattina", "Mattina d'estate", "temperatura_estate_mattina"),
    ("pomeriggio", "Pomeriggio d'estate", "temperatura_estate_pomeriggio"),
    ("notte", "Notte d'estate", "temperatura_estate_notte"),
    ("inverno", "Mattina d'inverno", "temperatura_inverno_mattina"),
)
RITAGLIO = 270600, 4184700, 279700, 4200400  # UTM 33N: la laguna e il mare vicino


def quattro_mappe(e):
    """Le quattro mappe affiancate, con una scala sola: la differenza dalla laguna."""
    stile = tomllib.loads((QUI / "strati.toml").read_text(encoding="utf-8"))
    scala = next(s for s in stile["strato"] if s["id"] == "calore_mattina")["mappa"]
    colori = LinearSegmentedColormap.from_list("t", scala["colori"], 1024)
    ovest, sud, est, nord = RITAGLIO
    settori = gpd.read_file(DATI / "temperatura" / "settori.geojson").to_crs(32633).set_index("id").geometry
    mare = gpd.GeoSeries([costa_egadi()], crs=3857).to_crs(32633)
    qui = Transformer.from_crs(4326, 32633, always_xy=True).transform(e["punto"]["lon"], e["punto"]["lat"])
    largo, pezzi = 122, []
    alto = largo * (nord - sud) / (est - ovest)
    dove = lambda x, y: ((x - ovest) / (est - ovest) * largo, (nord - y) / (nord - sud) * alto)
    for i, (chiave, titolo, file) in enumerate(MOMENTI):
        with rio.open(DATI / "geotiff" / f"{file}.tif") as d:
            finestra = rio.windows.from_bounds(*RITAGLIO, d.transform).round_offsets().round_lengths()
            gradi, griglia = d.read(1, window=finestra, masked=True).filled(np.nan), d.window_transform(
                finestra
            )
        scarto = gradi - e["mappe"][chiave]["riferimento"]
        posto = (np.nan_to_num(scarto) - scala["minimo"]) / (scala["massimo"] - scala["minimo"])
        foto = (colori(np.clip(posto, 0, 1))[..., :3] * 255).astype("u1")
        bagnata = geometry_mask([*mare, settori["laguna"]], gradi.shape, griglia, invert=True)
        foto[np.isnan(gradi)] = (201, 208, 205)
        foto[np.isnan(gradi) & bagnata] = (232, 238, 238)
        memoria = io.BytesIO()
        Image.fromarray(foto).resize((foto.shape[1] * 2, foto.shape[0] * 2), Image.BICUBIC).save(
            memoria, "JPEG", quality=90
        )
        pezzo = [
            f'<image href="data:image/jpeg;base64,{base64.b64encode(memoria.getvalue()).decode()}" width="{largo}" height="{alto:.1f}" preserveAspectRatio="none"/>'
        ]
        for nome in ("bocca_nord", "nord", "centro", "soglia", "sud"):
            for forma in getattr(settori[nome], "geoms", [settori[nome]]):
                punti = "L".join(
                    "{:.1f} {:.1f}".format(*dove(*c)) for c in forma.exterior.simplify(20).coords
                )
                pezzo.append(
                    f'<path d="M{punti}Z" fill="none" stroke="{INCHIOSTRO}" stroke-opacity=".55" stroke-width=".5"/>'
                )
        x, y = dove(*qui)
        pezzo.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="none" stroke="{INCHIOSTRO}" stroke-width="1.3"/>'
        )
        m = e["mappe"][chiave]
        testa = f'<text x="0" y="-15" font-size="9" style="fill:{INCHIOSTRO};font-weight:700">{titolo}</text>'
        testa += f'<text x="0" y="-4.5" font-size="7.8">laguna {numero(m["riferimento"])} °C, {m["passaggi"]} passaggi</text>'
        pezzi.append(f'<g transform="translate({i * (largo + 11)},26)">{testa}{"".join(pezzo)}</g>')
    fermate = "".join(
        f'<stop offset="{k / (len(scala["colori"]) - 1):.3f}" stop-color="{c}"/>'
        for k, c in enumerate(scala["colori"])
    )
    y0, x0, lungo = 26 + alto + 12, 120, 280
    pezzi.append(f'<defs><linearGradient id="calore">{fermate}</linearGradient></defs>')
    pezzi.append(f'<rect x="{x0}" y="{y0:.1f}" width="{lungo}" height="8" rx="3" fill="url(#calore)"/>')
    for v in range(-5, 3):
        x = x0 + lungo * (v - scala["minimo"]) / (scala["massimo"] - scala["minimo"])
        pezzi.append(
            f'<text x="{x:.1f}" y="{y0 + 18:.1f}" font-size="8" text-anchor="middle">{con_segno(v, 0)}</text>'
        )
    pezzi.append(f'<text x="{x0 + lungo + 10}" y="{y0 + 7.5:.1f}" font-size="8">°C dalla laguna</text>')
    return f'<svg viewBox="0 0 521 {y0 + 22:.1f}" role="img">{"".join(pezzi)}</svg>'


def zone_di_mare():
    """Le cinque zone di mare, da sole e sopra la temperatura d'estate."""
    ovest, sud, est, nord = 257200, 4183600, 281000, 4214800
    largo, pezzi = 252, []
    alto = largo * (nord - sud) / (est - ovest)
    dove = lambda x, y: ((x - ovest) / (est - ovest) * largo, (nord - y) / (nord - sud) * alto)
    forme = gpd.read_file(zone_mare.FORME).to_crs(32633).set_index("id").geometry
    usati.add("geotiff/temperatura_estate_mattina.tif")
    with rio.open(DATI / "geotiff" / "temperatura_estate_mattina.tif") as d:
        finestra = rio.windows.from_bounds(ovest, sud, est, nord, d.transform).round_offsets().round_lengths()
        gradi, griglia = d.read(1, window=finestra, masked=True).filled(np.nan), d.window_transform(finestra)
    mare, _ = zone_mare.costa()
    laguna = (
        gpd.read_file(DATI / "temperatura" / "settori.geojson")
        .to_crs(32633)
        .set_index("id")
        .geometry["laguna"]
    )
    fondo = np.full((*gradi.shape, 3), (201, 208, 205), "u1")
    fondo[geometry_mask([mare, laguna], gradi.shape, griglia, invert=True)] = (240, 244, 243)
    caldo = fondo.copy()
    fuori = geometry_mask([mare], gradi.shape, griglia, invert=True) & np.isfinite(gradi)
    scala = LinearSegmentedColormap.from_list(
        "m", ["#0a3a75", "#5b9bcf", "#f0eee8", "#e39a6b", "#a93a17"], 512
    )
    scarto = np.nan_to_num(gradi - np.nanmedian(gradi[fuori]))
    caldo[fuori] = (scala(np.clip((scarto + 1.8) / 3.6, 0, 1))[fuori, :3] * 255).astype("u1")
    TINTE = {
        "bassi": "#b8325a",
        "costiera": "#e39a2d",
        "nord_fuori": "#3f9d6e",
        "lingua": "#2a68b0",
        "egadi": "#8a6bbf",
    }

    def tratto(forma):
        anelli = [a for p in getattr(forma, "geoms", [forma]) for a in (p.exterior, *p.interiors)]
        return "".join(
            "M" + "L".join("{:.1f} {:.1f}".format(*dove(*c)) for c in a.simplify(40).coords) + "Z"
            for a in anelli
        )

    for i, foto in enumerate((fondo, caldo)):
        memoria = io.BytesIO()
        Image.fromarray(foto).save(memoria, "JPEG", quality=88)
        pezzo = [
            f'<image href="data:image/jpeg;base64,{base64.b64encode(memoria.getvalue()).decode()}" width="{largo}" height="{alto:.1f}" preserveAspectRatio="none"/>'
        ]
        for nome, forma in forme.items():
            stile = (
                f'fill="{TINTE[nome]}" fill-rule="evenodd"'
                if i == 0
                else f'fill="none" stroke="{INCHIOSTRO}" stroke-width="1" stroke-dasharray="3 2"'
            )
            pezzo.append(f'<path d="{tratto(forma)}" {stile}/>')
        for nome, x, y in (
            ("nord_fuori", 273600, 4204600),
            ("lingua", 269500, 4187600),
            ("egadi", 266800, 4212700),
            ("costiera", 275200, 4198600),
            ("bassi", 277800, 4192300),
        ):
            a, b = dove(x, y)
            pezzo.append(
                f'<text x="{a:.1f}" y="{b:.1f}" font-size="8.5" text-anchor="middle" style="fill:{TINTE[nome] if i else INCHIOSTRO};font-weight:750;paint-order:stroke;stroke:#fff;stroke-width:3;stroke-linejoin:round">{zone_mare.ZONE[nome][0]}</text>'
            )
        pezzi.append(f'<g transform="translate({i * (largo + 16)},0)">{"".join(pezzo)}</g>')
    return f'<svg viewBox="0 0 520 {alto:.1f}" role="img" style="width:78%;margin:0 auto">{"".join(pezzi)}</svg>'


def gli_scarti(m):
    """Le differenze di tutti i passaggi in fila: ogni pallino uno, impilati dove si somigliano."""
    g = Grafico(480, 86, (-0.5, 0.7), (0, 1), (8, 10, 34, 10))
    base, impilati = g.alto - g.sotto, {}
    basso, alto = (g.px(v) for v in m["intervallo"])
    g.pezzi.append(
        f'<rect x="{basso:.1f}" y="6" width="{alto - basso:.1f}" height="{base - 6}" fill="{ACQUA}" fill-opacity=".14"/>'
    )
    g.pezzi.append(
        f'<path d="M{g.px(-0.5):.1f} {base}H{g.px(0.7):.1f}" stroke="{INCHIOSTRO}" stroke-width=".8"/>'
    )
    for v in m["scarti"]:
        cesta = round(v / 0.02)
        impilati[cesta] = impilati.get(cesta, 0) + 1
        g.pezzi.append(
            f'<circle cx="{g.px(cesta * 0.02):.1f}" cy="{base + 1 - 6 * impilati[cesta]:.1f}" r="2.7" fill="{ACQUA}"/>'
        )
    x = g.px(m["mediana"])
    g.pezzi.append(f'<path d="M{x:.1f} 4V{base}" stroke="{ROSSO}" stroke-width="1.6"/>')
    for v in (-0.4, -0.2, 0, 0.2, 0.4, 0.6):
        g.testo(g.px(v), base + 13, con_segno(v, 1), ancora="middle")
    g.testo(g.px(0.1), base + 27, "Differenza dalla laguna, °C", ancora="middle")
    return g.svg()


def nell_anno(a):
    g = Grafico(520, 165, (1, 365), (5, 35), (20, 10, 24, 28))
    for v in (5, 15, 25, 35):
        y = g.py(v)
        g.pezzi.append(
            f'<path d="M{g.px(1):.1f} {y:.1f}H{g.px(365):.1f}" stroke="{RIGA}" stroke-width=".7"/>'
        )
        g.testo(g.sinistra - 5, y + 3, str(v), ancora="end")
    for k, mese in enumerate("G F M A M G L A S O N D".split()):
        g.testo(g.px(15 + 30.4 * k), g.alto - 9, mese, ancora="middle")
    g.testo(g.sinistra - 5, g.sopra - 9, "°C")
    g.punti(a["giorni"], a["gradi"], ACQUA, 1.9, 0.5)
    g.linea(a["curva"], ROSSO, 1.8)
    return g.svg()


def quarant_anni(t):
    """Gli anni come li danno i satelliti e come sono dopo le correzioni, con le due rette."""
    g = Grafico(520, 185, (1983, 2027), (-4, 2), (20, 92, 24, 28))
    for v in (-4, -2, 0, 2):
        y = g.py(v)
        g.pezzi.append(
            f'<path d="M{g.px(1983):.1f} {y:.1f}H{g.px(2027):.1f}" stroke="{RIGA}" stroke-width=".7"/>'
        )
        g.testo(g.sinistra - 5, y + 3, con_segno(v, 0), ancora="end")
    for v in (1985, 1995, 2005, 2015, 2025):
        g.testo(g.px(v), g.alto - 9, str(v), ancora="middle")
    g.testo(g.sinistra - 5, g.sopra - 9, "Scarto dal valore tipico, °C")
    grigio = "#8b9aa0"
    for nome, colore, tratto in (("grezza", grigio, "4 3"), ("corretta", ACQUA, "")):
        s = t[nome]
        for anno, v in s["anni"]:
            if (
                nome == "grezza" and anno >= 2022
            ):  # da qui ci sono solo Landsat 8 e 9: i due valori coincidono
                continue
            pieno = "#fff" if nome == "grezza" else colore
            g.pezzi.append(
                f'<circle cx="{g.px(anno + 0.5):.1f}" cy="{g.py(max(v, -4)):.1f}" r="2.3" fill="{pieno}" stroke="{colore}" stroke-width="1"/>'
            )
        retta = lambda anno: s["zero"] + s["stima"] * (anno - 2020) / 10
        g.linea([(1984, retta(1984)), (2027, retta(2027))], colore, 1.8, tratto)
    c, r = t["corretta"], t["grezza"]
    x = g.px(2027) + 6
    alto = g.py(c["zero"] + c["stima"] * 0.7)
    g.testo(x, alto + 14, "Corretti", f"fill:{ACQUA};font-weight:700")
    g.testo(x, alto + 25, f"{con_segno(c['stima'], 2)} °C in 10 anni", f"fill:{ACQUA}", grandezza=8)
    g.testo(x, alto - 16, "Come sono", "fill:#5a6b72;font-weight:700")
    g.testo(x, alto - 5, f"{con_segno(r['stima'], 2)} °C in 10 anni", "fill:#5a6b72", grandezza=8)
    return g.svg()


def contro_le_sonde(coppie):
    g = Grafico(250, 200, (8, 34), (8, 34), (20, 8, 34, 28))
    g.assi((10, 15, 20, 25, 30), (10, 15, 20, 25, 30), "Sonda di ARPA, °C", "Satellite, °C")
    g.linea([(8, 8), (34, 34)], INCHIOSTRO, 0.8, "3 2")
    g.punti([a for a, _ in coppie], [b for _, b in coppie], ACQUA, 2.2, 0.55)
    return g.svg().replace("<svg ", '<svg style="width:52%;margin:0 auto" ', 1)


def temperatura():
    e = leggi("metodi/temperatura.json")
    return dict(
        e=e,
        h=leggi("temperatura/storica.json"),
        a=leggi("acqua/acqua.json"),
        luoghi=(
            ("settore_bocca_nord", "Bocca Nord"),
            ("settore_nord", "Nord"),
            ("settore_centro", "Centro"),
            ("settore_soglia", "Soglia sud"),
            ("settore_sud", "Bacino sud"),
            ("costiera", "Fascia costiera"),
            ("nord_fuori", "Mare a nord"),
            ("lingua", "Lingua fredda"),
            ("egadi", "Mare delle Egadi"),
        ),
        mappe=quattro_mappe(e),
        mare=zone_di_mare(),
        z=leggi("temperatura/zone_mare_prove.json"),
        nomi={n: nome for n, (nome, _) in zone_mare.ZONE.items()},
        scarti=gli_scarti(e["mappa"]),
        anno=nell_anno(e["anno"]),
        lunga=quarant_anni(e["lunga"]["tendenze"]),
        sonde=contro_le_sonde(e["sonde"]),
    )


# -------------------- I GRAFICI DELLE CORRENTI --------------------

SETTORI = ("bocca_nord", "nord", "centro", "soglia", "sud")
MESI = "G F M A M G L A S O N D".split()


def eta_e_correnti():
    """L'eta' dell'acqua d'estate e, accanto, la corrente media di tre giorni con vento diverso."""
    stile = tomllib.loads((QUI / "strati.toml").read_text(encoding="utf-8"))
    scala = next(s for s in stile["strato"] if s["id"] == "ricambio")["mappa"]
    colori = LinearSegmentedColormap.from_list("e", scala["colori"], 1024)
    ovest, sud, est, nord = 273400, 4187700, 279700, 4199600
    largo, pezzi = 122, []
    alto = largo * (nord - sud) / (est - ovest)
    dove = lambda x, y: ((x - ovest) / (est - ovest) * largo, (nord - y) / (nord - sud) * alto)
    settori = gpd.read_file(DATI / "temperatura" / "settori.geojson").to_crs(32633).set_index("id").geometry
    mare = gpd.GeoSeries([costa_egadi()], crs=3857).to_crs(32633)
    griglia = rio.transform.from_origin(ovest, nord, 10, 10)
    forma = (nord - sud) // 10, (est - ovest) // 10
    fondo = np.full((*forma, 3), (201, 208, 205), "u1")
    fondo[geometry_mask([*mare, settori["laguna"]], forma, griglia, invert=True)] = (232, 238, 238)
    usati.update(("geotiff/giorni_in_laguna_estate.tif", "correnti/correnti.nc"))

    def immagine(foto):
        memoria = io.BytesIO()
        Image.fromarray(foto).save(memoria, "PNG", optimize=True)
        return f'<image href="data:image/png;base64,{base64.b64encode(memoria.getvalue()).decode()}" width="{largo}" height="{alto:.1f}" preserveAspectRatio="none"/>'

    def riquadro(i, titolo, sotto, pezzo):
        testa = f'<text x="0" y="-15" font-size="9" style="fill:{INCHIOSTRO};font-weight:700">{titolo}</text>'
        testa += f'<text x="0" y="-4.5" font-size="7.8">{sotto}</text>'
        pezzi.append(f'<g transform="translate({i * (largo + 11)},26)">{testa}{pezzo}</g>')

    with rio.open(DATI / "geotiff" / "giorni_in_laguna_estate.tif") as d:
        giorni = np.full(forma, np.nan, "f4")
        reproject(
            rio.band(d, 1),
            giorni,
            dst_transform=griglia,
            dst_crs=32633,
            dst_nodata=np.nan,
            resampling=Resampling.nearest,
        )
    foto = fondo.copy()
    c_e = np.isfinite(giorni)
    foto[c_e] = (colori(np.clip(giorni[c_e] / scala["massimo"], 0, 1))[:, :3] * 255).astype("u1")
    linee = []
    for nome in SETTORI:
        for forma_ in getattr(settori[nome], "geoms", [settori[nome]]):
            punti = "L".join("{:.1f} {:.1f}".format(*dove(*c)) for c in forma_.exterior.simplify(20).coords)
            linee.append(
                f'<path d="M{punti}Z" fill="none" stroke="{INCHIOSTRO}" stroke-opacity=".6" stroke-width=".5"/>'
            )
    x, y = dove(276956, 4194638)
    linee.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="none" stroke="{ROSSO}" stroke-width="1.5"/>')
    riquadro(0, "Età dell'acqua", "luglio e agosto 2024", immagine(foto) + "".join(linee))

    metri = 6.5  # lunghezza di una freccia da 1 cm/s, nelle unita' del disegno
    with netCDF4.Dataset(DATI / "correnti" / "correnti.nc") as d:
        xs, ys = d["x"][:].data, d["y"][:].data
        medie = (
            np.stack(
                [d["corrente_est"][:].mean(1).filled(np.nan), d["corrente_nord"][:].mean(1).filled(np.nan)], 1
            )
            * 100
        )
    vuoto = immagine(fondo)
    for i, (nome, sotto) in enumerate(
        (("Brezza", "27 luglio 2024"), ("Maestrale", "2 luglio 2024"), ("Scirocco", "6 luglio 2024"))
    ):
        frecce = []
        passo = 11  # una freccia ogni 550 metri, media delle celle attorno
        for r in range(0, len(ys) - passo + 1, passo):
            for c in range(0, len(xs) - passo + 1, passo):
                e, n = medie[i, :, r : r + passo, c : c + passo]
                if np.isfinite(e).sum() < passo * passo * 0.5:
                    continue
                e, n = np.nanmean(e), np.nanmean(n)
                forza = np.hypot(e, n)
                if forza < 0.15:
                    continue
                x, y = dove(xs[c : c + passo].mean(), ys[r : r + passo].mean())
                u, w = e / forza, -n / forza
                lungo = min(forza, 3) * metri / 2 + 1
                a, b = (x - u * lungo, y - w * lungo), (x + u * lungo, y + w * lungo)
                p = 2.2
                frecce.append(
                    f"M{a[0]:.1f} {a[1]:.1f}L{b[0]:.1f} {b[1]:.1f}M{b[0] - p * (u - 0.6 * w):.1f} {b[1] - p * (w + 0.6 * u):.1f}L{b[0]:.1f} {b[1]:.1f}L{b[0] - p * (u + 0.6 * w):.1f} {b[1] - p * (w - 0.6 * u):.1f}"
                )
        riquadro(
            i + 1,
            nome,
            sotto,
            f'{vuoto}<path clip-path="url(#riquadro)" d="{"".join(frecce)}" fill="none" stroke="{ACQUA}" stroke-width="1" stroke-linecap="round"/>',
        )
    y0 = 26 + alto + 10
    fermate = "".join(
        f'<stop offset="{k / (len(scala["colori"]) - 1):.2f}" stop-color="{c}"/>'
        for k, c in enumerate(scala["colori"])
    )
    pezzi.append(
        f'<defs><linearGradient id="eta">{fermate}</linearGradient><clipPath id="riquadro"><rect width="{largo}" height="{alto:.1f}"/></clipPath></defs>'
    )
    pezzi.append(f'<rect x="0" y="{y0:.1f}" width="{largo}" height="7" rx="3" fill="url(#eta)"/>')
    for v, a in ((0, "start"), (25, "middle"), (50, "end")):
        pezzi.append(
            f'<text x="{largo * v / 50}" y="{y0 + 17:.1f}" font-size="8" text-anchor="{a}">{v}{" giorni" if v == 50 else ""}</text>'
        )
    x0 = largo + 11
    pezzi.append(
        f'<path d="M{x0} {y0 + 4:.1f}h{metri + 2}m-2.6 -1.6l2.6 1.6l-2.6 1.6" fill="none" stroke="{ACQUA}" stroke-width="1" stroke-linecap="round"/>'
    )
    pezzi.append(
        f'<text x="{x0 + metri + 8}" y="{y0 + 7:.1f}" font-size="8">1 cm al secondo, media delle 24 ore</text>'
    )
    return f'<svg viewBox="0 0 521 {y0 + 21:.1f}" role="img">{"".join(pezzi)}</svg>'


def tre_forze(f):
    """Le spinte sull'acqua di una cella viste dall'alto, con il nord in su."""
    cx, cy, scala, pezzi = 98, 84, 300, []
    pezzi.append(f'<rect x="{cx - 24}" y="{cy - 24}" width="48" height="48" rx="3" fill="#e3efed"/>')
    for nome, chiave, colore, dx, dy, ancora in (
        ("Vento", "vento_n", "#5a6b72", 5, 9, "start"),
        ("Pendenza", "pendenza_n", BLU, -3, -5, "middle"),
        ("Attrito", "attrito_n", ROSSO, 6, 1, "start"),
    ):
        e, n = f[chiave]
        x, y = cx + e * scala, cy - n * scala
        lungo = np.hypot(x - cx, y - cy)
        u, w, p = (x - cx) / lungo, (y - cy) / lungo, 5
        pezzi.append(
            f'<path d="M{cx} {cy}L{x:.1f} {y:.1f}M{x - p * (u - 0.6 * w):.1f} {y - p * (w + 0.6 * u):.1f}L{x:.1f} {y:.1f}L{x - p * (u + 0.6 * w):.1f} {y - p * (w - 0.6 * u):.1f}" fill="none" stroke="{colore}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        )
        pezzi.append(
            f'<text x="{x + dx:.1f}" y="{y + dy:.1f}" font-size="9.5" text-anchor="{ancora}" style="fill:{colore};font-weight:700">{nome}</text>'
        )
    pezzi.append(f'<circle cx="{cx}" cy="{cy}" r="2.6" fill="{INCHIOSTRO}"/>')
    return f'<svg viewBox="0 0 210 150" role="img">{"".join(pezzi)}</svg>'


def otto_giorni(l):
    g = Grafico(520, 150, (0, 8), (-19, 16), (20, 10, 24, 28))
    for v in (-10, 0, 10):
        y = g.py(v)
        g.pezzi.append(f'<path d="M{g.px(0):.1f} {y:.1f}H{g.px(8):.1f}" stroke="{RIGA}" stroke-width=".7"/>')
        g.testo(g.sinistra - 5, y + 3, con_segno(v, 0), ancora="end")
    for k in range(8):
        g.testo(g.px(k + 0.5), g.alto - 9, f"{k + 2} luglio", ancora="middle")
    x = g.px(4)
    g.pezzi.append(
        f'<path d="M{x:.1f} {g.sopra}V{g.alto - g.sotto}" stroke="{INCHIOSTRO}" stroke-width=".7" stroke-dasharray="3 2"/>'
    )
    g.testo(x - 5, g.sopra - 8, "giorni della taratura", ancora="end")
    g.testo(x + 5, g.sopra - 8, "giorni mai usati")
    g.testo(0, g.sopra - 8, "cm")
    inizio = pd.Timestamp("2025-07-02")
    ore = [(pd.Timestamp(o) - inizio).total_seconds() / 86400 for o in l["ore"]]
    g.linea(list(zip(ore, l["misurato"])), "#9aa9ae", 3.2)
    g.linea(list(zip(ore, l["calcolato"])), ROSSO, 1.3)
    return g.svg()


def un_anno_di_eta(zone):
    g = Grafico(520, 175, (0.6, 12.4), (0, 50), (20, 84, 24, 28))
    for v in (0, 10, 20, 30, 40, 50):
        y = g.py(v)
        g.pezzi.append(
            f'<path d="M{g.px(0.6):.1f} {y:.1f}H{g.px(12.4):.1f}" stroke="{RIGA}" stroke-width=".7"/>'
        )
        g.testo(g.sinistra - 5, y + 3, str(v), ancora="end")
    for k, mese in enumerate(MESI):
        g.testo(g.px(k + 1), g.alto - 9, mese, ancora="middle")
    g.testo(0, g.sopra - 9, "Giorni")
    z = {q["id"]: q for q in zone}
    c = z["centro"]
    giro = [*zip(range(1, 13), c["giorni_alto"]), *reversed([*zip(range(1, 13), c["giorni_basso"])])]
    g.pezzi.append(
        f'<path d="M{"L".join(f"{g.px(a):.1f} {g.py(b):.1f}" for a, b in giro)}Z" fill="{ACQUA}" fill-opacity=".16"/>'
    )
    for nome, colore, largo, tratto, alza in (
        ("nord", BLU, 1.4, "", 6),
        ("sud", "#a8641a", 1.4, "", -4),
        ("soglia", "#7a8a90", 1.4, "", 2),
        ("centro", ACQUA, 2.4, "", 0),
    ):
        v = z[nome]["giorni"]
        g.linea(list(zip(range(1, 13), v)), colore, largo, tratto)
        g.testo(g.px(12) + 14, g.py(v[-1]) + 3 + alza, z[nome]["nome"], f"fill:{colore};font-weight:700")
    return g.svg()


def il_sale(i):
    """A sinistra tutte le misure, a destra un punto mese per mese con la fascia fra le ipotesi."""
    g = Grafico(215, 190, (36.5, 51.5), (36.5, 51.5), (30, 6, 34, 28))
    g.assi((38, 42, 46, 50), (38, 42, 46, 50), "Misurato da ARPA, psu", "Calcolato, psu")
    g.linea([(36.5, 36.5), (51.5, 51.5)], INCHIOSTRO, 0.8, "3 2")
    g.punti([c[2] for c in i["coppie"]], [c[3] for c in i["coppie"]], ACQUA, 2.2, 0.55)
    primo = "".join(g.pezzi)
    g = Grafico(290, 190, (0.6, 12.4), (36.5, 51.5), (30, 6, 34, 28))
    for v in (38, 42, 46, 50):
        y = g.py(v)
        g.pezzi.append(
            f'<path d="M{g.px(0.6):.1f} {y:.1f}H{g.px(12.4):.1f}" stroke="{RIGA}" stroke-width=".7"/>'
        )
        g.testo(g.sinistra - 5, y + 3, str(v), ancora="end")
    for k, mese in enumerate(MESI):
        g.testo(g.px(k + 1), g.alto - 21, mese, ancora="middle")
    g.testo(g.sinistra - 5, g.sopra - 9, "Punto fra gli atolli (SM05), psu")
    p, mesi = i["sm05"], range(1, 13)
    giro = [*zip(mesi, p["alto"]), *reversed([*zip(mesi, p["basso"])])]
    g.pezzi.append(
        f'<path d="M{"L".join(f"{g.px(a):.1f} {g.py(b):.1f}" for a, b in giro)}Z" fill="{ACQUA}" fill-opacity=".16"/>'
    )
    g.linea(list(zip(mesi, p["calcolato"])), ACQUA, 2)
    g.punti(mesi, p["misurato"], ROSSO, 3, 1)
    g.testo(g.px(5), g.py(39.3), "Misure", f"fill:{ROSSO};font-weight:700")
    g.testo(g.px(5), g.py(38), "Modello, con la fascia", f"fill:{ACQUA};font-weight:700")
    return f'<svg viewBox="0 0 521 190" role="img">{primo}<g transform="translate(231,0)">{"".join(g.pezzi)}</g></svg>'


def correnti():
    e, r = leggi("metodi/correnti.json"), leggi("correnti/ricambio.json")
    estate = {
        z["id"]: [sum(z[k][6:8]) / 2 for k in ("giorni", "giorni_basso", "giorni_alto")] for z in r["zone"]
    }
    b, f = e["ipotesi"]["bocche"], e["forze"]
    al_giorno = (b["nord"]["entra_m3s"] + b["sud"]["entra_m3s"]) * 86400
    resta = np.add(np.add(f["vento_n"], f["pendenza_n"]), 0)
    return dict(
        intero=lambda x: int(np.floor(x + 0.5)),
        e=e,
        r=r,
        estate=estate,
        giorni=leggi("correnti/giorni.json")["giorni"],
        milioni=f["acqua_m3"] / 1e6,
        entra=al_giorno / 1e6,
        ingenuo=f["acqua_m3"] / al_giorno,
        resta=resta,
        a_mano=100
        * float(np.sqrt(np.hypot(*resta) / (1026 * 9.81) * f["K"] ** 2 * f["profondita"] ** (1 / 3))),
        mappe=eta_e_correnti(),
        freccie=tre_forze(f),
        livelli=otto_giorni(e["livelli"]),
        anno=un_anno_di_eta(r["zone"]),
        sale=il_sale(e["ipotesi"]),
    )


SCHEDE = {"batimetria": batimetria, "temperatura": temperatura, "correnti": correnti}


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
        anno_scheda=oggi[:4],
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
