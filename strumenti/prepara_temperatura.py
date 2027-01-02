"""Temperatura superficiale della laguna e del mare vicino dal 2013 a oggi: una serie per settore e per cella da 90 metri.

Metodo:
1. di ogni passaggio Landsat 8 o 9 si tengono i pixel d'acqua senza nubi, ombre e cirri, ad almeno 100 metri dalla riva;
2. i pixel da 30 metri si mediano in celle da 90, vicine alla risoluzione vera del sensore termico (100 metri);
3. in laguna si scartano le singole celle molto piu' fredde del loro solito scarto dal resto dell'acqua: sono bordi di
   nube;
4. un passaggio entra nella serie se si vede almeno il 70% della laguna e la meta' del mare di confronto;
5. si scartano i passaggi in cui mare e laguna sono insieme molto piu' freddi del ciclo medio dell'anno: sono nubi sottili
   che la maschera non ha riconosciuto. Il caldo eccezionale invece resta: nessuna nube scalda la misura;
6. il valore di un settore e' la mediana delle sue celle ad almeno 200 metri dalla riva: piu' vicino, di giorno, la terra
   calda puo' alzare la misura di qualche decimo.

Se un passaggio e' buono lo decidono soltanto la laguna e il mare davanti a Isola Lunga, come all'inizio. Il mare fra Birgi
e Capo Lilibeo e' stato aggiunto con la versione 0.14 attorno a quello che c'era: le celle di prima non sono cambiate. Anche
li' si scartano le celle molto piu' fredde del loro solito scarto, ma dal mare di confronto.

Dalla 0.25 le zone di mare vengono dai dati e arrivano alle Egadi: i loro valori si leggono a parte, dai ritagli larghi, con
zone_mare.py. Il riquadro davanti a Isola Lunga resta soltanto per giudicare i passaggi, ed e' la colonna mare_c della tabella.

Le soglie dei punti 3 e 5 si calcolano una volta e restano ferme in soglie_temperatura.json. Cosi' ogni passaggio si
giudica da solo, e quelli gia' pubblicati non cambiano quando ne arriva uno nuovo. Gli errori trovati a mano si tolgono
scrivendoli in esclusioni_temperatura.csv.

Con la 0.16 si e' chiuso il buco alle due bocche. La linea che divide la laguna dal mare l'abbiamo tirata noi, ma i 100 metri dalla
riva si toglievano anche li'. Le celle che mancavano hanno una soglia loro contro le nubi e non entrano in nessun altro conto:
quelle di prima e le mediane dei settori non sono cambiate.

La costa e' quella di OpenStreetMap; le saline e le isole sono escluse. Prima serve scarica_landsat.py.

    python prepara_temperatura.py             rifa' tutta la serie
    python prepara_temperatura.py --soglie    ricalcola prima le soglie: e' una serie diversa, da dichiarare
    python prepara_temperatura.py --fuori     ricalcola solo quelle del mare aggiunto: la laguna non cambia
    python prepara_temperatura.py --bocche    ricalcola solo quelle delle celle alle due bocche
    python prepara_temperatura.py --settori   rifa' solo le mediane dei settori, dalle celle gia' pubblicate
    python prepara_temperatura.py --mare      rifa' solo quelle delle zone di mare, dai ritagli larghi di tutti i passaggi
    python prepara_temperatura.py --soglie-mare   ricalcola prima le soglie dei quadrati larghi: e' una mappa diversa, da dichiarare

Per aggiungere solo i passaggi nuovi c'e' aggiorna_temperatura.py.

Scrive in dati/temperatura/:
    passaggi.csv            tutti i passaggi, anche quelli scartati, con il motivo
    temperatura_celle.nc    i passaggi usati, cella per cella. Tutto il resto si ricava da qui
    temperatura_settori.csv le mediane dei settori
    temperatura_mare_celle.nc   il mare fino alle Egadi, su quadrati da 270 metri
    serie.json, celle.bin.gz, celle_mare.bin.gz e settori.geojson, per la sezione Analisi del sito
"""

import csv
import gzip
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from affine import Affine
from netCDF4 import Dataset
from rasterio.features import geometry_mask
from shapely.geometry import LineString, box

import raster_web
import zone_mare
from costa import BOCCHE, costa_larga, coste
from scarica_landsat import COLONNE, ELENCO, LAVORO, PASSO, RIGHE, X0, Y1

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
USCITA = DATI / "temperatura"
SOGLIE = QUI / "soglie_temperatura.json"
ESCLUSIONI = QUI / "esclusioni_temperatura.csv"
UTM = 32633
RIVA = 100  # metri: piu' vicino il sensore mescola acqua e terra
SICURA = 200  # metri: da qui in poi il calore della terra non si sente quasi piu', e si calcolano le mediane
CELLA = 90
K = CELLA // PASSO
NX, NY = COLONNE // K, RIGHE // K
PRIMA = (57, 130, 102)  # il pezzo di griglia che c'era gia': comincia alla riga 57, 130 righe per 102 colonne
FASCIA = 3000  # metri dalla costa: oltre, il mare aggiunto non serve
SFUMA = 900  # metri: verso il largo e ai due capi la mappa si dissolve
VUOTO = -32768
TEMP_MIN = 500  # centesimi di grado (5,00 °C): sotto e' una nube non mascherata, mai acqua marina a Marsala
LAGUNA_MINIMA, MARE_MINIMO = 0.7, 0.5
ESTREMO = 3.5  # quante volte lo scarto tipico, sotto il ciclo dell'anno, per dire che sono nubi

# Punta dello Stagnone e Punta Palermo: la barriera di Posidonia fra i due bacini segue questa linea.
BARRIERA = ((12.4466, 37.8436), (12.4648, 37.8413))
DENTRO = ("bocca_nord", "nord", "centro", "soglia", "sud")  # i settori della laguna
SETTORI = {
    "laguna": ("Tutta la laguna", "I due bacini, senza saline"),
    "bocca_nord": ("Bocca Nord", "I bassi fondali dietro la Bocca Nord e San Teodoro"),
    "nord": ("Nord", "Attorno a Santa Maria, a sud dei bassi fondali della Bocca Nord"),
    "centro": ("Centro", "Attorno a Mozia, da Santa Maria alla barriera di Posidonia"),
    "soglia": ("Soglia sud", "Il fondale più alto lungo la Bocca Sud, da Punta dello Stagnone"),
    "sud": ("Bacino sud", "La conca più profonda, dalla barriera a Marsala"),
    **zone_mare.ZONE,
}
FUORI = tuple(zone_mare.ZONE)  # si leggono dai ritagli larghi e non decidono se un passaggio e' buono
DALLE_CELLE = ("laguna", *DENTRO, "mare")  # "mare" e' il riquadro di controllo davanti a Isola Lunga
COLONNE_REGISTRO = [
    "data_utc",
    "satellite",
    "scena",
    "quota_laguna_visibile",
    "quota_mare_visibile",
    "incertezza_k",
    "esito",
    "nota",
]


# -------------------- DOVE --------------------


def specchio():
    """Il mare e la laguna, senza saline."""
    mare, laguna = coste().to_crs(UTM)
    saline = gpd.read_file(DATI / "saline.geojson").to_crs(UTM).geometry.buffer(15).union_all()
    # Tolte le saline restano strisce sottili lungo gli argini: si tiene solo lo specchio d'acqua vero.
    laguna = laguna.difference(saline).buffer(-25).buffer(25)
    return mare, max(getattr(laguna, "geoms", [laguna]), key=lambda g: g.area)


def confini():
    """I settori della laguna, dai dati (ricava_settori.py) e ritagliati qui sulla riva, e il riquadro di mare che fa da controllo."""
    mare, laguna = specchio()
    zone = gpd.read_file(QUI / "settori_laguna.geojson").to_crs(UTM).set_index("id").geometry
    return {
        "laguna": laguna,
        **{nome: laguna.intersection(zone[nome]) for nome in DENTRO},
        "mare": mare.buffer(-300).intersection(box(272500, 4193550, 275500, 4196050)),
    }, mare


def confini_fuori():
    """Il mare attorno alla laguna e la sua fascia lungo la costa, da Birgi a oltre Capo Lilibeo."""
    tutto = gpd.GeoSeries([costa_larga()], crs=3857).to_crs(UTM).iloc[0]
    # Al largo il riquadro di mare finisce con linee dritte: quelle non sono costa, e si lasciano fuori dal conto.
    ovest, sud, est, nord = tutto.bounds
    costa = box(ovest + 3000, sud + 600, est, nord - 600).difference(tutto)
    return tutto, tutto.intersection(costa.buffer(FASCIA))


def a_blocchi(valori, buoni):
    """Media dei pixel buoni in ogni cella da 90 metri: ne servono almeno cinque su nove."""
    forma = (NY, K, NX, K)
    quanti = buoni.reshape(forma).sum((1, 3))
    somma = np.where(buoni, valori, 0).reshape(forma).sum((1, 3))
    return np.where(quanti >= 5, somma / np.maximum(quanti, 1), np.nan)


def griglia():
    """Le celle d'acqua (piene) e, fra queste, quali stanno in laguna, quali in ogni settore e quali si vedono nel sito."""
    forme, mare = confini()
    tutto, fascia = confini_fuori()
    fine, larga = Affine(PASSO, 0, X0, 0, -PASSO, Y1), Affine(CELLA, 0, X0, 0, -CELLA, Y1)
    # Dove la griglia c'era gia' vale la costa di prima, pixel per pixel; attorno quella larga.
    rive = [forme["laguna"].buffer(-RIVA), mare.buffer(-RIVA)]
    acqua = geometry_mask([tutto.buffer(-RIVA).intersection(fascia)], (RIGHE, COLONNE), fine, invert=True)
    riga, righe, colonne = PRIMA
    vecchia = slice(riga * K, (riga + righe) * K), slice(0, colonne * K)
    acqua[vecchia] = geometry_mask(rive, (RIGHE, COLONNE), fine, invert=True)[vecchia]
    vicine = np.zeros(acqua.shape, bool)  # l'incertezza di un passaggio si calcola dove si calcolava prima
    vicine[vecchia] = True
    piene = np.isfinite(a_blocchi(np.zeros(acqua.shape), acqua))
    # Alle due bocche: le celle vuote che diventano d'acqua se laguna e mare si uniscono prima di togliere la riva.
    insieme = forme["laguna"].buffer(5).union(tutto.buffer(5)).buffer(-5 - RIVA)
    intera = geometry_mask([insieme], (RIGHE, COLONNE), fine, invert=True)
    linee = gpd.GeoSeries([LineString(b) for b in BOCCHE], crs=4326).to_crs(UTM).union_all()
    r, c = np.indices(piene.shape)
    vicino = (
        shapely.distance(shapely.points(X0 + CELLA * (c + 0.5), Y1 - CELLA * (r + 0.5)), linee) < 3 * CELLA
    )
    nuove = np.isfinite(a_blocchi(np.zeros(acqua.shape), intera)) & ~piene & vicino
    larghe = np.repeat(np.repeat(nuove, K, 0), K, 1)
    acqua, vicine, piene = np.where(larghe, intera, acqua), vicine & acqua, piene | nuove
    bocche = nuove[piene]
    aggiunte = np.ones(piene.shape, bool)
    aggiunte[riga : riga + righe, :colonne] = False

    def dentro(forma):
        return geometry_mask([forma], piene.shape, larga, invert=True)[piene]

    lontane = forme["laguna"].buffer(-SICURA).union(mare.buffer(-SICURA))
    zone = {nome: dentro(forma.intersection(lontane)) for nome, forma in forme.items()}
    zone["laguna"] = np.any([zone[n] for n in DENTRO], axis=0)
    zone = {nome: dove & ~bocche for nome, dove in zone.items()}
    laguna = dentro(forme["laguna"])
    # Il mare lontano dalla costa resta nel NetCDF ma nel sito non si disegna: sfuma verso il bordo della fascia.
    r, c = np.nonzero(piene)
    centri = shapely.points(X0 + CELLA * (c + 0.5), Y1 - CELLA * (r + 0.5))
    margine = np.where(laguna, np.inf, shapely.distance(centri, tutto.difference(fascia)))
    alto_basso = np.minimum(r, NY - 1 - r) * CELLA
    sfuma = np.clip(np.minimum(margine, np.where(laguna, np.inf, alto_basso)) / SFUMA, 0, 1)
    return SimpleNamespace(
        forme=forme,
        acqua=acqua,
        vicine=vicine,
        piene=piene,
        laguna=laguna & ~bocche,  # le celle che giudicano un passaggio
        in_laguna=laguna,  # tutte, anche quelle delle bocche
        bocche=bocche,
        aggiunte=aggiunte[piene] & ~bocche,
        zone=zone,
        sfuma=sfuma,
        mostra=laguna | (sfuma > 0),
    )


# -------------------- UN PASSAGGIO --------------------


def leggi(file, g):
    """Un passaggio sulle celle d'acqua, in centesimi di grado: numeri interi, uguali a quelli scritti nel NetCDF."""
    d = np.load(file)
    gradi = d["temperatura"] * 0.00341802 + 149 - 273.15
    buoni = g.acqua & (d["temperatura"] > 0) & ((d["maschera"] & 63) == 0)
    incertezza = d["incertezza"][buoni & g.vicine & (d["incertezza"] > 0)]
    riga = {
        "data_utc": pd.Timestamp(str(d["quando"])).tz_localize(None).round("s"),
        "satellite": int(d["satellite"]),
        "scena": file.stem.removesuffix("_02_T1"),
        "incertezza_k": float(np.median(incertezza)) / 100 if len(incertezza) else np.nan,
    }
    return riga, np.round(a_blocchi(gradi, buoni)[g.piene] * 100)


def mediana(valori):
    return float(np.nanmedian(valori)) if np.isfinite(valori).any() else np.nan


def onde(quando):
    """Il giorno dell'anno in due armoniche: una descrive l'estate e l'inverno, l'altra quanto sono asimmetrici."""
    w = 2 * np.pi * np.array([q.dayofyear for q in quando]) / 365.25
    return np.c_[np.ones(len(w)), np.cos(w), np.sin(w), np.cos(2 * w), np.sin(2 * w)]


def giudica(riga, valori, g, soglie):
    """Toglie i bordi di nube e scrive nella riga se il passaggio entra nella serie. Conta solo questo passaggio."""
    valori = np.where(valori < TEMP_MIN, np.nan, valori)
    laguna = valori[g.laguna]
    fredde = laguna - mediana(laguna) < soglie["celle"]
    valori[g.laguna] = np.where(fredde, np.nan, laguna)
    laguna, mare = valori[g.zone["laguna"]], valori[g.zone["mare"]]
    if "fuori" in soglie:
        aggiunte = valori[g.aggiunte]
        valori[g.aggiunte] = np.where(aggiunte - mediana(mare) < soglie["fuori"], np.nan, aggiunte)
    if "bocche" in soglie:
        nuove = valori[g.bocche]
        valori[g.bocche] = np.where(nuove - mediana(laguna) < soglie["bocche"], np.nan, nuove)
    riga["quota_laguna_visibile"] = np.isfinite(laguna).mean()
    riga["quota_mare_visibile"] = np.isfinite(mare).mean()

    def fredda(nome, dentro):
        ciclo = soglie["cicli"][nome]
        atteso = (onde([riga["data_utc"]]) @ ciclo["coefficienti"])[0]
        return mediana(dentro) / 100 < atteso - ESTREMO * ciclo["scarto_tipico"]

    if riga["quota_laguna_visibile"] < LAGUNA_MINIMA:
        riga["esito"] = "laguna coperta"
    elif riga["quota_mare_visibile"] < MARE_MINIMO:
        riga["esito"] = "mare coperto"
    elif fredda("laguna", laguna) and fredda("mare", mare):
        riga["esito"] = "nubi sottili"
    else:
        riga["esito"] = "usato"
    return riga, valori


def illeggibile(scena, quando, satellite):
    """Un passaggio che nell'archivio c'e', ma con un file rotto."""
    quando = pd.Timestamp(quando).tz_localize(None).round("s")
    return {
        "data_utc": quando,
        "satellite": int(satellite),
        "scena": scena.removesuffix("_02_T1"),
        "esito": "illeggibile",
    }


# -------------------- LE SOGLIE --------------------


def calcola_soglie(letti, g):
    """Lo scarto abituale di ogni cella dal resto della laguna e il ciclo medio dell'anno, da tutti i passaggi."""
    laguna = np.stack([valori[g.laguna] for _, valori in letti])
    scarto = laguna - np.array([[mediana(v)] for v in laguna])
    solito = np.array([mediana(c) for c in scarto.T])
    ampiezza = np.array([1.4826 * mediana(np.abs(c)) for c in (scarto - solito).T])
    celle = np.round(solito - np.maximum(180, 5 * ampiezza)).astype(int)

    # Per il ciclo dell'anno valgono solo i passaggi con laguna e mare in vista.
    senza = {
        "celle": celle,
        "cicli": {n: {"coefficienti": [0] * 5, "scarto_tipico": 1e3} for n in ("laguna", "mare")},
    }
    puliti = [giudica(dict(riga), valori.copy(), g, senza) for riga, valori in letti]
    puliti = [(riga["data_utc"], valori) for riga, valori in puliti if riga["esito"] == "usato"]
    base, cicli = onde([quando for quando, _ in puliti]), {}
    for nome in ("laguna", "mare"):
        gradi = np.array([mediana(valori[g.zone[nome]]) for _, valori in puliti]) / 100
        c, *_ = np.linalg.lstsq(base, gradi, rcond=None)
        resto = np.abs(gradi - base @ c)
        cicli[nome] = {
            "coefficienti": [round(float(v), 4) for v in c],
            "scarto_tipico": round(1.4826 * float(np.median(resto)), 4),
        }
    quando = [riga["data_utc"] for riga, _ in letti]
    contenuto = {
        "nota": "Soglie contro le nubi, calcolate da prepara_temperatura.py --soglie. Gradi per i cicli, centesimi per le celle.",
        "dal": f"{min(quando):%Y-%m-%d}",
        "al": f"{max(quando):%Y-%m-%d}",
        "passaggi": len(letti),
        "cicli": cicli,
        "posti": np.flatnonzero(g.piene)[g.laguna].tolist(),
        "celle": celle.tolist(),
    }
    SOGLIE.write_text(json.dumps(contenuto, separators=(",", ":")), encoding="utf-8")
    print("soglie nuove da", len(letti), "passaggi:", cicli)


def calcola_soglie_fuori(letti, g):
    """Lo stesso per il mare aggiunto: di quanto ogni cella si scosta di solito dal mare davanti a Isola Lunga."""
    soglie = leggi_soglie(g)
    soglie.pop("fuori", None)
    puliti = [giudica(dict(riga), valori.copy(), g, soglie) for riga, valori in letti]
    puliti = [valori for riga, valori in puliti if riga["esito"] == "usato"]
    scarto = np.stack([valori[g.aggiunte] - mediana(valori[g.zone["mare"]]) for valori in puliti])
    solito = np.array([mediana(c) for c in scarto.T])
    ampiezza = np.array([1.4826 * mediana(np.abs(c)) for c in (scarto - solito).T])
    contenuto = json.loads(SOGLIE.read_text(encoding="utf-8"))
    contenuto["fuori_posti"] = np.flatnonzero(g.piene)[g.aggiunte].tolist()
    contenuto["fuori"] = np.maximum(np.round(solito - np.maximum(180, 5 * ampiezza)).astype(int), -600).tolist()
    SOGLIE.write_text(json.dumps(contenuto, separators=(",", ":")), encoding="utf-8")
    print("soglie del mare aggiunto da", len(puliti), "passaggi")


def calcola_soglie_bocche(letti, g):
    """Lo stesso per le celle alle due bocche, rispetto al resto della laguna."""
    soglie = leggi_soglie(g, controlla_bocche=False)
    soglie.pop("bocche", None)
    puliti = [giudica(dict(riga), valori.copy(), g, soglie) for riga, valori in letti]
    puliti = [valori for riga, valori in puliti if riga["esito"] == "usato"]
    scarto = np.stack([valori[g.bocche] - mediana(valori[g.zone["laguna"]]) for valori in puliti])
    solito = np.array([mediana(c) for c in scarto.T])
    ampiezza = np.array([1.4826 * mediana(np.abs(c)) for c in (scarto - solito).T])
    contenuto = json.loads(SOGLIE.read_text(encoding="utf-8"))
    contenuto["bocche_posti"] = np.flatnonzero(g.piene)[g.bocche].tolist()
    contenuto["bocche"] = np.round(solito - np.maximum(180, 5 * ampiezza)).astype(int).tolist()
    SOGLIE.write_text(json.dumps(contenuto, separators=(",", ":")), encoding="utf-8")
    print("soglie di", int(g.bocche.sum()), "celle alle bocche da", len(puliti), "passaggi")


def leggi_soglie(g, controlla_bocche=True):
    soglie = json.loads(SOGLIE.read_text(encoding="utf-8"))
    if soglie["posti"] != np.flatnonzero(g.piene)[g.laguna].tolist():
        raise SystemExit("La costa o le saline sono cambiate: le soglie vanno ricalcolate con --soglie")
    if "fuori" in soglie:
        if soglie["fuori_posti"] != np.flatnonzero(g.piene)[g.aggiunte].tolist():
            raise SystemExit("Il mare aggiunto e' cambiato: le sue soglie vanno ricalcolate con --fuori")
        soglie["fuori"] = np.array(soglie["fuori"])
    if "bocche" in soglie:
        if controlla_bocche and soglie["bocche_posti"] != np.flatnonzero(g.piene)[g.bocche].tolist():
            raise SystemExit(
                "Le celle alle bocche sono cambiate: le loro soglie vanno ricalcolate con --bocche"
            )
        soglie["bocche"] = np.array(soglie["bocche"])
    return soglie | {"celle": np.array(soglie["celle"])}


# -------------------- LA SERIE --------------------


def pubblicata(g):
    """La serie com'e' adesso: il registro dei passaggi e le celle di quelli usati, rilette dal NetCDF."""
    registro = pd.read_csv(USCITA / "passaggi.csv", parse_dates=["data_utc"])
    with Dataset(USCITA / "temperatura_celle.nc") as d:
        d.set_auto_maskandscale(False)
        cubo = d["temperatura"][:][:, g.piene]
    usate = registro.scena[registro.esito == "usato"]
    assert len(usate) == len(cubo), "passaggi.csv e temperatura_celle.nc non coincidono"
    tabella = pd.read_csv(USCITA / "temperatura_settori.csv").set_index("scena")
    if (USCITA / "temperatura_mare_celle.nc").exists():
        quadrati = zone_mare.leggi_quadrati(USCITA / "temperatura_mare_celle.nc")
        assert len(quadrati) == len(
            tabella
        ), "temperatura_settori.csv e temperatura_mare_celle.nc non coincidono"
        mare = {
            scena: {n: r[f"{n}_c"] for n in FUORI} | {"quadrati": q}
            for (scena, r), q in zip(tabella.iterrows(), quadrati)
        }
    else:
        mare = {}
    return registro, dict(zip(usate, np.where(cubo == VUOTO, np.nan, cubo))), mare


def leggi_mare(scene):
    """Le zone di mare dai ritagli larghi, passaggio per passaggio."""
    zone_mare.zone()
    file = [zone_mare.MAPPE / f"{scena}_02_T1.npz" for scena in scene]
    if (
        len(file) < 10
    ):  # i pochi della settimana: dopo aver usato la rete, su Windows aprire altri thread a volte blocca GDAL
        return {scena: zone_mare.passaggio(f) for scena, f in zip(scene, file)}
    with ThreadPoolExecutor(6) as gruppo:
        return dict(zip(scene, gruppo.map(zone_mare.passaggio, file)))


def escludi(registro, celle, mare, g):
    """Toglie i valori che un controllo a mano ha trovato sbagliati: tutto il passaggio oppure solo il mare."""
    with open(ESCLUSIONI, encoding="utf-8") as f:
        for riga in csv.DictReader(f):
            dove = registro.scena == riga["scena"]
            if not dove.any():
                continue
            registro.loc[dove, "nota"] = riga["motivo"]
            if riga["che_cosa"] == "passaggio":
                registro.loc[dove, "esito"] = "escluso a mano"
                celle.pop(riga["scena"], None)
            elif riga["che_cosa"] == "mare":
                if riga["scena"] in celle:
                    celle[riga["scena"]] = np.where(g.in_laguna, celle[riga["scena"]], np.nan)
                    vuoti = np.full(zone_mare.quadrati().sum(), np.nan)
                    mare[riga["scena"]] = dict.fromkeys(FUORI, np.nan) | {"quadrati": vuoti}
            else:
                raise SystemExit(f"{ESCLUSIONI.name}: si puo' togliere solo 'passaggio' o 'mare'")


def mediane(cubo, g):
    """La mediana di ogni settore in ogni passaggio, in gradi. Vuota se si vede meno della meta' del settore."""
    uscita = {}
    for nome, dove in g.zone.items():
        dentro = cubo[:, dove]
        visto = np.isfinite(dentro).mean(1) >= 0.5
        uscita[nome] = [round(mediana(v) / 100, 2) if si else None for v, si in zip(dentro, visto)]
    return uscita


def scrivi_tabella(tabella, nome):
    tabella.round(2).to_csv(
        USCITA / nome, index=False, encoding="utf-8", date_format="%Y-%m-%dT%H:%M:%S", lineterminator="\n"
    )


def decimi(cubo):
    return np.where(np.isfinite(cubo), np.round(cubo / 10), VUOTO).astype("<i2")


def scrivi_celle(cubo):
    """Per il sito, solo le celle che si vedono: decimi di grado, un passaggio dopo l'altro. Compressi pesano la meta' che
    cella per cella."""
    with open(USCITA / "celle.bin.gz", "wb") as f:
        with gzip.GzipFile(filename="", fileobj=f, mode="wb", compresslevel=9, mtime=0) as z:
            z.write(decimi(cubo).tobytes())


def scrivi_netcdf(usati, cubo, g):
    """Un blocco compresso per passaggio: aggiungerne uno non cambia gli altri."""
    with Dataset(USCITA / "temperatura_celle.nc", "w") as d:
        d.setncatts(
            {
                "Conventions": "CF-1.8",
                "title": "Temperatura superficiale dello Stagnone di Marsala, Landsat 8 e 9",
                "institution": "Open Stagnone",
                "source": "Landsat Collection 2 livello 2, traccia 190/034, U.S. Geological Survey",
                "license": "CC BY 4.0",
                "references": "https://open-stagnone.github.io",
                "comment": "Celle da 90 metri a oltre 100 metri dalla riva. "
                "Temperatura della pelle dell'acqua, ore 11:45 circa.",
            }
        )
        for nome, quanti in (("time", None), ("y", NY), ("x", NX)):
            d.createDimension(nome, quanti)

        def variabile(nome, tipo, dimensioni, valori, attributi, **altro):
            v = d.createVariable(nome, tipo, dimensioni, **altro)
            v.set_auto_maskandscale(False)
            v.setncatts(attributi)
            v[...] = valori

        secondi = ((usati.data_utc - pd.Timestamp("2013-01-01")) // pd.Timedelta("1s")).to_numpy("i4")
        tempo = {"standard_name": "time", "units": "seconds since 2013-01-01", "calendar": "standard"}
        variabile("time", "i4", ("time",), secondi, tempo)
        nord, est = Y1 - CELLA * (np.arange(NY) + 0.5), X0 + CELLA * (np.arange(NX) + 0.5)
        variabile("y", "f8", ("y",), nord, {"standard_name": "projection_y_coordinate", "units": "m"})
        variabile("x", "f8", ("x",), est, {"standard_name": "projection_x_coordinate", "units": "m"})
        pieno = np.full((len(cubo), NY, NX), VUOTO, "i2")
        pieno[:, g.piene] = np.where(np.isfinite(cubo), cubo, VUOTO)
        variabile(
            "temperatura",
            "i2",
            ("time", "y", "x"),
            pieno,
            {
                "long_name": "Temperatura superficiale dell'acqua",
                "standard_name": "sea_surface_skin_temperature",
                "units": "degree_Celsius",
                "grid_mapping": "crs",
                "scale_factor": 0.01,
            },
            zlib=True,
            complevel=9,
            chunksizes=(1, NY, NX),
            fill_value=VUOTO,
        )
        incertezza = {"long_name": "Incertezza mediana dichiarata dal prodotto (ST_QA)", "units": "K"}
        variabile("incertezza", "f4", ("time",), usati.incertezza_k.round(2).to_numpy("f4"), incertezza)
        satellite = {"long_name": "Landsat 8 oppure 9", "units": "1"}
        variabile("satellite", "i1", ("time",), usati.satellite.to_numpy("i1"), satellite)
        proiezione = {
            "grid_mapping_name": "transverse_mercator",
            "epsg_code": "EPSG:32633",
            "semi_major_axis": 6378137.0,
            "inverse_flattening": 298.257223563,
            "latitude_of_projection_origin": 0.0,
            "longitude_of_central_meridian": 15.0,
            "false_easting": 500000.0,
            "false_northing": 0.0,
            "scale_factor_at_central_meridian": 0.9996,
        }
        variabile("crs", "i4", (), 0, proiezione)


def pubblica(registro, celle, mare, g):
    """Scrive tutti i file che dipendono dai passaggi. celle e mare: i valori di ogni passaggio usato, per nome."""
    USCITA.mkdir(exist_ok=True)
    registro = registro.reindex(columns=COLONNE_REGISTRO).sort_values(
        ["data_utc", "scena"], ignore_index=True
    )
    registro["nota"] = registro.nota.astype(object)
    escludi(registro, celle, mare, g)
    usati = registro[registro.esito == "usato"].reset_index(drop=True)
    cubo = np.stack([celle[scena] for scena in usati.scena])
    valori = mediane(cubo, g)
    for n in FUORI:
        valori[n] = [None if np.isnan(mare[scena][n]) else mare[scena][n] for scena in usati.scena]

    scrivi_tabella(registro, "passaggi.csv")
    settori = usati[["data_utc", "satellite", "scena", "quota_laguna_visibile", "incertezza_k"]]
    scrivi_tabella(
        settori.assign(**{f"{n}_c": valori[n] for n in (*DALLE_CELLE, *FUORI)}), "temperatura_settori.csv"
    )
    scrivi_netcdf(usati, cubo, g)
    scrivi_celle(cubo[:, g.mostra])
    quadrati = np.stack([mare[scena]["quadrati"] for scena in usati.scena])
    zone_mare.scrivi_quadrati(USCITA, "celle_mare", quadrati)
    zone_mare.scrivi_netcdf(
        USCITA / "temperatura_mare_celle.nc",
        usati,
        quadrati,
        "2013-01-01",
        "Temperatura superficiale del mare da Marsala alle Egadi, Landsat 8 e 9",
        "Quadrati da 270 metri a oltre 100 metri dalla riva. Temperatura della pelle dell'acqua, ore 11:45 circa.",
    )
    contenuto = {
        "ultimo": f"{usati.data_utc.max():%Y-%m-%d}",
        "controllato": date.today().isoformat(),
        "coperti": int((registro.data_utc > usati.data_utc.max()).sum()),
        "griglia": {
            "nx": NX,
            "ny": NY,
            "lato": CELLA,
            **raster_web.polinomi(X0, Y1, CELLA, NX, NY),
            "celle": np.flatnonzero(g.piene)[g.mostra].tolist(),
            # L per le celle di laguna. Per il mare quanto si vede, da 0 a 9: verso il largo e ai due capi la mappa sfuma.
            "forza": "".join(
                "L" if dentro else str(v)
                for dentro, v in zip(g.in_laguna[g.mostra], np.round(g.sfuma[g.mostra] * 9).astype(int))
            ),
        },
        # "fitta": a quante celle da 90 metri dall'angolo del mare largo comincia la griglia di sopra.
        "griglia_mare": zone_mare.griglia()
        | {"fitta": [round((X0 - zone_mare.OVEST) / CELLA, 4), round((zone_mare.NORD - Y1) / CELLA, 4)]},
        "settori": [
            {"id": n, "nome": nome, "dove": dove, "celle": int((g.zone | zone_mare.zone())[n].sum())}
            for n, (nome, dove) in SETTORI.items()
        ],
        "quando": usati.data_utc.dt.strftime("%Y-%m-%d").tolist(),
        "satellite": usati.satellite.tolist(),
        "valori": {n: valori[n] for n in SETTORI},
    }
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    (USCITA / "serie.json").write_text(testo, encoding="utf-8")
    print(f"passaggi {len(registro)}, usati {len(usati)}, dal {usati.data_utc.min():%d/%m/%Y}", end=" ")
    print(f"al {usati.data_utc.max():%d/%m/%Y}; {registro.esito.value_counts().to_dict()}")


def disegna_settori(g):
    """I confini per la mappa. Il nome di un settore va nel punto piu' lontano dai suoi bordi."""
    fuori = gpd.read_file(zone_mare.FORME).to_crs(UTM).set_index("id").geometry
    forme = [g.forme[n] if n in g.forme else fuori[n] for n in SETTORI]
    centri = shapely.get_point(shapely.maximum_inscribed_circle(forme, 20), 0)
    nomi = gpd.GeoSeries(centri, crs=UTM).to_crs(4326)
    mappa = gpd.GeoDataFrame(
        {
            "id": list(SETTORI),
            "nome": [nome for nome, _ in SETTORI.values()],
            "ettari": [round(f.area / 1e4) for f in forme],
            "lon": [round(p.x, 5) for p in nomi],
            "lat": [round(p.y, 5) for p in nomi],
        },
        geometry=[f.simplify(4) for f in forme],
        crs=UTM,
    ).to_crs(4326)
    mappa.geometry = mappa.geometry.set_precision(1e-6)
    (USCITA / "settori.geojson").unlink(missing_ok=True)
    mappa.to_file(USCITA / "settori.geojson", driver="GeoJSON")


def main():
    g = griglia()
    if {"--settori", "--mare", "--soglie-mare"} & set(sys.argv):
        if "--settori" not in sys.argv:  # il mare si rilegge tutto: quello pubblicato non serve
            (USCITA / "temperatura_mare_celle.nc").unlink(missing_ok=True)
        registro, celle, mare = pubblicata(g)
        if "--soglie-mare" in sys.argv:
            zone_mare.calcola_soglie([zone_mare.MAPPE / f"{scena}_02_T1.npz" for scena in celle])
        pubblica(registro, celle, mare or leggi_mare(list(celle)), g)
        return disegna_settori(g)
    file = sorted(LAVORO.glob("L*.npz"))
    if not file:
        raise SystemExit("Nessun ritaglio: lancia prima scarica_landsat.py")
    with ThreadPoolExecutor(6) as gruppo:
        letti = list(gruppo.map(lambda f: leggi(f, g), file))
    if "--soglie" in sys.argv:
        calcola_soglie(letti, g)
    if "--soglie" in sys.argv or "--fuori" in sys.argv:
        calcola_soglie_fuori(letti, g)
    if "--soglie" in sys.argv or "--bocche" in sys.argv:
        calcola_soglie_bocche(letti, g)
    soglie = leggi_soglie(g)
    letti = [giudica(riga, valori, g, soglie) for riga, valori in letti]
    presenti = {f.stem for f in file}
    rotti = [
        illeggibile(scena, *dati)
        for scena, dati in json.loads(ELENCO.read_text(encoding="utf-8")).items()
        if scena not in presenti
    ]
    registro = pd.DataFrame([riga for riga, _ in letti] + rotti)
    celle = {r["scena"]: v for r, v in letti if r["esito"] == "usato"}
    pubblica(registro, celle, leggi_mare(list(celle)), g)
    disegna_settori(g)
    for f in sorted(USCITA.iterdir()):
        print(f"{f.name}: {f.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
