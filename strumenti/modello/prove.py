"""Lancia le simulazioni, dieci per volta. Quelle gia' finite non si ripetono. Uso: python prove.py GRUPPO [insieme] [solo queste ipotesi]

    ipotesi     il 2024 intero, una volta per ogni combinazione di scelte: serve a capire quali reggono contro il sale misurato da ARPA
    interventi  marzo-agosto 2024 con le opere, per ognuna delle combinazioni che reggono

Reggono quelle con meno di 2 psu di errore tipico e meno di 1 di scarto medio, in risultati/ipotesi_che_reggono.json. La prima e' il riferimento:
fra tutte e' quella che torna meglio insieme con i livelli, con il sale e con la profondita' pubblicata della Bocca Nord.
"""

import ctypes, importlib.util, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

QUI = Path(__file__).resolve().parent
OUT = QUI / "risultati/anno"
BASE = dict(attrito="uniforme", Ks=10.0, cd=0.0025, soglia_nord=0.67)  # riferimento
MEDIO = dict(attrito="profondita", Ks=11.5, esp=1.0, cd=0.0025, soglia_nord=1.0)
UGUALE = dict(attrito="uniforme", Ks=9.0, cd=0.0030, soglia_nord=1.0)
VARIABILE = dict(
    attrito="profondita", Ks=15.0, esp=1.5, cd=0.0025, soglia_nord=1.0
)  # leggi d'attrito che tornano con i livelli
IPOTESI = {
    "base": BASE,
    "attrito_medio": MEDIO,
    "attrito_uguale": UGUALE,
    "attrito_variabile": VARIABILE,
    "fondale_palermo": dict(MEDIO, griglia="griglia_50m_palermo"),
    "sud_meno_1": dict(MEDIO, sud_piu=-0.01),
    "mescola_3": dict(MEDIO, Kd=3.0),
    "evapora_meno": dict(MEDIO, assorbe=0.88, kt=1.15),
    "soglia_bassa_uguale": dict(UGUALE, soglia_nord=0.67),
    "soglia_bassa": dict(MEDIO, soglia_nord=0.67),
    "sud_piu_1": dict(MEDIO, sud_piu=0.01),
    "vento_ecmwf": dict(MEDIO, vento="ecmwf"),
}  # soglia_bassa_uguale ripete quasi il riferimento; le ultime tre non reggono
ALTAVILLA = dict(
    x=275415.0, y=4196501.0, lungo=1150.0
)  # sbocco e presa a mare del decreto regionale 1147/2026
CENTRO = dict(x=275947.0, y=4194798.0, lungo=900.0)
OPERE = {
    "nord_150": dict(scavo_nord=(150.0, 1.2)),
    "nord_50": dict(scavo_nord=(50.0, 1.2)),
    "centro_30": dict(apertura=dict(CENTRO, largo=30.0, fondo=1.0)),
    "altavilla_30": dict(apertura=dict(ALTAVILLA, largo=30.0, fondo=1.0)),
    "altavilla_10": dict(apertura=dict(ALTAVILLA, largo=10.0, fondo=1.0)),
    "pompa_1": dict(apertura=dict(ALTAVILLA, largo=10.0, fondo=1.0, portata=1.0)),
}


def piena_velocita():
    """Su Windows: priorita' bassa, per non disturbare chi lavora, ma senza il freno riservato ai programmi in sottofondo."""
    if sys.platform != "win32":
        return

    class Freno(ctypes.Structure):
        _fields_ = [("versione", ctypes.c_ulong), ("quali", ctypes.c_ulong), ("stato", ctypes.c_ulong)]

    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    p = ctypes.c_void_p(k.GetCurrentProcess())
    f = Freno(1, 1, 0)
    k.SetProcessInformation(p, 4, ctypes.byref(f), ctypes.sizeof(f))
    k.SetPriorityClass(p, 0x4000)


def una(a):
    piena_velocita()
    s = importlib.util.spec_from_file_location("anno", QUI / "anno.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    nome, k = a
    try:
        m.simula(nome, **k)
    except Exception as e:
        print("ERRORE", nome, type(e).__name__, e, flush=True)


def lancia(lavori, insieme):
    lavori = [(n, k) for n, k in lavori if not (OUT / f"{n}.json").exists()]
    print(len(lavori), "simulazioni da fare:", ", ".join(n for n, _ in lavori), flush=True)
    with ProcessPoolExecutor(insieme, max_tasks_per_child=1) as ex:
        list(ex.map(una, lavori))
    print("tutto finito", flush=True)


if __name__ == "__main__":
    gruppo, insieme = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 10
    if (
        gruppo == "interventi"
    ):  # si riparte dallo stato del 1 marzo di ogni ipotesi: ad aprile l'effetto dell'opera e' gia' tutto entrato
        import json

        reggono = json.loads((QUI / "risultati/ipotesi_che_reggono.json").read_text(encoding="utf-8"))
        lancia(
            [
                (
                    f"{o}__{n}",
                    dict(par=dict(IPOTESI[n], **a), inizio="2024-03-01", fine="2024-09-01", ripresa=n),
                )
                for n in reggono
                if n != "evapora_meno"
                and (not sys.argv[3:] or n in sys.argv[3:])
                and (OUT / f"{n}_stato.npz").exists()
                for o, a in OPERE.items()
            ],
            insieme,
        )  # con meno evaporazione l'acqua si muove uguale: non serve ripetere
    if gruppo == "ipotesi":
        lancia([(n, dict(par=p, stato="2024-03-01")) for n, p in IPOTESI.items()], insieme)
