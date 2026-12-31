"""Porta la serie storica nel sito: file nuovi e fermi in dati/temperatura, accanto a quelli che il controllo settimanale aggiorna e che qui non si toccano.

    temperatura_storica_celle.nc   i passaggi usati, cella per cella, con le due correzioni a parte. Tutto il resto si ricava da qui
    temperatura_storica.csv        le mediane dei settori, con le correzioni
    passaggi_storici.csv           tutti i passaggi di Landsat 5 e 7, anche quelli scartati, con il motivo
    storica.json, celle_storiche.bin.gz   per la sezione Analisi
Uso: python esporta.py"""

import gzip, importlib, json, sys, warnings

warnings.filterwarnings("ignore")
from pathlib import Path
import numpy as np, pandas as pd
from netCDF4 import Dataset

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI))
S = importlib.import_module("serie")
P = S.P
FUORI = S.SITO / "dati/temperatura"
TIRI = 60


def netcdf(U, valori, settore, g):
    """Come temperatura_celle.nc, con in piu' le correzioni: tolte quelle si torna ai gradi dell'archivio."""
    with Dataset(FUORI / "temperatura_storica_celle.nc", "w") as d:
        d.setncatts(
            {
                "Conventions": "CF-1.8",
                "title": "Temperatura superficiale dello Stagnone di Marsala, Landsat 5 e 7, corretta",
                "institution": "Open Stagnone",
                "source": "Landsat Collection 2 livello 2, traccia 190/034, U.S. Geological Survey",
                "license": "CC BY 4.0",
                "references": "https://open-stagnone.github.io",
                "comment": "Celle da 90 metri a oltre 100 metri dalla riva. Temperatura della pelle dell'acqua portata alle 9:50 UTC e alla scala di Landsat 8 e 9. Gradi dell'archivio = temperatura - correzione_satellite - correzione_ora della zona della cella (zona_ora_cella) (zero sul mare).",
            }
        )
        for n, q in (("time", len(U)), ("y", P.NY), ("x", P.NX), ("zona_ora", len(S.ZONE_ORA))):
            d.createDimension(n, q)

        def variabile(nome, tipo, dimensioni, v, attributi, **altro):
            x = d.createVariable(nome, tipo, dimensioni, **altro)
            x.set_auto_maskandscale(False)
            x.setncatts(attributi)
            x[...] = v

        variabile(
            "time",
            "i4",
            ("time",),
            ((U.data_utc - pd.Timestamp("1984-01-01")) // pd.Timedelta("1s")).to_numpy("i4"),
            {"standard_name": "time", "units": "seconds since 1984-01-01", "calendar": "standard"},
        )
        variabile(
            "y",
            "f8",
            ("y",),
            P.Y1 - P.CELLA * (np.arange(P.NY) + 0.5),
            {"standard_name": "projection_y_coordinate", "units": "m"},
        )
        variabile(
            "x",
            "f8",
            ("x",),
            P.X0 + P.CELLA * (np.arange(P.NX) + 0.5),
            {"standard_name": "projection_x_coordinate", "units": "m"},
        )
        pieno = np.full((len(U), P.NY, P.NX), P.VUOTO, "i2")
        pieno[:, g.piene] = valori
        dove = np.full((P.NY, P.NX), -2, "i1")
        dove[g.piene] = settore
        variabile(
            "temperatura",
            "i2",
            ("time", "y", "x"),
            pieno,
            {
                "long_name": "Temperatura superficiale dell'acqua, corretta",
                "standard_name": "sea_surface_skin_temperature",
                "units": "degree_Celsius",
                "grid_mapping": "crs",
                "scale_factor": 0.01,
            },
            zlib=True,
            complevel=9,
            chunksizes=(1, P.NY, P.NX),
            fill_value=P.VUOTO,
        )
        variabile(
            "correzione_satellite",
            "f4",
            ("time",),
            -U.scarto.round(3).to_numpy("f4"),
            {"long_name": "Gradi aggiunti per la taratura del satellite", "units": "K"},
        )
        variabile(
            "correzione_ora",
            "f4",
            ("time", "zona_ora"),
            U[[f"ora_{z}" for z in S.ZONE_ORA]].round(3).to_numpy("f4"),
            {"long_name": "Gradi aggiunti per arrivare alle 9:50 UTC, zona per zona", "units": "K"},
        )
        variabile(
            "zona_ora_cella",
            "i1",
            ("y", "x"),
            dove,
            {
                "long_name": "Zona di ogni cella per la correzione dell'ora: non sono i settori del sito",
                "flag_values": np.arange(-2, 5, dtype="i1"),
                "flag_meanings": "vuota mare " + " ".join(S.ZONE_ORA),
            },
            zlib=True,
        )
        variabile(
            "incertezza",
            "f4",
            ("time",),
            U.incertezza_k.round(2).to_numpy("f4"),
            {"long_name": "Incertezza mediana dichiarata dal prodotto (ST_QA)", "units": "K"},
        )
        variabile(
            "satellite",
            "i1",
            ("time",),
            U.satellite.to_numpy("i1"),
            {"long_name": "Landsat 5 oppure 7", "units": "1"},
        )
        variabile(
            "crs",
            "i4",
            (),
            0,
            {
                "grid_mapping_name": "transverse_mercator",
                "epsg_code": "EPSG:32633",
                "semi_major_axis": 6378137.0,
                "inverse_flattening": 298.257223563,
                "latitude_of_projection_origin": 0.0,
                "longitude_of_central_meridian": 15.0,
                "false_easting": 500000.0,
                "false_northing": 0.0,
                "scale_factor_at_central_meridian": 0.9996,
            },
        )


def registro(T):
    """Tutti i passaggi con il motivo degli scarti, compresi i due aggiunti qui e quelli illeggibili."""
    r = pd.read_csv(QUI / "risultati/passaggi_storici.csv", parse_dates=["data_utc"])
    r["nota"] = None
    r = r.set_index("scena")
    for t in T[(T.satellite < 8) & (T.tolto != "")].itertuples():
        r.loc[t.scena, "esito"] = t.tolto
        r.loc[t.scena, "nota"] = (
            f"Passaggio delle {t.data_utc:%H:%M} UTC: troppo lontano dalle 9:50 per correggere l'ora"
            if t.tolto == "troppo presto"
            else f"Mare {-t.velo:.1f} gradi più freddo del previsto rispetto alla serie europea di quel giorno".replace(
                ".", ","
            )
        )
    A = {p["id"]: p for p in json.loads((QUI / "ingressi/archivio.json").read_text())}
    rotti = [
        P.illeggibile(k, A[k]["datetime"], A[k]["platform"][-1])
        for k, _ in json.loads((QUI / "ingressi/non_letti.json").read_text())
        if k.endswith("_T1")
    ]
    return (
        pd.concat([r.reset_index(), pd.DataFrame(rotti)])
        .reindex(columns=P.COLONNE_REGISTRO)
        .sort_values(["data_utc", "scena"], ignore_index=True)
    )


def main():
    g = P.griglia()
    T = pd.read_csv(QUI / "risultati/serie_1984.csv", parse_dates=["data_utc"])
    T["tolto"] = T.tolto.fillna("")
    U = T[(T.satellite < 8) & (T.tolto == "")].reset_index(drop=True)
    z = np.load(QUI / "risultati/celle_corrette.npz")
    assert list(z["scene"]) == list(U.scena)
    valori = z["valori"]
    cubo = np.where(valori == P.VUOTO, np.nan, valori.astype(float))
    m = P.mediane(cubo, g) | {
        n: [None if np.isnan(x) else round(float(x), 2) for x in U[f"{n}_ok"]] for n in P.FUORI
    }
    tar = json.loads((QUI / "risultati/taratura.json").read_text(encoding="utf-8"))
    netcdf(U, valori, z["settore"], g)
    L = np.load(QUI / "risultati/quadrati_storici.npz")
    dove = {k: i for i, k in enumerate(L["scene"])}
    q = L["valori"][[dove[k] for k in U.scena]].astype(float)
    q = np.where(
        q == P.VUOTO, np.nan, q - np.round(100 * U.scarto.to_numpy())[:, None]
    )  # il mare largo: sul mare si corregge solo il satellite
    P.zone_mare.scrivi_quadrati(FUORI, "celle_mare_storiche", q)
    P.zone_mare.scrivi_netcdf(
        FUORI / "temperatura_storica_mare_celle.nc",
        U,
        q,
        "1984-01-01",
        "Temperatura superficiale del mare da Marsala alle Egadi, Landsat 5 e 7, corretta",
        "Quadrati da 270 metri a oltre 100 metri dalla riva. Temperatura della pelle dell'acqua portata alla scala di Landsat 8 e 9. Gradi dell'archivio = temperatura - correzione_satellite.",
        -U.scarto.round(3).to_numpy("f4"),
    )
    with open(FUORI / "celle_storiche.bin.gz", "wb") as f, gzip.GzipFile(
        filename="", fileobj=f, mode="wb", compresslevel=9, mtime=0
    ) as c:
        c.write(P.decimi(cubo[:, g.mostra]).tobytes())
    ora = np.c_[U[[f"ora_{k}" for k in S.ZONE_ORA]].to_numpy(), np.zeros(len(U))][
        :, z["settore"]
    ]  # la correzione di ogni cella; per un settore vale la media delle sue
    t = U[["data_utc", "satellite", "scena", "quota_laguna_visibile", "incertezza_k"]].assign(
        correzione_satellite_c=-U.scarto,
        **{f"correzione_ora_{k}_c": ora[:, g.zone[k]].mean(1) for k in P.DENTRO},
        **{f"{n}_c": m[n] for n in (*P.DALLE_CELLE, *P.FUORI)},
    )
    P.scrivi_tabella(t, "temperatura_storica.csv")
    r = registro(T)
    P.scrivi_tabella(r, "passaggi_storici.csv")
    assert list(r.scena[r.esito == "usato"]) == list(U.scena)
    G = S.GRUPPI[:-1]
    rng = np.linspace(0, len(tar["errori"]) - 1, TIRI).astype(int)
    c = {
        "quando": U.data_utc.dt.strftime("%Y-%m-%d").tolist(),
        "satellite": U.satellite.tolist(),
        "gruppo": [G.index(k) for k in U.gruppo],
        "valori": {n: m[n] for n in P.SETTORI},
        "taratura": {
            "gruppi": [
                {
                    "nome": k.replace("-", "–"),
                    "scarto": round(tar["gruppi"][k][0], 2),
                    "errore": round(tar["gruppi"][k][1], 2),
                    "passaggi": int((U.gruppo == k).sum()),
                }
                for k in G
            ],
            "onda": tar["onda"],
            "errori": [tar["errori"][i] for i in rng],
        },
    }
    (FUORI / "storica.json").write_text(
        json.dumps(c, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    for n in (
        "storica.json",
        "celle_storiche.bin.gz",
        "celle_mare_storiche.bin.gz",
        "temperatura_storica_mare_celle.nc",
        "temperatura_storica.csv",
        "temperatura_storica_celle.nc",
        "passaggi_storici.csv",
    ):
        print(f"{n}: {(FUORI / n).stat().st_size / 1e3:.0f} kB")
    print(
        "usati",
        len(U),
        "| registro",
        len(r),
        r.esito.value_counts().to_dict(),
        "| dal",
        c["quando"][0],
        "al",
        c["quando"][-1],
    )
    print([(k["nome"], k["scarto"], k["passaggi"]) for k in c["taratura"]["gruppi"]])


if __name__ == "__main__":
    main()
