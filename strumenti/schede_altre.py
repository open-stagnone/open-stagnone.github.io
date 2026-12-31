"""Le schede di metodo su laser, misure in acqua, riva, immagini dopo il vento e specie: numeri e disegni. Il testo sta in metodi/*.html.

Gli esempi svolti li prepara esempi_schede.py. Si stampano da schede_metodo.py.
"""

import csv

import geopandas as gpd
import numpy as np
import pandas as pd
import tomllib
from PIL import Image
from pyproj import Transformer

from grafici_schede import (
    ACQUA,
    BLU,
    DATI,
    INCHIOSTRO,
    QUI,
    RIGA,
    ROSSO,
    VERDE,
    Cartina,
    Grafico,
    con_segno,
    leggi,
    numero,
    usati,
)

A_METRI = Transformer.from_crs(4326, 32633, always_xy=True)
MESI = "G F M A M G L A S O N D".split()
GRIGIO = "#8b9aa0"
LAGUNA = 273400, 4187300, 279500, 4199300  # UTM 33N


def in_metri(file):
    usati.add(file)
    return gpd.read_file(DATI / file).to_crs(32633)


def righe(g, valori, scrivi=str, dal=None, al=None):
    a, b = g.x
    for v in valori:
        y = g.py(v)
        g.pezzi.append(f'<path d="M{g.px(a):.1f} {y:.1f}H{g.px(b):.1f}" stroke="{RIGA}" stroke-width=".7"/>')
        g.testo(g.sinistra - 5, y + 3, scrivi(v), ancora="end")


def barre(g, valori, dal, passo, colore, opaco=1.0):
    base = g.py(g.y[0])
    for k, v in enumerate(valori):
        if v:
            x, y = g.px(dal + k * passo), g.py(v)
            largo = g.px(dal + passo) - g.px(dal)
            g.pezzi.append(
                f'<rect x="{x + 0.4:.1f}" y="{y:.1f}" width="{max(largo - 0.8, 0.5):.1f}" height="{base - y:.1f}" fill="{colore}" fill-opacity="{opaco}"/>'
            )


# -------------------- IL LASER --------------------


def scala_del_laser():
    stile = tomllib.loads((QUI / "strati.toml").read_text(encoding="utf-8"))
    gradi = next(s for s in stile["strato"] if s["id"] == "profondita")["stile"]["gradi"]
    soglie, tinte = [q for q, _ in gradi], [[int(c[i : i + 2], 16) for i in (1, 3, 5)] for _, c in gradi]
    return (
        lambda v: "#%02x%02x%02x" % tuple(int(np.interp(v, soglie, [c[k] for c in tinte])) for k in range(3)),
        gradi,
    )


def dove_e_passato():
    tinta, gradi = scala_del_laser()
    punti, linee = in_metri("profondita/laser_tutti.geojson"), in_metri("profondita/laser_passaggi.geojson")
    carte = [Cartina(257200, 4183600, 281000, 4214800, 250, 60), Cartina(*LAGUNA, 160, 20)]
    for k, c in enumerate(carte):
        for forma in linee.geometry.simplify(60 if k == 0 else 15):
            for pezzo in getattr(forma, "geoms", [forma]):
                c.pezzi.append(
                    f'<path d="{c.tratto(pezzo.coords)}" fill="none" stroke="#8fa9ab" stroke-width="{0.5 + 0.2 * k}"/>'
                )
        dentro = punti.cx[c.ovest : c.est, c.sud : c.nord].iloc[
            :: 1 if k else 4
        ]  # nella carta grande i punti si coprono
        cerchi = []
        for forma, p in zip(dentro.geometry, dentro.p):
            x, y = c.dove(forma.x, forma.y)
            cerchi.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{0.9 + 0.5 * k}" fill="{tinta(p)}"/>')
        c.pezzi += cerchi
    for nome, x, y in (
        ("Favignana", 262300, 4201400),
        ("Levanzo", 266000, 4208700),
        ("Trapani", 279100, 4210300),
        ("Marsala", 277200, 4186000),
    ):
        carte[0].scritta(x, y, nome)
    a, b = carte
    a.pezzi.append(
        f'<rect x="{a.dove(LAGUNA[0], 0)[0]:.1f}" y="{a.dove(0, LAGUNA[3])[1]:.1f}" width="{(LAGUNA[2] - LAGUNA[0]) / 23800 * 250:.1f}" height="{(LAGUNA[3] - LAGUNA[1]) / 31200 * a.alto:.1f}" fill="none" stroke="{INCHIOSTRO}" stroke-width=".9"/>'
    )
    scala = []
    for k, (v, c) in enumerate(gradi):
        y = 20 + 22 * k
        scala.append(
            f'<circle cx="8" cy="{y}" r="5" fill="{c}"/><text x="18" y="{y + 3}" font-size="9">{numero(v, 1 if v % 1 else 0)}</text>'
        )
    alto = max(a.alto, b.alto)
    return f'<svg viewBox="0 0 480 {alto:.1f}" role="img">{a.gruppo()}{b.gruppo(262)}<g transform="translate(434,0)"><text x="0" y="8" font-size="9" style="font-weight:700">Metri</text>{"".join(scala)}</g></svg>'


def la_striscia(e):
    s = e["striscia"]
    g = Grafico(520, 180, (-400, 400), (-2.1, 0.3), (18, 10, 32, 34))
    g.assi(
        (-400, -200, 0, 200, 400),
        (-2, -1.5, -1, -0.5, 0),
        "Metri lungo la traccia, da sud a nord",
        "Quota, m",
        lambda v: con_segno(v, 1),
    )
    x = g.px(-5), g.px(5)
    g.pezzi.append(
        f'<rect x="{x[0]:.1f}" y="{g.sopra}" width="{x[1] - x[0]:.1f}" height="{g.alto - g.sopra - g.sotto}" fill="{ROSSO}" fill-opacity=".16"/>'
    )
    g.punti(*s["superficie"], GRIGIO, 0.9, 0.5)
    g.punti(*s["fondo"], BLU, 1.2, 0.7)
    g.punti(*s["tolti"], ROSSO, 1.6, 0.9)
    g.testo(g.px(-392), g.py(0.02), "Superficie", f"fill:{GRIGIO};font-weight:700")
    g.testo(g.px(-392), g.py(-1.95), "Fondo", f"fill:{BLU};font-weight:700")
    g.testo(g.px(12), g.py(-1.95), "il tratto dell'esempio", f"fill:{ROSSO};font-weight:700")
    return g.svg()


def i_falsi_fondi(f):
    alto = 1000 * np.ceil(max(f["conta"]) / 1000)
    g = Grafico(520, 165, (0, 2.4), (0, alto), (20, 10, 34, 40))
    righe(g, (0, 2000, 4000, 6000, 8000), lambda v: numero(v, 0))
    for v in (0, 0.5, 1, 1.5, 2):
        g.testo(g.px(v), g.alto - g.sotto + 13, numero(v, 1), ancora="middle")
    g.testo(g.px(1.2), g.alto - 6, "Profondità dell'eco, metri", ancora="middle")
    g.testo(0, 11, "Echi")
    n = int(2.4 / f["passo"])
    barre(g, f["conta"][:n], 0, f["passo"], ROSSO, 0.8)
    g.linea([((k + 0.5) * f["passo"], v) for k, v in enumerate(f["conta_buoni"][:n])], BLU, 2)
    g.testo(g.px(1.24), g.py(6300), "Codici scartati: sempre 0,70 e 1,10 m", f"fill:{ROSSO};font-weight:700")
    g.testo(g.px(1.5), g.py(1500), "Codice normale: il fondo vero", f"fill:{BLU};font-weight:700")
    return g.svg()


def le_ripetute(r):
    n = len(r["conta"])
    tot = sum(r["conta"])
    g = Grafico(300, 150, (0, 4 * n), (0, 28), (20, 8, 34, 30))
    righe(g, (0, 10, 20), lambda v: f"{v}%")
    for v in (0, 20, 40, 60):
        g.testo(g.px(v), g.alto - g.sotto + 13, str(v), ancora="middle")
    g.testo(g.px(2 * n), g.alto - 6, "Differenza fra due date, cm", ancora="middle")
    barre(g, [100 * v / tot for v in r["conta"]], 0, 4, ACQUA, 0.85)
    return g.svg().replace("<svg ", '<svg style="width:58%;margin:0 auto" ', 1)


def laser():
    e, fuori = leggi("metodi/laser.json"), leggi("profondita/laser_fuori.json")
    return dict(
        e=e,
        l=leggi("profondita/profili.json"),
        f=fuori,
        mappa=dove_e_passato(),
        striscia=la_striscia(e),
        falsi=i_falsi_fondi(e["falsi"]),
        ripetute=le_ripetute(e["ripetute"]),
    )


# -------------------- LE MISURE IN ACQUA --------------------

TINTE_PUNTI = ("#2b5fc0", "#4fa3c7", "#c23a5a", "#a8641a", "#1c7c5a", "#7a5fb0")


def punti_e_sale(a):
    c = Cartina(*LAGUNA, 150, 20)
    g = Grafico(355, c.alto, (0.6, 12.4), (36, 52), (22, 66, 26, 30))
    righe(g, (38, 42, 46, 50))
    for k, mese in enumerate(MESI):
        g.testo(g.px(k + 1), g.alto - 8, mese, ancora="middle")
    g.testo(g.sinistra - 5, 11, "Salinità, psu")
    fine = []
    for p, colore in zip(a["punti"], TINTE_PUNTI):
        x, y = A_METRI.transform(p["lon"], p["lat"])
        px, py = c.dove(x, y)
        c.pezzi.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{colore}" stroke="#fff" stroke-width="1.2"/>'
        )
        c.scritta(x + 230, y - 90, p["codice"], colore, 8.5, "start")
        g.linea(list(zip(range(1, 13), p["sale"])), colore, 2.2 if p["codice"] == "SM05" else 1.4)
        fine.append([g.py(p["sale"][-1]) + 3, p, colore])
    fine.sort(key=lambda q: q[0])
    for k in range(1, len(fine)):
        fine[k][0] = max(fine[k][0], fine[k - 1][0] + 11)
    giu = max(0, fine[-1][0] - (g.alto - 24))
    for y, p, colore in fine:
        g.testo(g.px(12) + 9, y - giu, p["nome"], f"fill:{colore};font-weight:700")
    return f'<svg viewBox="0 0 521 {c.alto:.1f}" role="img">{c.gruppo()}<g transform="translate(166,0)">{"".join(g.pezzi)}</g></svg>'


def due_epoche(a):
    p = next(q for q in a["punti"] if q["codice"] == "SM05")
    prima = a["prima"]["punti"][p["prima"]]
    g = Grafico(520, 160, (0.6, 12.4), (36, 52), (20, 76, 24, 28))
    righe(g, (38, 42, 46, 50))
    for k, mese in enumerate(MESI):
        g.testo(g.px(k + 1), g.alto - 9, mese, ancora="middle")
    g.testo(g.sinistra - 5, 11, "Salinità, psu")
    g.linea(list(zip(range(1, 13), prima["sale"])), GRIGIO, 2, "4 3")
    g.linea(list(zip(range(1, 13), p["sale"])), ROSSO, 2.2)
    g.testo(g.px(12) + 12, g.py(prima["sale"][-1]) + 9, "2005–2006", f"fill:{GRIGIO};font-weight:700")
    g.testo(g.px(12) + 12, g.py(p["sale"][-1]) - 3, str(a["anno"]), f"fill:{ROSSO};font-weight:700")
    return g.svg()


def misure():
    a = leggi("acqua/acqua.json")
    usati.add("acqua/arpa_2024.csv")
    t = pd.read_csv(DATI / "acqua" / "arpa_2024.csv")
    tavole = {
        nome: [(q, list(v[colonna])) for q, v in t.sort_values(["punto", "mese"]).groupby("punto")]
        for nome, colonna in (("temperatura", "temperatura_c"), ("ossigeno", "ossigeno_perc"))
    }
    p = next(q for q in a["punti"] if q["codice"] == "SM05")
    return dict(
        e=leggi("metodi/misure.json"),
        a=a,
        mesi=MESI,
        tavole=tavole,
        vecchio=a["prima"]["punti"][p["prima"]],
        mese_scritto="gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split(),
        punti=punti_e_sale(a),
        epoche=due_epoche(a),
    )


# -------------------- LA RIVA --------------------


def tinta_anno(anno, dal=1984, al=2026):
    scala = np.array([(68, 1, 84), (59, 82, 139), (33, 145, 140), (94, 201, 98), (240, 200, 40)], float)
    x = (anno - dal) / (al - dal) * 4
    return "#%02x%02x%02x" % tuple(int(np.interp(x, range(5), scala[:, k])) for k in range(3))


def punta_nel_tempo(p):
    c = Cartina(273900, 4187700, 275900, 4189400, 190, 5)
    rive = in_metri("riva/punta_alga.geojson").sort_values("anno")
    for r in rive.itertuples():
        for pezzo in getattr(r.geometry, "geoms", [r.geometry]):
            c.pezzi.append(
                f'<path d="{c.tratto(pezzo.coords)}" fill="none" stroke="{tinta_anno(r.anno)}" stroke-width="1.1"/>'
            )
    c.pezzi.append(
        f'<path d="{c.tratto([(274500, 4188750), (275420, 4188750)])}" stroke="{ROSSO}" stroke-width="1.6" stroke-dasharray="4 2"/>'
    )
    c.scritta(275440, 4188735, "taglio", ROSSO, 8.5, "start")
    g = Grafico(315, c.alto, (1983, 2028), (-140, 240), (20, 8, 24, 34))
    righe(g, (-100, 0, 100, 200), lambda v: con_segno(v, 0))
    for v in (1985, 1995, 2005, 2015, 2025):
        g.testo(g.px(v), g.alto - 8, str(v), ancora="middle")
    g.testo(0, 11, "Metri verso il mare rispetto al 1984")
    a, b = p["interrotta"]
    g.pezzi.append(
        f'<rect x="{g.px(a - 0.5):.1f}" y="{g.sopra}" width="{g.px(b + 0.5) - g.px(a - 0.5):.1f}" height="{g.alto - g.sopra - g.sotto}" fill="#e8edec"/>'
    )
    g.testo(g.px((a + b) / 2), g.py(190), "interrotta", ancora="middle")
    for q in p["controlli"]["due_metri"]["punti"]:
        x, y = g.px(q[0]), g.py(q[1])
        g.pezzi.append(
            f'<path d="M{x - 3:.1f} {y:.1f}L{x:.1f} {y - 3:.1f}L{x + 3:.1f} {y:.1f}L{x:.1f} {y + 3:.1f}Z" fill="none" stroke="{ROSSO}" stroke-width="1"/>'
        )
    for anno, _, _, metri, _ in p["estati"]:
        if metri is not None:
            g.pezzi.append(
                f'<circle cx="{g.px(anno):.1f}" cy="{g.py(metri):.1f}" r="2.6" fill="{tinta_anno(anno)}"/>'
            )
    x, y = g.px(2010.5), g.py(-105)
    g.pezzi.append(
        f'<path d="M{x - 3:.1f} {y:.1f}l3 -3l3 3l-3 3Z" fill="none" stroke="{ROSSO}" stroke-width="1"/>'
    )
    g.testo(x + 7, y + 3, "immagini a 2 m, a parte", f"fill:{ROSSO}")
    return f'<svg viewBox="0 0 521 {c.alto:.1f}" role="img">{c.gruppo()}<g transform="translate(204,0)">{"".join(g.pezzi)}</g></svg>'


def il_taglio(q):
    g = Grafico(520, 165, (200, 800), (0, 0.42), (20, 10, 34, 34))
    righe(g, (0, 0.1, 0.2, 0.3, 0.4), lambda v: numero(v, 1))
    for v in (200, 400, 600, 800):
        g.testo(g.px(v), g.alto - g.sotto + 13, str(v), ancora="middle")
    g.testo(g.px(500), g.alto - 6, "Metri da ovest a est lungo il taglio", ancora="middle")
    g.testo(0, 11, "Infrarosso vicino riflesso")
    for xs, vs, colore, soglia, riva, anno in (
        (q["x0"], q["v0"], tinta_anno(1984), q["soglia_landsat"], q["riva_1984"], 1984),
        (q["x"], q["v"], "#c79a14", q["soglia"], q["riva"], q["anno"]),
    ):
        punti = [(x, min(v, 0.42)) for x, v in zip(xs, vs) if v is not None and 200 <= x <= 800]
        g.linea(punti, colore, 1.8)
        x, y = g.px(riva), g.py(soglia)
        g.pezzi.append(
            f'<path d="M{x:.1f} {y:.1f}V{g.py(0):.1f}" stroke="{colore}" stroke-width="1" stroke-dasharray="3 2"/><circle cx="{x:.1f}" cy="{y:.1f}" r="3.6" fill="#fff" stroke="{colore}" stroke-width="1.8"/>'
        )
        g.testo(x - 6, y - 7, str(anno), f"fill:{colore};font-weight:700", "end")
    return g.svg()


STATI = {
    "avanza": ("Avanza", BLU),
    "arretra": ("Arretra", "#d9622e"),
    "rotta": ("Rotta e riformata", "#c79a14"),
    "ferma": ("Ferma", "#5a6b72"),
    "incerta": ("Non si può dire", "#b9a6c9"),
}


def costa_e_serie(e):
    c = Cartina(271400, 4185000, 280300, 4204600, 118, 40)
    tavola = in_metri("riva/costa_esterna.geojson")
    for r in tavola.itertuples():
        colore = STATI[r.stato][1]
        for pezzo in getattr(r.geometry, "geoms", [r.geometry]):
            c.pezzi.append(
                f'<path d="{c.tratto(pezzo.coords)}" fill="none" stroke="{colore}" stroke-width="{1.6 if r.stato == "ferma" else 3.2}" stroke-linecap="round"/>'
            )
    usati.add("riva/costa_esterna.csv")
    t = pd.read_csv(DATI / "riva" / "costa_esterna.csv").set_index("taglio").loc[e["taglio"]]
    x, y = c.dove(*A_METRI.transform(t.lon, t.lat))
    c.pezzi.append(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="none" stroke="{ROSSO}" stroke-width="1.6"/>'
    )
    for nome, a, b in (
        ("Birgi", 278900, 4202500),
        ("Isola Lunga", 276900, 4196300),
        ("Marsala", 277100, 4186200),
    ):
        c.scritta(a, b, nome)
    voci = "".join(
        f'<path d="M0 {k * 14 + 4}h12" stroke="{v[1]}" stroke-width="3.2" stroke-linecap="round"/><text x="18" y="{k * 14 + 7}" font-size="9">{v[0]}</text>'
        for k, v in enumerate(STATI.values())
    )
    g = Grafico(285, 170, (1983, 2028), (-30, 110), (20, 8, 24, 34))
    righe(g, (0, 50, 100), lambda v: con_segno(v, 0))
    for v in (1985, 1995, 2005, 2015, 2025):
        g.testo(g.px(v), g.alto - 8, str(v), ancora="middle")
    g.testo(0, 11, "Il punto dell'esempio B: metri verso il mare")
    for k, v in enumerate(e["serie"]):
        if v is not None:
            g.pezzi.append(f'<circle cx="{g.px(1984 + k):.1f}" cy="{g.py(v):.1f}" r="2.3" fill="{BLU}"/>')
    for anno, v in zip((1999, 2005, 2019), e["foto"]):
        a, b = g.px(anno), g.py(v)
        g.pezzi.append(
            f'<path d="M{a - 3.4:.1f} {b:.1f}l3.4 -3.4l3.4 3.4l-3.4 3.4Z" fill="none" stroke="{ROSSO}" stroke-width="1.2"/>'
        )
    a, b = g.px(1986), g.py(92)
    g.pezzi.append(
        f'<path d="M{a - 3:.1f} {b:.1f}l3 -3l3 3l-3 3Z" fill="none" stroke="{ROSSO}" stroke-width="1.2"/>'
    )
    g.testo(a + 7, b + 3, "foto aeree, ISPRA", f"fill:{ROSSO}")
    return f'<svg viewBox="0 0 521 {c.alto:.1f}" role="img">{c.gruppo()}<g transform="translate(130,6)">{voci}</g><g transform="translate(232,{c.alto - 176:.1f})">{"".join(g.pezzi)}</g></svg>'


def meta_strada(e):
    g = Grafico(520, 160, (-140, 100), (0, 0.32), (20, 10, 34, 34))
    righe(g, (0, 0.1, 0.2, 0.3), lambda v: numero(v, 1))
    for v in (-100, -50, 0, 50, 100):
        g.testo(g.px(v), g.alto - g.sotto + 13, con_segno(v, 0), ancora="middle")
    g.testo(
        g.px(-20), g.alto - 6, "Metri lungo il taglio: a sinistra il mare, a destra la terra", ancora="middle"
    )
    g.testo(0, 11, "Infrarosso vicino riflesso")
    linea = lambda vs: [
        (s, min(max(v, 0), 0.32)) for s, v in zip(e["s"], vs) if v is not None and -140 <= s <= 100
    ]
    g.linea(linea(e["v0"]), GRIGIO, 1.6)
    g.linea(linea(e["v"]), BLU, 2)
    for livello, testo in ((e["cresta"], "spiaggia"), (e["livello"], "metà"), (e["mare"], "acqua")):
        y = g.py(livello)
        g.pezzi.append(
            f'<path d="M{g.px(-140):.1f} {y:.1f}H{g.px(e["riva"]) + 40:.1f}" stroke="{BLU}" stroke-width=".8" stroke-dasharray="3 2"/>'
        )
        g.testo(g.px(-138), y - 3, testo, f"fill:{BLU}")
    x, y = g.px(e["riva"]), g.py(e["livello"])
    g.pezzi.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.8" fill="#fff" stroke="{BLU}" stroke-width="2"/>')
    g.testo(x + 8, y + 12, str(e["anno"]), f"fill:{BLU};font-weight:700")
    x = g.px(e["riva_1984"])
    g.testo(x + 8, y + 12, "1984", f"fill:{GRIGIO};font-weight:700")
    return g.svg()


def riva():
    e = leggi("metodi/riva.json")
    p = leggi("riva/riva.json")
    return dict(
        e=e,
        p=p,
        c=leggi("riva/costa.json")["riassunto"],
        punta=punta_nel_tempo(p),
        taglio=il_taglio(e["punta"]),
        costa=costa_e_serie(e["costa"]),
        meta=meta_strada(e["costa"]),
    )


# -------------------- DOPO IL VENTO --------------------


def sei_giorni(giorni):
    """Le immagini del sito, ritagliate attorno alla laguna, sopra mare e terra di un colore solo."""
    ovest, sud, est, nord = 269900, 4183480, 281060, 4204540
    pezzi, largo, stacco = [], 165, 13
    q = 272600, 4187200, 279800, 4199200
    alto = largo * (q[3] - q[1]) / (q[2] - q[0])
    for k, g in enumerate(giorni):
        usati.add(f"burrasche/{g['id']}.webp")
        foto = Image.open(DATI / "burrasche" / f"{g['id']}.webp").convert("RGBA")
        sx, sy = foto.width / (est - ovest), foto.height / (nord - sud)
        foto = foto.crop(
            [
                round(v)
                for v in ((q[0] - ovest) * sx, (nord - q[3]) * sy, (q[2] - ovest) * sx, (nord - q[1]) * sy)
            ]
        )
        base = Image.new("RGBA", foto.size, (150, 158, 154, 255))
        base.alpha_composite(foto)
        base = base.convert("RGB").resize((round(largo * 3.2), round(alto * 3.2)), Image.LANCZOS)
        from grafici_schede import incorpora

        x, y = (k % 3) * (largo + stacco), (k // 3) * (alto + 40)
        px, py = (276956 - q[0]) / (q[2] - q[0]) * largo, (q[3] - 4194638) / (q[3] - q[1]) * alto
        detto = (
            "giorno limpido" if g["id"] == "limpida" else f"{numero(float(g['vento_ms']))} m/s da {g['da']}"
        )
        giorno = "/".join(str(int(v)) for v in reversed(g["giorno"].split("-")))
        pezzi.append(
            f'<g transform="translate({x:.1f},{y + 26:.1f})"><text x="0" y="-14" font-size="9.5" style="fill:{INCHIOSTRO};font-weight:700">{g["voce"]}</text><text x="0" y="-4" font-size="8">{giorno}, {detto}</text>{incorpora(np.asarray(base), largo, alto, "JPEG")}<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="none" stroke="#fff" stroke-width="1.6"/></g>'
        )
    return f'<svg viewBox="0 0 521 {2 * alto + 68:.1f}" role="img" style="width:86%;margin:0 auto">{"".join(pezzi)}</svg>'


def vento():
    e = leggi("metodi/vento.json")
    return dict(e=e, immagini=sei_giorni(e["giorni"]))


# -------------------- LE SPECIE --------------------


def due_griglie():
    celle = in_metri("specie_celle.geojson")
    toni = ((50, "#0c4f4a"), (20, "#2b8f7a"), (5, "#7fcf9b"), (1, "#d9f2c4"), (0, "#ffffff"))
    pezzi = []
    for k, (campo, titolo) in enumerate((("sommerse", "Specie sommerse"), ("uccelli", "Uccelli acquatici"))):
        c = Cartina(*LAGUNA, 170, 20)
        for forma, n in zip(celle.geometry, celle[campo]):
            colore = next(t for soglia, t in toni if n >= soglia)
            for p in getattr(forma, "geoms", [forma]):
                c.pezzi.append(
                    f'<path d="{c.tratto(p.exterior.coords)}Z" fill="{colore}" stroke="#7d9793" stroke-width=".4"/>'
                )
        pezzi.append(
            f'<text x="{k * 184}" y="10" font-size="9.5" style="fill:{INCHIOSTRO};font-weight:700">{titolo}</text>{c.gruppo(k * 184, 16)}'
        )
    voci = "".join(
        f'<rect x="0" y="{i * 16}" width="12" height="11" fill="{t}" stroke="#7d9793" stroke-width=".5"/><text x="18" y="{i * 16 + 9}" font-size="9">{"nessuna" if s == 0 else f"da {s}"}</text>'
        for i, (s, t) in enumerate(toni)
    )
    return f'<svg viewBox="0 0 450 {c.alto + 18:.1f}" role="img" style="width:86%;margin:0 auto">{"".join(pezzi)}<g transform="translate(372,24)">{voci}</g></svg>'


def quanto_si_guarda(e):
    osservazioni, specie_ = e["sforzo"]
    g = Grafico(250, 180, (0, 3), (0, 2), (20, 8, 34, 30))
    for v in (1, 3, 10, 30, 100):
        y = g.py(np.log10(v))
        g.pezzi.append(f'<path d="M{g.px(0):.1f} {y:.1f}H{g.px(3):.1f}" stroke="{RIGA}" stroke-width=".7"/>')
        g.testo(g.sinistra - 5, y + 3, str(v), ancora="end")
    for v in (1, 10, 100, 1000):
        g.testo(g.px(np.log10(v)), g.alto - g.sotto + 13, numero(v, 0), ancora="middle")
    g.testo(g.px(1.5), g.alto - 6, "Osservazioni nel quadrato", ancora="middle")
    g.testo(0, 11, "Specie diverse")
    g.punti(np.log10(osservazioni), np.log10(specie_), ACQUA, 2.4, 0.5)
    primo = "".join(g.pezzi)
    g = Grafico(255, 180, (0.5, 12.5), (0, 300), (20, 6, 34, 30))
    righe(g, (0, 100, 200, 300))
    for k, mese in enumerate(MESI):
        g.testo(g.px(k + 1), g.alto - g.sotto + 13, mese, ancora="middle")
    g.testo(0, 11, "Osservazioni per mese")
    barre(g, e["mesi"]["uccelli"], 0.6, 1, GRIGIO, 0.8)
    barre(g, e["mesi"]["sommerse"], 0.6, 1, ROSSO, 1)
    g.testo(g.px(6.2), g.py(270), "Uccelli acquatici", "fill:#5a6b72;font-weight:700")
    g.testo(g.px(6.2), g.py(240), "Specie sommerse", f"fill:{ROSSO};font-weight:700")
    return f'<svg viewBox="0 0 521 180" role="img">{primo}<g transform="translate(266,0)">{"".join(g.pezzi)}</g></svg>'


def specie():
    e = leggi("metodi/specie.json")
    usati.add("fonti_specie.csv")
    with open(DATI / "fonti_specie.csv", encoding="utf-8") as f:
        fonti = list(csv.DictReader(f))
    return dict(e=e, fonti=fonti, griglie=due_griglie(), sforzo=quanto_si_guarda(e))
