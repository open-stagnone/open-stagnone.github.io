"""Quello che le schede di metodo hanno in comune: come si leggono i dati, come si scrivono i numeri e come si disegna un grafico."""

import base64
import io
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio as rio
from PIL import Image
from rasterio.features import geometry_mask

from costa import costa_egadi

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
BLU, VERDE, ROSSO, INCHIOSTRO, RIGA = "#2b5fc0", "#1c7c5a", "#c23a5a", "#0a2c33", "#d5e1df"
ACQUA = "#0e6e78"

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


# -------------------- LE CARTINE --------------------


def incorpora(foto, largo, alto, formato="PNG"):
    memoria = io.BytesIO()
    Image.fromarray(foto).save(
        memoria, formato, **({"quality": 90} if formato == "JPEG" else {"optimize": True})
    )
    dati = base64.b64encode(memoria.getvalue()).decode()
    return f'<image href="data:image/{formato.lower()};base64,{dati}" width="{largo}" height="{alto:.1f}" preserveAspectRatio="none"/>'


class Cartina:
    """Un riquadro di mappa in UTM 33N, con mare e terra gia' disegnati."""

    def __init__(self, ovest, sud, est, nord, largo, passo=20):
        self.ovest, self.sud, self.est, self.nord, self.largo = ovest, sud, est, nord, largo
        self.alto = largo * (nord - sud) / (est - ovest)
        forma = int((nord - sud) // passo), int((est - ovest) // passo)
        griglia = rio.transform.from_origin(ovest, nord, passo, passo)
        mare = gpd.GeoSeries([costa_egadi()], crs=3857).to_crs(32633)
        laguna = (
            gpd.read_file(DATI / "temperatura" / "settori.geojson")
            .to_crs(32633)
            .set_index("id")
            .geometry["laguna"]
        )
        foto = np.full((*forma, 3), (201, 208, 205), "u1")
        foto[geometry_mask([*mare, laguna], forma, griglia, invert=True)] = (236, 242, 241)
        self.pezzi = [incorpora(foto, largo, self.alto)]

    def dove(self, x, y):
        return (
            (x - self.ovest) / (self.est - self.ovest) * self.largo,
            (self.nord - y) / (self.nord - self.sud) * self.alto,
        )

    def tratto(self, xy):
        return "M" + "L".join("{:.1f} {:.1f}".format(*self.dove(*c[:2])) for c in xy)

    def scritta(self, x, y, testo, colore=INCHIOSTRO, grandezza=8.5, ancora="middle"):
        a, b = self.dove(x, y)
        self.pezzi.append(
            f'<text x="{a:.1f}" y="{b:.1f}" font-size="{grandezza}" text-anchor="{ancora}" style="fill:{colore};font-weight:700;paint-order:stroke;stroke:#fff;stroke-opacity:.85;stroke-width:2.6;stroke-linejoin:round">{testo}</text>'
        )

    def gruppo(self, sposta=0, sopra=0):
        i = f"r{id(self)}"
        return f'<g transform="translate({sposta},{sopra})"><clipPath id="{i}"><rect width="{self.largo}" height="{self.alto:.1f}"/></clipPath><g clip-path="url(#{i})">{"".join(self.pezzi)}</g></g>'
