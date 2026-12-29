"""Di quanto si scalda l'acqua al mattino: la temperatura media di ogni ora fra le 6 e le 12 UTC, mese per mese e settore per settore, dal modello delle correnti (strumenti/modello, anno 2024).
Scrive mattino.csv, che poi basta da solo. Uso: python mattino.py"""

from pathlib import Path
import pandas as pd

QUI = Path(__file__).resolve().parent
Z = ["nord", "atolli", "est", "centro", "sud"]
s = (
    pd.read_csv(QUI.parent / "modello/risultati/anno/base_settori.csv.gz", parse_dates=["utc"])
    .set_index("utc")
    .loc["2024"][[f"temp_{z}" for z in Z]]
    .set_axis(Z, axis=1)
)
s["laguna"] = s.mean(axis=1)
m = s.groupby([s.index.month.rename("mese"), s.index.hour.rename("ora_utc")]).mean()
m[m.index.get_level_values(1).isin(range(6, 13))].round(3).to_csv(QUI / "mattino.csv", lineterminator="\n")
print("scritte", len(m[m.index.get_level_values(1).isin(range(6, 13))]), "righe")
