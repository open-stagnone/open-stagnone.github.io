"""Punta d'Alga dal 1984: dove sta la riva ogni estate, dalle immagini di scarica_riva.py.

Punta d'Alga e' la lingua di sabbia che chiude la laguna a sud. Metodo:
1. si scartano i giorni con nubi sulla zona o con il mare che brilla; dagli altri si toglie la luce riflessa dalla superficie,
   misurata nell'infrarosso vicino al largo;
2. di ogni estate si prende la mediana, punto per punto: da Landsat fino al 2015, da Sentinel-2 dal 2016;
3. la riva e' dove l'infrarosso vicino passa una soglia: l'acqua lo assorbe, la sabbia lo riflette. La soglia di Sentinel-2
   e' quella che ritrova la riva tracciata sulla foto aerea del 3 luglio 2019; quella di Landsat e' quella che da' la stessa
   riva di Sentinel-2 nelle estati in cui ci sono tutti e due;
4. lo spostamento si misura sulla riva verso il mare, la piu' netta, in sette tagli da ovest a est; si prende la mediana.

Il controllo viene dalle linee di costa che ISPRA e Regione Siciliana hanno tracciato a mano sulle foto aeree. La Bocca Nord
si misura con lo stesso metodo: e' il confronto con una bocca che non si muove. Un altro controllo sono le misure fatte a parte
su immagini a 2 metri: hanno licenza commerciale, quindi nel sito ci sono solo i numeri, in dati/riva/controllo_2m.csv.

Scrive in dati/riva/:
    punta_alga.geojson   la riva di ogni estate
    punta_alga.csv       spostamento e larghezza di ogni estate
    riva.json            gli stessi numeri e i controlli, per la sezione Analisi
    estati.webp          le immagini delle estati, una accanto all'altra
"""

import csv
import json
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import contourpy
import geopandas as gpd
import numpy as np
import rasterio as rio
import shapely
from affine import Affine
from PIL import Image
from rasterio.warp import Resampling, reproject
from scipy.ndimage import distance_transform_edt, gaussian_filter, label, map_coordinates, spline_filter
from scipy.spatial import cKDTree

from raster_web import angoli
from scarica_riva import CARTE, LAVORO, LUOGHI

warnings.filterwarnings("ignore", "All-NaN|Mean of empty")
DATI = Path(__file__).resolve().parents[1] / "dati"
CELLA = 10  # metri
# Ovest, sud, est, nord della griglia di lavoro in UTM 33N: poco piu' stretta dei ritagli scaricati.
GRIGLIE = {"punta": (273900, 4187700, 276000, 4189700), "nord": (275500, 4197600, 277400, 4199600)}
LARGO = {"punta": (273900, 4188600, 274400, 4189700), "nord": (275500, 4199000, 275900, 4199600)}
BANDE = ("blu", "verde", "rosso", "nir")
SOGLIA = {"landsat": 0.15, "sentinel": 0.12}  # riflettanza nell'infrarosso vicino
NUBI, BRILLIO = 0.12, 0.09  # quota di nubi nel ritaglio e riflettanza del mare: oltre, il giorno si scarta
SENTINEL = 2016  # prima estate misurata con Sentinel-2
TAGLI = np.arange(4188600, 4188901, 50)  # coordinata nord dei tagli attraverso la lingua
FRA = (274500, 275420)  # da ovest a est, dove si cerca la lingua
CORRIDOIO = shapely.Polygon(  # la lingua e la spiaggia da cui parte, senza il porticciolo e la citta'
    [
        (274050, 4187700),
        (274330, 4187760),
        (274560, 4188010),
        (274760, 4188130),
        (275060, 4188330),
        (275420, 4188560),
        (275420, 4189350),
        (274500, 4189350),
        (273950, 4187900),
    ]
)
INTERA = 4  # tagli in cui deve emergere, su sette, per dire che la lingua c'e'
COLONNE = 7  # fotogrammi per riga nell'immagine delle estati


def centri(luogo):
    ovest, sud, est, nord = GRIGLIE[luogo]
    return np.meshgrid(np.arange(ovest + 5, est, CELLA), np.arange(nord - 5, sud, -CELLA))


def riporta(banda, luogo, famiglia, ordine):
    """Dalla griglia propria del satellite a quella comune da 10 metri."""
    passo = 30 if famiglia == "landsat" else 10
    ovest, _, _, nord = LUOGHI[luogo]
    if famiglia == "sentinel":
        ovest, nord = ovest // 10 * 10, -(-nord // 10) * 10
    x, y = centri(luogo)
    pesi = spline_filter(banda, 3) if ordine == 3 else banda
    posto = [(nord - y) / passo - 0.5, (x - ovest) / passo - 0.5]
    return map_coordinates(pesi, posto, order=ordine, mode="nearest", prefilter=False)


def leggi(file, luogo):
    """Un giorno: quattro bande in riflettanza, senza il riflesso del mare. Vuoto se ci sono nubi o se il mare brilla."""
    z, famiglia = np.load(file), file.stem.split("_")[1]
    maschera = z[f"{luogo}_maschera"]
    if famiglia == "landsat":
        bande = np.stack([z[f"{luogo}_{b}"] * 2.75e-5 - 0.2 for b in BANDE]).astype("f4")
        vuoto, nubi = (maschera & 1) > 0, (maschera & 0b11010) > 0
    else:
        bande = np.stack([(z[f"{luogo}_{b}"].astype("f4") - int(z["zero"])) / 1e4 for b in BANDE])
        vuoto, nubi = z[f"{luogo}_nir"] == 0, np.isin(maschera, (3, 8, 9, 10))
    if vuoto.mean() > 0.6 or nubi.mean() > NUBI:
        return None
    if vuoto.any():  # le strisce vuote di Landsat 7: si riempiono per interpolare, poi si tolgono
        vicino = distance_transform_edt(vuoto, return_distances=False, return_indices=True)
        bande = bande[:, vicino[0], vicino[1]]
    ordine = 3 if famiglia == "landsat" else 1
    bande = np.stack([riporta(b, luogo, famiglia, ordine) for b in bande]).astype("f4")
    bande[:, riporta(vuoto.astype("f4"), luogo, famiglia, 1) > 0.05] = np.nan
    x, y = centri(luogo)
    ovest, sud, est, nord = LARGO[luogo]
    riflesso = np.nanmedian(bande[3][(x > ovest) & (x < est) & (y > sud) & (y < nord)])
    return None if riflesso > BRILLIO else bande - max(riflesso - 0.005, 0)


def estati(luogo):
    """La mediana di ogni estate per famiglia di satelliti, con i nomi dei satelliti e il numero di immagini."""
    file = sorted(LAVORO.glob("*_*_*.npz"))
    with ThreadPoolExecutor(6) as gruppo:
        giorni = list(gruppo.map(lambda f: leggi(f, luogo), file))
    insiemi = {}
    for f, bande in zip(file, giorni):
        if bande is not None:
            giorno, famiglia, sigla = f.stem.split("_")
            insiemi.setdefault((famiglia, int(giorno[:4])), []).append((sigla, bande))
    nomi = {"landsat": "Landsat {}", "sentinel": "Sentinel-2"}
    return {
        chiave: {
            "bande": np.nanmedian([b for _, b in suoi], axis=0).astype("f4"),
            "satelliti": sorted({nomi[chiave[0]].format(sigla) for sigla, _ in suoi}),
            "immagini": len(suoi),
        }
        for chiave, suoi in insiemi.items()
        if len(suoi) >= 2
    }


def attraversa(infrarosso, soglia):
    """Riva ovest e riva est del tratto emerso piu' a ovest, a ogni taglio. Vuoto dove la lingua non emerge."""
    ovest, _, est, nord = GRIGLIE["punta"]
    x = np.arange(ovest + 5, est, CELLA)
    dentro = (x > FRA[0]) & (x < FRA[1])
    x, rive = x[dentro], []
    for quota in TAGLI:
        riga = (nord - quota) / CELLA - 0.5
        sopra, peso = int(riga), riga % 1
        v = (infrarosso[sopra] * (1 - peso) + infrarosso[sopra + 1] * peso)[dentro]
        cambi = np.diff((v > soglia).astype(int))

        def dove(k):
            return x[k] + CELLA * (soglia - v[k]) / (v[k + 1] - v[k])

        inizi, fini = np.flatnonzero(cambi == 1), np.flatnonzero(cambi == -1)
        tratti = [(dove(i), dove(fini[fini > i][0])) for i in inizi if (fini > i).any()]
        tratti = [t for t in tratti if t[1] - t[0] >= CELLA]
        rive.append(tratti[0] if tratti else (np.nan, np.nan))
    return np.array(rive)


def linee(bande, soglia, luogo):
    x, y = centri(luogo)
    contorni = contourpy.contour_generator(x[0], y[:, 0], np.nan_to_num(bande[3])).lines(soglia)
    return [shapely.LineString(c) for c in contorni if len(c) > 3]


def punta_nord(bande, soglia):
    """Fin dove arriva a nord la sabbia emersa, senza interruzioni a partire dalla terraferma."""
    x, y = centri("punta")
    dentro = shapely.contains_xy(CORRIDOIO, x, y)
    pezzi, _ = label((np.nan_to_num(bande[3]) > soglia) & dentro, np.ones((3, 3)))
    radice = pezzi[dentro & (y < 4188250)]
    return float(y[np.isin(pezzi, np.unique(radice[radice > 0]))].max())


def sulle_carte():
    """Gli stessi tagli sulle linee di costa tracciate a mano sulle foto aeree."""
    esito = {}
    for nome in CARTE:
        g = gpd.GeoDataFrame.from_features(
            json.loads((LAVORO / f"{nome}.json").read_text("utf-8"))["features"]
        )
        g = g.set_crs(4326).to_crs(32633)
        tutte = shapely.union_all(g[g.intersects(CORRIDOIO)].geometry.values)
        rive = []
        for quota in TAGLI:
            incroci = tutte.intersection(shapely.LineString([(FRA[0], quota), (FRA[1], quota)]))
            punti = sorted(shapely.get_coordinates(incroci)[:, 0])
            rive.append((punti[0], punti[-1]) if len(punti) > 1 else (np.nan, np.nan))
        esito[nome] = np.array(rive)
    return esito


def bocca_nord(raccolta):
    """La distanza fra le due rive della Bocca Nord, estate per estate."""
    larghezze = {}
    for (famiglia, anno), estate in raccolta.items():
        punti = np.concatenate([np.array(r.coords) for r in linee(estate["bande"], SOGLIA[famiglia], "nord")])
        x, y = punti.T
        isola = punti[(x > 276000) & (x < 276420) & (y > 4198150) & (y < 4198600)]
        terraferma = punti[(x > 276500) & (x < 276900) & (y > 4198350) & (y < 4198900)]
        larghezze[famiglia, anno] = cKDTree(isola).query(terraferma)[0].min()
    return larghezze


def velocita(anni, metri, prove=2000):
    """Metri all'anno e intervallo al 95%, ricampionando le estati."""
    caso, anni, metri = np.random.default_rng(0), np.array(anni), np.array(metri)
    scelte = (caso.integers(0, len(anni), len(anni)) for _ in range(prove))
    pendenze = [np.polyfit(anni[k], metri[k], 1)[0] for k in scelte if len(set(k)) > 2]
    basso, alto = np.percentile(pendenze, [2.5, 97.5])
    return [round(float(v), 1) for v in (np.polyfit(anni, metri, 1)[0], basso, alto)]


def cambio_di_passo(anni, metri):
    """L'estate in cui la velocita' cambia: due rette unite, con almeno quattro estati per parte, che sbagliano meno di tutte."""
    t, v = np.array(anni, "f8"), np.array(metri, "f8")

    def errore(anno):
        x = np.c_[np.ones_like(t), t - anno, np.maximum(t - anno, 0)]
        return ((v - x @ np.linalg.lstsq(x, v, rcond=None)[0]) ** 2).sum()

    return min(anni[4:-4], key=errore)


def due_metri(righe, svolta):
    """Le misure a parte contro l'estate dello stesso anno. Nel grafico le estati stanno al primo agosto."""
    estati = {r["anno"]: r["spostamento_m"] for r in righe}
    with open(DATI / "riva" / "controllo_2m.csv", encoding="utf-8") as f:
        misure = [(date.fromisoformat(m["giorno"]), int(m["spostamento_m"])) for m in csv.DictReader(f)]
    quando = [round(g.year + (g.timetuple().tm_yday - 213) / 365.25, 2) for g, _ in misure]
    scarti = {g: abs(v - estati[g.year]) for g, v in misure}
    peggiore = max(scarti, key=scarti.get)
    dopo = [(t, v) for t, (_, v) in zip(quando, misure) if t > 2005]
    return {
        "date": len(misure),
        "dal": misure[0][0].year,
        "al": misure[-1][0].year,
        "tipica": round(float(np.median(list(scarti.values())))),
        "massima": scarti[peggiore],
        "massima_anno": peggiore.year,
        "velocita": [
            velocita(*zip(*[p for p in dopo if vale(p[0])]))
            for vale in (lambda t: t <= svolta + 0.5, lambda t: t >= svolta - 0.5)
        ],
        "punti": [[t, v] for t, (_, v) in zip(quando, misure)],
    }


# ---------- le immagini ----------


def sfondo_del_sito():
    """I colori dello sfondo satellitare del sito, sulla griglia di Punta d'Alga."""
    ovest, sud, est, nord = GRIGLIE["punta"]
    lato = 2 * 20037508.342789244 / 2**13
    x, y = rio.warp.transform(32633, 3857, [ovest, est, est, ovest], [nord, nord, sud, sud])
    colonne = range(int((min(x) + 20037508.34) // lato), int((max(x) + 20037508.34) // lato) + 1)
    righe = range(int((20037508.34 - max(y)) // lato), int((20037508.34 - min(y)) // lato) + 1)
    tela = np.concatenate(
        [
            np.concatenate(
                [np.asarray(Image.open(DATI / f"sfondo/13/{c}/{r}.webp").convert("RGB")) for c in colonne], 1
            )
            for r in righe
        ]
    )
    passo = lato / 512
    origine = Affine(
        passo, 0, colonne[0] * lato - 20037508.342789244, 0, -passo, 20037508.342789244 - righe[0] * lato
    )
    arrivo = np.zeros((3, (nord - sud) // CELLA, (est - ovest) // CELLA), "f4")
    reproject(
        np.moveaxis(tela, -1, 0).astype("f4"),
        arrivo,
        src_transform=origine,
        src_crs=3857,
        dst_transform=Affine(CELLA, 0, ovest, 0, -CELLA, nord),
        dst_crs=32633,
        resampling=Resampling.average,
    )
    return arrivo


def bagnato(bande):
    """Da 0 (terra) a 1 (acqua), sfumato."""
    return gaussian_filter(np.clip((SOGLIA["sentinel"] - np.nan_to_num(bande[3])) / 0.06 + 0.5, 0, 1), 0.7)


def dai_vicini(banda, buoni, morbido):
    """I valori dei soli punti buoni, estesi agli altri dal piu' vicino: sul bordo acqua e terra non si mescolano."""
    posto = distance_transform_edt(~buoni, return_distances=False, return_indices=True)
    return gaussian_filter(banda[posto[0], posto[1]], morbido)


def fotogrammi(scelte):
    """Le estati con i colori dello sfondo del sito: prima tutte come l'ultima, poi da quella allo sfondo."""
    x, y = centri("punta")
    ferma = ~shapely.contains_xy(CORRIDOIO.buffer(120), x, y)  # fuori dalla lingua non cambia quasi niente
    modello, sfondo = scelte[max(scelte)]["bande"], sfondo_del_sito()
    quote = np.linspace(0, 1, 60)

    def parti(bande):
        acqua = bagnato(bande)
        return (("acqua", acqua, acqua > 0.97), ("terra", 1 - acqua, acqua < 0.03))

    curve = {
        (c, tipo): (
            np.quantile(modello[banda][ferma & puri], quote),
            np.quantile(sfondo[c][ferma & puri], quote),
        )
        for c, banda in enumerate((2, 1, 0))
        for tipo, _, puri in parti(modello)
    }
    di_riferimento = {tipo: ferma & puri for tipo, _, puri in parti(modello)}
    pezzi = {}
    for anno, estate in scelte.items():
        bande, colori = np.nan_to_num(estate["bande"]), []
        morbido = {"acqua": 1.8 if estate["famiglia"] == "landsat" else 0.4, "terra": 0.4}
        for c, banda in enumerate((2, 1, 0)):
            misto = 0
            for tipo, quanto, puri in parti(bande):
                qui = ferma & puri & di_riferimento[tipo]
                da, a = (np.quantile(q[banda][qui], [0.1, 0.5, 0.9]) for q in (bande, modello))
                forza = np.clip((a[2] - a[0]) / max(da[2] - da[0], 1e-4), 0.6, 1.4)
                pari = a[1] + (dai_vicini(bande[banda], puri, morbido[tipo]) - da[1]) * forza
                misto = misto + np.interp(pari, *curve[c, tipo]) * quanto
            colori.append(misto)
        pezzi[anno] = np.clip(np.stack(colori, -1), 0, 255).astype("u1")
    alto, largo = x.shape
    righe = -(-len(pezzi) // COLONNE)
    tela = np.zeros((righe * alto, COLONNE * largo, 3), "u1")
    for k, anno in enumerate(sorted(pezzi)):
        r, c = divmod(k, COLONNE)
        tela[r * alto : (r + 1) * alto, c * largo : (c + 1) * largo] = pezzi[anno]
    Image.fromarray(tela).save(DATI / "riva" / "estati.webp", quality=86, method=6)
    ovest, sud, est, nord = GRIGLIE["punta"]
    return {
        "file": "dati/riva/estati.webp",
        "largo": largo,
        "alto": alto,
        "colonne": COLONNE,
        "angoli": angoli(ovest, nord, est - ovest, nord - sud),
    }


def scrivi_rive(scelte, righe):
    """La riva di ogni estate, lungo la lingua e la spiaggia da cui parte."""
    elementi = []
    for r in righe:
        e = scelte[r["anno"]]
        pezzi = [
            c
            for riva in linee(e["bande"], SOGLIA[e["famiglia"]], "punta")
            for c in shapely.get_parts(riva.intersection(CORRIDOIO))
        ]
        pezzi = [c.simplify(1) for c in pezzi if c.geom_type == "LineString" and c.length > 80]
        elementi.append(
            {
                "anno": r["anno"],
                "satelliti": r["satelliti"],
                "immagini": r["immagini"],
                "stato": "intera" if r["spostamento_m"] is not None else "interrotta",
                "geometry": shapely.MultiLineString(pezzi),
            }
        )
    g = gpd.GeoDataFrame(elementi, geometry="geometry", crs=32633).to_crs(4326)
    g["geometry"] = shapely.set_precision(g.geometry.values, 1e-6)
    testo = json.dumps(json.loads(g.to_json(drop_id=True)), separators=(",", ":"))
    (DATI / "riva" / "punta_alga.geojson").write_text(testo, encoding="utf-8")


def misura(scelte):
    """Una riga per estate: quanto si e' spostata la riva verso il mare e quanto e' larga la sabbia."""
    rive = {a: attraversa(e["bande"][3], SOGLIA[e["famiglia"]]) for a, e in scelte.items()}
    prima, righe = rive[min(rive)][:, 0], []
    for anno, e in scelte.items():
        ovest, est = rive[anno].T
        emersi = int(np.isfinite(ovest).sum())
        c_e = emersi >= INTERA
        righe.append(
            {
                "anno": anno,
                "satelliti": " e ".join(e["satelliti"]),
                "immagini": e["immagini"],
                "tagli_emersi": emersi,
                "spostamento_m": round(float(np.nanmedian(prima - ovest))) if c_e else None,
                "larghezza_m": round(float(np.nanmedian(est - ovest))) if c_e else None,
                "fine_a_nord_utm33": round(punta_nord(e["bande"], SOGLIA[e["famiglia"]])),
            }
        )
    return rive, righe


def controlla(raccolta, rive):
    """Landsat contro Sentinel-2 nelle stesse estati, poi il satellite contro le linee tracciate sulle foto aeree."""
    doppie = [
        abs(
            np.nanmedian(
                attraversa(raccolta["landsat", a]["bande"][3], SOGLIA["landsat"])[:, 0]
                - attraversa(raccolta["sentinel", a]["bande"][3], SOGLIA["sentinel"])[:, 0]
            )
        )
        for f, a in raccolta
        if f == "sentinel" and ("landsat", a) in raccolta
    ]
    carte = sulle_carte()
    prima = rive[min(rive)][:, 0]
    contro = [
        {
            "anno": anno,
            "spostamento_m": round(float(np.nanmedian(prima - carte[nome][:, 0]))),
            "differenza_m": round(float(np.nanmean(np.abs(rive[anno][:, 0] - carte[nome][:, 0]))), 1),
            "taratura": nome
            == "ispra_2019",  # e' servita a scegliere la soglia di Sentinel-2: non e' una verifica
        }
        for nome, anno in (("ispra_2005", 2005), ("regione_2008", 2008), ("ispra_2019", 2019))
    ]
    return {
        "satelliti": {
            "estati": len(doppie),
            "media": round(float(np.mean(doppie)), 1),
            "massima": round(float(max(doppie)), 1),
        },
        "foto": contro,
        "foto_1999_emersi": int(np.isfinite(carte["ispra_1999"][:, 0]).sum()),
        "fra_foto_m": round(float(np.nanmedian(carte["ispra_2005"][:, 0] - carte["ispra_2019"][:, 0]))),
    }


def main():
    raccolta = estati("punta")
    scelte = {}
    for anno in sorted({a for _, a in raccolta}):
        famiglia = "sentinel" if anno >= SENTINEL and ("sentinel", anno) in raccolta else "landsat"
        scelte[anno] = raccolta[famiglia, anno] | {"famiglia": famiglia}
    rive, righe = misura(scelte)

    # Le due fasi: prima dell'interruzione, e da quando la lingua e' rinata piu' a est.
    intere = [r for r in righe if r["spostamento_m"] is not None]
    vuoti = [r["anno"] for r in righe if r["spostamento_m"] is None]
    rinata = min((r for r in intere if r["anno"] > max(vuoti)), key=lambda r: r["spostamento_m"])["anno"]
    fasi = {
        nome: [r for r in intere if da <= r["anno"] <= a]
        for nome, da, a in (("prima", righe[0]["anno"], min(vuoti) - 1), ("ora", rinata, righe[-1]["anno"]))
    }
    larghezze = [v for (famiglia, _), v in bocca_nord(estati("nord")).items() if famiglia == "landsat"]
    svolta = cambio_di_passo(*zip(*[(r["anno"], r["spostamento_m"]) for r in fasi["ora"]]))

    (DATI / "riva").mkdir(exist_ok=True)
    scrivi_rive(scelte, righe)
    with open(DATI / "riva" / "punta_alga.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, righe[0], lineterminator="\n")
        w.writeheader()
        w.writerows(righe)
    contenuto = {
        "estati": [
            [r["anno"], r["satelliti"], r["immagini"], r["spostamento_m"], r["larghezza_m"]] for r in righe
        ],
        "interrotta": [min(vuoti), max(vuoti)],
        "fasi": {
            nome: {
                "da": suoi[0]["anno"],
                "a": suoi[-1]["anno"],
                "metri": suoi[-1]["spostamento_m"] - suoi[0]["spostamento_m"],
                "velocita": velocita([r["anno"] for r in suoi], [r["spostamento_m"] for r in suoi]),
            }
            for nome, suoi in fasi.items()
        },
        "passi": [
            {
                "da": da,
                "a": a,
                "velocita": velocita(
                    *zip(*[(r["anno"], r["spostamento_m"]) for r in fasi["ora"] if da <= r["anno"] <= a])
                ),
            }
            for da, a in ((rinata, svolta), (svolta, righe[-1]["anno"]))
        ],
        "controlli": controlla(raccolta, rive) | {"due_metri": due_metri(righe, svolta)},
        "bocca_nord_m": [round(float(f(larghezze))) for f in (np.median, min, max)],
        "fotogrammi": fotogrammi(scelte),
    }
    testo = json.dumps(contenuto, ensure_ascii=False, separators=(",", ":"))
    (DATI / "riva" / "riva.json").write_text(testo, encoding="utf-8")
    for r in righe:
        print(*r.values(), sep="\t")
    print({k: v for k, v in contenuto.items() if k not in ("estati", "fotogrammi")})


if __name__ == "__main__":
    main()
