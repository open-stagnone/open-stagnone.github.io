"""Controlli da fare prima di pubblicare.

Ogni strato deve avere fonte, periodo, licenza e limiti, i file devono esserci, e nella parte pubblica non deve
comparire niente che sia ancora in preparazione, ne' percorsi del computer o indirizzi email.
"""

import json
import re
import sys
from pathlib import Path

SITO = Path(__file__).resolve().parents[1]
LOCALI = "da_autorizzare"  # cartella degli strati in preparazione, esclusa da git
OBBLIGATORI = ("titolo", "breve", "testo", "fonte", "periodo", "licenza", "stato", "limite")
IGNORATI = {LOCALI, "_lavoro", "__pycache__", ".git"}
PRIVATO = re.compile(r"[A-Za-z]:[\\/](Users|_)|[/]Users/|[/]home/\w|[\w.+-]+@(?!users\.noreply)[\w-]+\.\w{2,}")
TESTI = {
    ".md",
    ".html",
    ".js",
    ".css",
    ".py",
    ".toml",
    ".json",
    ".geojson",
    ".csv",
    ".cff",
    ".yml",
    ".txt",
    ".cmd",
}

problemi = []


def verifica(condizione, messaggio):
    if not condizione:
        problemi.append(messaggio)


def file_di(strato):
    griglia, figura = strato.get("griglia") or {}, strato.get("figura") or {}
    return [
        f for f in (strato.get("file"), strato.get("scarica"), griglia.get("file"), figura.get("file")) if f
    ]


def controlla_strato(strato, locale):
    nome = strato["id"]
    for campo in OBBLIGATORI:
        verifica(strato.get(campo), f"{nome}: manca {campo}")
    for f in file_di(strato):
        verifica((SITO / f).is_file(), f"{nome}: file assente {f}")
        verifica((LOCALI in f) == locale, f"{nome}: {f} sta nella cartella sbagliata")
    if not locale:
        verifica(
            not re.search(r"da (definire|autorizzare)", strato["licenza"], re.I),
            f"{nome}: licenza non definita",
        )
    griglia = strato.get("griglia")
    if griglia:
        attesa = griglia["nx"] * griglia["ny"] * 2
        verifica(
            (SITO / griglia["file"]).stat().st_size == attesa, f"{nome}: griglia di dimensione sbagliata"
        )
    if strato["tipo"] == "geojson":
        elementi = json.loads((SITO / strato["file"]).read_text(encoding="utf-8"))["features"]
        verifica(elementi, f"{nome}: nessun elemento")
        for campo in re.findall(r"\{(\w+)\}", strato.get("popup", "")):
            verifica(all(campo in e["properties"] for e in elementi), f"{nome}: campo {campo} assente")


def main():
    catalogo = json.loads((SITO / "dati/strati.json").read_text(encoding="utf-8"))
    for strato in catalogo["strati"]:
        verifica(strato.get("pubblico"), f"{strato['id']}: strato in preparazione nel catalogo pubblico")
        controlla_strato(strato, locale=False)

    registro = SITO / "dati" / LOCALI / "strati.json"
    locali = json.loads(registro.read_text(encoding="utf-8"))["strati"] if registro.exists() else []
    for strato in locali:
        verifica(not strato.get("pubblico"), f"{strato['id']}: strato pubblico nel catalogo locale")
        controlla_strato(strato, locale=True)

    dichiarati = {f for s in catalogo["strati"] for f in file_di(s)}
    dichiarati |= {"dati/strati.json", "dati/specie.json", "dati/LICENZE.md"}
    pubblici = [f for f in SITO.rglob("*") if f.is_file() and not IGNORATI & set(f.relative_to(SITO).parts)]
    for f in pubblici:
        percorso = f.relative_to(SITO).as_posix()
        if percorso.startswith("dati/"):
            verifica(percorso in dichiarati, f"{percorso}: file pubblico non dichiarato in nessuno strato")
        verifica(f.stat().st_size < 20e6, f"{percorso}: file troppo grande per il sito")
        if f.suffix.lower() in TESTI and "vendor" not in f.parts:
            trovato = PRIVATO.search(f.read_text(encoding="utf-8", errors="replace"))
            verifica(not trovato, f"{percorso}: contiene un dato privato ({trovato and trovato.group(0)})")

    peso = sum(f.stat().st_size for f in pubblici) / 1e6
    print(
        f"{len(catalogo['strati'])} strati pubblici, {len(locali)} solo in locale, {len(pubblici)} file, {peso:.1f} MB"
    )
    print("\n".join(f"PROBLEMA  {p}" for p in problemi) or "Tutto a posto.")
    sys.exit(bool(problemi))


if __name__ == "__main__":
    main()
