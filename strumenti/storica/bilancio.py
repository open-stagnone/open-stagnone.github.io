"""Terzo testimone, senza satelliti: quanto si sarebbe scaldata la laguna solo per l'aria, il sole, il vento e l'umidita' di ERA5 dal 1984.
E' lo stesso bilancio di calore del modello delle correnti (strumenti/modello), ma per una colonna d'acqua ferma profonda quanto il settore. Non conosce il ricambio con il mare, quindi conta la tendenza, non il valore.
Scrive risultati/colonna_ore.csv.gz (temperatura ora per ora di cinque colonne). Uso: python bilancio.py   (serve numba)
"""

from pathlib import Path
import numpy as np, pandas as pd
from numba import njit

QUI = Path(__file__).resolve().parent
FONDO = {"nord": 0.89, "atolli": 0.93, "est": 1.07, "centro": 1.06, "sud": 1.88}
SB, RHO, CP = 5.670374419e-8, 1026.0, 3990.0


@njit(fastmath=True)
def colonna(aria, umid, vento, sole, nubi, press, h, ass=0.92, kt=1.3, kb=15.0, Cb=3.75e5):
    n = len(aria)
    out = np.empty(n)
    T = aria[:240].mean()
    Tb = T
    for i in range(n):
        a = aria[i]
        ea = umid[i] * 0.01 * 6.112 * np.exp(17.67 * a / (a + 243.5))
        Ta = a + 273.15
        qa = 0.622 * ea / (press[i] - 0.378 * ea)
        cielo = min(1.0, (1 - 0.01 * nubi[i]) * 1.24 * (ea / Ta) ** (1.0 / 7.0) + 0.01 * nubi[i])
        v = max(0.5, vento[i])
        L = 0.96 * SB * cielo * Ta**4
        for _ in range(4):  # passi di un quarto d'ora
            e = 0.977 * 6.112 * np.exp(17.67 * T / (T + 243.5))
            lat = 1.2 * 2.45e6 * 0.0012 * kt * v * (qa - 0.622 * e / (press[i] - 0.378 * e))
            sen = 1.2 * 1005.0 * 0.0012 * kt * v * (a - T)
            f = kb * (Tb - T)
            T += 900.0 * (ass * sole[i] + L - 0.96 * SB * (T + 273.15) ** 4 + lat + sen + f) / (RHO * CP * h)
            Tb -= 900.0 * f / Cb
        out[i] = T
    return out


if __name__ == "__main__":
    d = pd.read_csv(QUI / "ingressi/era5_ore.csv.gz", parse_dates=["utc"])
    k = [
        d[c].to_numpy(float)
        for c in (
            "temperature_2m",
            "relative_humidity_2m",
            "wind_speed_10m",
            "shortwave_radiation",
            "cloud_cover",
            "surface_pressure",
        )
    ]
    R = pd.DataFrame({z: colonna(*k, h).round(3) for z, h in FONDO.items()}, index=d.utc)
    R["aria"] = d.temperature_2m.to_numpy()
    R.to_csv(QUI / "risultati/colonna_ore.csv.gz")
    y = R[R.index.year >= 1984].groupby(R[R.index.year >= 1984].index.year).mean()
    y = y[y.index <= 2025]
    x = (y.index - 2005) / 10
    print(
        "medie annue, gradi per decennio 1984-2025:",
        {c: round(float(np.polyfit(x, y[c], 1)[0]), 2) for c in y},
    )
    print("medie per decennio, atolli:", y.atolli.groupby(y.index // 10 * 10).mean().round(2).to_dict())
