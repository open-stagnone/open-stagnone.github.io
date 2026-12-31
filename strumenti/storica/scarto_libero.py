"""La prova piu' severa sulla tendenza dal 1984: ogni satellite puo' avere uno scarto suo anche fra laguna e mare.

La taratura (serie.py) toglie a ogni satellite lo stesso scarto in laguna e in mare. Se pero' un satellite vede fra i due un contrasto
diverso dagli altri, il salto fra un satellite e il successivo sembra una tendenza. Qui quello scarto si lascia libero: la tendenza
della differenza si legge solo dentro la vita di ogni satellite e negli anni in cui due passano insieme.

Usa soltanto le tabelle pubblicate in dati/temperatura. L'intervallo al 95% ripesca gli anni interi, come nel resto del sito.

    python scarto_libero.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepara_temperatura import DATI, onde  # noqa: E402

VOLTE = 800
MARI = {
    "mare_c": "riquadro davanti a Isola Lunga",
    "costiera_c": "fascia costiera",
    "nord_fuori_c": "mare a nord",
    "lingua_c": "lingua fredda",
    "egadi_c": "mare delle Egadi",
}


def leggi():
    """Tutti i passaggi dal 1984, con il satellite: 5, 7, oppure 8 per i due gemelli 8 e 9."""
    vecchi, nuovi = (
        pd.read_csv(DATI / "temperatura" / f"{nome}.csv", parse_dates=["data_utc"])
        for nome in ("temperatura_storica", "temperatura_settori")
    )
    t = pd.concat([vecchi, nuovi], ignore_index=True)
    t["quando"] = pd.to_datetime(t.data_utc).dt.tz_localize(None)
    t["gruppo"] = t.scena.str[3].astype(int).clip(upper=8)
    return t


def tendenza(t, valori, liberi):
    """Gradi per decennio, intervallo al 95% e tutte le repliche. Con liberi, ogni satellite ha il suo scarto."""
    y = np.asarray(valori, float)
    buoni = np.isfinite(y)
    y, t = y[buoni], t[buoni]
    ciclo, decenni = (
        onde(t.quando),
        (t.quando - pd.Timestamp("2020-01-01")).dt.days.to_numpy()[:, None] / 3652.5,
    )
    colonne = [ciclo, decenni]
    if liberi:
        gruppo = t.gruppo.to_numpy()
        colonne += [(gruppo == g)[:, None].astype(float) for g in np.unique(gruppo)[1:]]
    m, quale = np.hstack(colonne), ciclo.shape[1]
    anni, dove = np.unique(t.quando.dt.year, return_inverse=True)
    caso, repliche = np.random.default_rng(3), []
    for _ in range(VOLTE):
        volte = np.bincount(caso.integers(len(anni), size=len(anni)), minlength=len(anni))[dove]
        peso = np.sqrt(volte)[:, None]
        repliche.append(np.linalg.lstsq(m * peso, y * peso[:, 0], rcond=None)[0][quale])
    stima = np.linalg.lstsq(m, y, rcond=None)[0][quale]
    return stima, np.array(repliche)


def scrivi(stima, repliche):
    basso, alto = np.percentile(repliche, [2.5, 97.5])
    return f"{stima:+.2f} (da {basso:+.2f} a {alto:+.2f})"


def main():
    t = leggi()
    print("laguna, come nel sito:", scrivi(*tendenza(t, t.laguna_c, False)))
    for colonna, nome in MARI.items():
        differenza = t.laguna_c - t[colonna]
        mare, tarata, libera = (
            tendenza(t, t[colonna], False),
            tendenza(t, differenza, False),
            tendenza(t, differenza, True),
        )
        print(f"{nome}: da solo {scrivi(*mare)}")
        print(
            f"  laguna meno {nome}: come nel sito {scrivi(*tarata)}, con lo scarto libero {scrivi(*libera)}"
        )
        print(
            f"  laguna, mare tarato piu' differenza libera: {scrivi(mare[0] + libera[0], mare[1] + libera[1])}"
        )


if __name__ == "__main__":
    main()
