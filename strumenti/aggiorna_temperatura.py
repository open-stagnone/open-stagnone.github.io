"""Aggiunge alla serie di temperatura i passaggi Landsat usciti dall'ultima volta.

Cerca nell'archivio, scarica solo quello che manca, giudica ogni passaggio nuovo con le stesse soglie degli altri e rifa' i
file che ne dipendono: serie, mappe della stagione, cataloghi. I passaggi gia' pubblicati non si rileggono e non cambiano.
Alla fine lancia controlla.py. Se qualcosa non torna esce con un errore: in quel caso non si pubblica niente.

Lo lancia GitHub ogni lunedi', vedi .github/workflows/temperatura.yml. Sul proprio computer basta

    python aggiorna_temperatura.py
    python aggiorna_temperatura.py --rileggi 4     rilegge gli ultimi 4 passaggi come se fossero nuovi: i valori devono
                                                   tornare uguali. Serve a provare tutto il giro quando di nuovi non ce ne sono
"""

import argparse
import os
from datetime import date

import pandas as pd

import controlla
import costruisci
import mappe_termiche
import prepara_temperatura as serie
from scarica_landsat import LAVORO, archivio, esegui, prendi

RIPROVA = 90  # giorni: un file rotto nell'archivio di solito viene sistemato, poi si smette di cercarlo


def righe():
    """Le righe pubblicate, per nome del passaggio."""
    testo = (serie.USCITA / "temperatura_settori.csv").read_text(encoding="utf-8").splitlines()[1:]
    return {r.split(",")[2]: r for r in testo}


def da_leggere(trovati, registro):
    """I passaggi mai visti e quelli recenti che l'altra volta non si leggevano."""
    eta = pd.Timestamp(date.today()) - registro.data_utc
    rotti = set(registro.scena[(registro.esito == "illeggibile") & (eta < pd.Timedelta(days=RIPROVA))])
    noti = set(registro.scena) - rotti
    if len(noti & trovati.keys()) < 0.9 * len(noti):
        raise SystemExit("L'archivio non elenca piu' molti passaggi gia' usati: meglio guardare a mano")
    nuovi = {scena: p for scena, p in trovati.items() if scena not in noti}
    visti = set(zip(registro.data_utc.dt.strftime("%Y-%m-%d"), registro.satellite))
    for scena, p in nuovi.items():
        quando = p["properties"]["datetime"][:10], int(p["properties"]["platform"][-1])
        if quando in visti and scena not in rotti:
            raise SystemExit(f"{scena}: quel giorno c'e' gia', l'archivio ha cambiato i nomi dei passaggi")
    return nuovi


def aggiungi(nuovi, registro, celle, mare, g):
    """Legge e giudica i passaggi nuovi, poi riscrive la serie. Restituisce le righe aggiunte al registro."""
    soglie, falliti, aggiunte = serie.leggi_soglie(g), prendi(list(nuovi.values()), tutti=True), []
    for scena, p in nuovi.items():
        if p["id"] in falliti:
            riga = serie.illeggibile(p["id"], p["properties"]["datetime"], p["properties"]["platform"][-1])
        else:
            riga, valori = serie.giudica(*serie.leggi(LAVORO / f"{p['id']}.npz", g), g, soglie)
            if riga["esito"] == "usato":
                celle[scena] = valori
                mare |= serie.leggi_mare([scena])
        aggiunte.append(riga)
    if aggiunte:
        registro = pd.concat([registro[~registro.scena.isin(nuovi)], pd.DataFrame(aggiunte)])
    serie.pubblica(registro, celle, mare, g)
    return aggiunte


def rifai_mappe(trovati, toccate):
    """Le mappe delle stagioni in cui e' cambiato qualcosa. Servono i ritagli di tutti i passaggi della stagione."""
    dove = mappe_termiche.zone()
    for stagione, (_, mesi, _) in mappe_termiche.STAGIONI.items():
        if any(int(scena[21:23]) in mesi for scena in toccate):
            if prendi([trovati[scena] for scena in mappe_termiche.passaggi(stagione).scena], mappe=True):
                raise SystemExit(
                    f"Per la mappa di {stagione} mancano dei passaggi: si riprova la prossima volta"
                )
            mappe_termiche.landsat(stagione, dove)


def racconta(aggiunte):
    """Che cosa e' successo, in una riga: diventa il titolo della modifica su GitHub."""
    tabella = pd.read_csv(serie.USCITA / "temperatura_settori.csv", parse_dates=["data_utc"])
    nuove = tabella[tabella.scena.isin([r["scena"] for r in aggiunte])]
    scartati = len(aggiunte) - len(nuove)
    coda = f"; {scartati} {'scartato' if scartati == 1 else 'scartati'}" if scartati else ""
    if nuove.empty:
        return f"Temperatura: archivio controllato, nessun passaggio da aggiungere{coda}"
    gradi = lambda v: f"{v:.1f} °C".replace(".", ",") if v == v else "coperto"
    voci = [
        f"{r.data_utc:%d/%m/%Y}, laguna {gradi(r.laguna_c)}, mare delle Egadi {gradi(r.egadi_c)}"
        for r in nuove.itertuples()
    ]
    return f"Temperatura: {'; '.join(voci)}{coda}"


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--rileggi", type=int, default=0, metavar="N")
    g, prima, rileggi = serie.griglia(), righe(), a.parse_args().rileggi
    registro, celle, mare = serie.pubblicata(g)
    if rileggi:
        registro = registro[:-rileggi]
        celle = {scena: valori for scena, valori in celle.items() if scena in set(registro.scena)}
    trovati = {p["id"].removesuffix("_02_T1"): p for p in archivio().values()}
    aggiunte = aggiungi(da_leggere(trovati, registro), registro, celle, mare, g)

    # Una riga gia' pubblicata puo' cambiare solo se qualcuno l'ha messa fra le esclusioni.
    dopo = righe()
    cambiate = {scena for scena, riga in prima.items() if dopo.get(scena) != riga}
    abusive = cambiate - set(pd.read_csv(serie.ESCLUSIONI).scena)
    if abusive:
        raise SystemExit(f"Valori gia' pubblicati cambiati, non si pubblica: {sorted(abusive)}")
    rifai_mappe(trovati, cambiate | (dopo.keys() - prima.keys()))
    costruisci.main()

    messaggio = racconta(aggiunte)
    print(messaggio)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"messaggio={messaggio}\n")
    controlla.main()


if __name__ == "__main__":
    esegui(main)
