"""Le due bocche viste dal satellite, estate per estate dal 1984: un ritaglio per ogni giorno limpido.

Landsat 5, 7, 8 e 9 (Collection 2, livello 2) e, dal 2016, Sentinel-2 (livello 2A), dall'archivio pubblico Microsoft
Planetary Computer: non serve registrarsi. Con le immagini si scaricano le linee di costa che ISPRA e Regione Siciliana hanno
tracciato sulle foto aeree: servono a controllare il risultato. Si scarica solo quello che manca.

    python scarica_riva.py                 tutti gli anni
    python scarica_riva.py 2025 2026       solo questi
"""

import json
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np

from scarica_landsat import ARCHIVIO, chiedi, esegui

import rasterio as rio  # dopo scarica_landsat, che prepara GDAL a leggere dalla rete
from rasterio.windows import from_bounds

LAVORO = Path(__file__).resolve().parent / "_lavoro" / "riva"
PRIMO = 1984
MESI = ("06-01", "09-30")  # d'estate il mare e' calmo e il cielo limpido
NUBI = {"landsat": 40, "sentinel": 10}  # per cento, su tutta la scena
QUANTE = 12  # al massimo per estate e per famiglia di satelliti, dalla piu' limpida
# Ovest, sud, est, nord in UTM 33N, sulla griglia dei pixel Landsat: Punta d'Alga a Bocca Sud, poi la Bocca Nord.
LUOGHI = {"punta": (273885, 4187625, 276045, 4189725), "nord": (275475, 4197555, 277455, 4199655)}
BANDE = {
    "landsat": {"blue": "blu", "green": "verde", "red": "rosso", "nir08": "nir", "qa_pixel": "maschera"},
    "sentinel": {"B02": "blu", "B03": "verde", "B04": "rosso", "B08": "nir", "SCL": "maschera"},
}
RACCOLTE = {"landsat": "landsat-c2-l2", "sentinel": "sentinel-2-l2a"}
GRIGLIE = {  # una sola traccia e una sola tessera: tutte le immagini hanno la stessa griglia
    "landsat": {"landsat:wrs_path": {"eq": "190"}, "landsat:wrs_row": {"eq": "034"}},
    "sentinel": {"s2:mgrs_tile": {"eq": "33STB"}},
}
ROTTO = "2003-05-31"  # da qui a Landsat 7 mancano strisce in ogni immagine
CARTE = {
    "ispra_1999": "https://sinacloud.isprambiente.it/arcgisadv/rest/services/coste/Assetto_costiero_anno_2000/FeatureServer/0",
    "ispra_2005": "https://sinacloud.isprambiente.it/arcgisadv/rest/services/coste/Assetto_costiero_anno_2006/FeatureServer/0",
    "regione_2008": "https://map.sitr.regione.sicilia.it/gis/rest/services/tematismi/linea_di_costa_sicilia_2008/MapServer/0",
    "ispra_2019": "https://sinacloud.isprambiente.it/arcgisadv/rest/services/coste/Assetto_costiero_anno_2020/FeatureServer/0",
}


def cerca(famiglia, anno):
    """Le scene limpide di un'estate, al massimo una per giorno, dalla piu' limpida."""
    corpo = {
        "collections": [RACCOLTE[famiglia]],
        "intersects": {"type": "Point", "coordinates": [12.443, 37.818]},
        "datetime": f"{anno}-{MESI[0]}T00:00:00Z/{anno}-{MESI[1]}T23:59:59Z",
        "limit": 200,
        "query": {"eo:cloud_cover": {"lt": NUBI[famiglia]}} | GRIGLIE[famiglia],
    }
    trovate = []
    for scena in chiedi(f"{ARCHIVIO}/stac/v1/search", corpo)["features"]:
        p = scena["properties"]
        strisce = p["platform"] == "landsat-7" and p["datetime"][:10] > ROTTO
        incerta = p.get("landsat:collection_category") == "T2"  # posizione meno precisa
        trovate.append((strisce, incerta, p["eo:cloud_cover"], p["datetime"][:10], scena))
    trovate.sort(key=lambda t: t[:4])
    intere = [t for t in trovate if not t[0]]
    unica = {}
    for *_, giorno, scena in intere if len(intere) >= 4 else trovate:  # le strisce solo se non c'e' altro
        unica.setdefault(giorno, scena)
    return list(unica.values())[:QUANTE]


def finestre(d, famiglia):
    """I ritagli dei due luoghi, sulla griglia propria di ogni immagine: nessun ricampionamento."""
    for luogo, (ovest, sud, est, nord) in LUOGHI.items():
        if famiglia == "sentinel":  # punti da 10 metri: si allarga alla decina
            ovest, sud, est, nord = ovest // 10 * 10, sud // 10 * 10, -(-est // 10) * 10, -(-nord // 10) * 10
        yield luogo, from_bounds(ovest, sud, est, nord, d.transform)


def scarica(scena, famiglia, chiave):
    giorno, sigla = scena["properties"]["datetime"][:10], scena["properties"]["platform"][-2:].strip("-")
    uscita = LAVORO / f"{giorno}_{famiglia}_{sigla}.npz"
    if uscita.exists():
        return True
    strati = {}
    for prova in range(3):
        try:
            for banda, nome in BANDE[famiglia].items():
                with rio.open(f"/vsicurl/{scena['assets'][banda]['href']}?{chiave}") as d:
                    assert d.crs.to_epsg() == 32633, d.crs
                    for luogo, finestra in finestre(d, famiglia):
                        strati[f"{luogo}_{nome}"] = d.read(1, window=finestra.round_offsets().round_lengths())
            break
        except rio.errors.RasterioError as errore:
            if prova == 2:
                print("non si legge", scena["id"], type(errore).__name__)
                return False
            time.sleep(2 * (prova + 1))
    # Dal gennaio 2022 i numeri di Sentinel-2 partono da mille invece che da zero.
    versione = float(scena["properties"].get("s2:processing_baseline", 0))
    np.savez_compressed(
        uscita.with_suffix(".tmp.npz"), scena=scena["id"], zero=1000 if versione >= 4 else 0, **strati
    )
    uscita.with_suffix(".tmp.npz").replace(uscita)
    return True


def carte():
    """Le linee di costa tracciate a mano sulle foto aeree, solo attorno alla laguna."""
    for nome, servizio in CARTE.items():
        uscita = LAVORO / f"{nome}.json"
        if uscita.exists():
            continue
        domanda = {
            "where": "1=1",
            "geometry": "12.425,37.800,12.475,37.925",
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "outSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "geometryPrecision": 6,
            "f": "geojson",
        }
        elementi = chiedi(f"{servizio}/query?{urllib.parse.urlencode(domanda)}")
        assert elementi["features"], f"{nome}: nessuna linea"
        uscita.write_text(json.dumps(elementi), encoding="utf-8")


def main():
    LAVORO.mkdir(parents=True, exist_ok=True)
    carte()
    anni = [int(a) for a in sys.argv[1:]] or range(PRIMO, date.today().year + 1)
    for famiglia, da in (("landsat", PRIMO), ("sentinel", 2016)):
        with ThreadPoolExecutor(3) as gruppo:
            scene = sum(gruppo.map(lambda a: cerca(famiglia, a), [a for a in anni if a >= da]), [])
        if not scene:
            continue
        chiave = chiedi(f"{ARCHIVIO}/sas/v1/token/{RACCOLTE[famiglia]}")["token"]
        with ThreadPoolExecutor(8) as gruppo:
            esiti = list(gruppo.map(lambda s: scarica(s, famiglia, chiave), scene))
        print(famiglia, f"{min(anni)}-{max(anni)}:", sum(esiti), "immagini su", len(scene), flush=True)


if __name__ == "__main__":
    esegui(main)
