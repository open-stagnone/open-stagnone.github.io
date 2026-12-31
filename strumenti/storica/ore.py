"""Tutti i passaggi buoni in una tabella sola, vecchi e nuovi, con accanto due cose che servono dopo:

    ora_*      quanti gradi mancano per arrivare alle 9:50 UTC, l'ora di Landsat 8 e 9. Landsat 5 passava fino a un'ora prima, l'ultimo Landsat 7 fino a due. La curva del mattino viene dal modello delle correnti (mattino.csv)
    cci, coraltemp   la temperatura del mare davanti a Isola Lunga quel giorno, da due serie che non usano Landsat
Scrive risultati/tutti.csv. Uso: python ore.py"""

import sys
from pathlib import Path
import numpy as np, pandas as pd

QUI = Path(__file__).resolve().parent
SITO = QUI.parents[1]
sys.path.insert(0, str(QUI.parent))
import prepara_temperatura as P

Z = ["laguna", "nord", "atolli", "est", "centro", "sud"]
ORA = 9 + 50 / 60


def main():
    a = pd.read_csv(QUI / "risultati/passaggi_storici.csv", parse_dates=["data_utc"])
    a = a[a.esito == "usato"]
    b = pd.read_csv(SITO / "dati/temperatura/temperatura_settori.csv", parse_dates=["data_utc"])
    c = ["data_utc", "satellite", "scena", "quota_laguna_visibile", "incertezza_k"] + [
        f"{z}_c" for z in (*P.DALLE_CELLE, *P.FUORI)
    ]
    T = pd.concat([a[c], b[c]]).sort_values("data_utc", ignore_index=True)
    t = T.data_utc
    T["ora"] = t.dt.hour + t.dt.minute / 60 + t.dt.second / 3600
    M = pd.read_csv(QUI / "mattino.csv").set_index("mese")
    for z in Z:
        T[f"ora_{z}"] = [
            float(
                np.interp(ORA, M.loc[m, "ora_utc"], M.loc[m, z])
                - np.interp(o, M.loc[m, "ora_utc"], M.loc[m, z])
            )
            for m, o in zip(t.dt.month, T.ora)
        ]
    for n in ("cci", "coraltemp"):
        T[n] = (
            pd.read_csv(QUI / f"ingressi/mare_{n}.csv", parse_dates=["giorno"])
            .set_index("giorno")
            .gradi.reindex(t.dt.normalize())
            .to_numpy()
        )
    T.round(4).to_csv(QUI / "risultati/tutti.csv", index=False)
    d = T.mare_c - T.cci
    print("passaggi", len(T), "| ora mediana", T.groupby("satellite").ora.median().round(2).to_dict())
    print(
        "Landsat meno serie europea sul mare:",
        d.groupby(T.satellite).median().round(2).to_dict(),
        "| correzione dell'ora in laguna, media:",
        T.groupby("satellite").ora_laguna.mean().round(2).to_dict(),
    )


if __name__ == "__main__":
    main()
