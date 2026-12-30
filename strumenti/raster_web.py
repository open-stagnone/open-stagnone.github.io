"""Da griglia UTM 33N a immagine per la mappa, valori interrogabili e GeoTIFF scaricabile."""

import gzip
import hashlib
from pathlib import Path

import numpy as np
import rasterio as rio
from affine import Affine
from matplotlib import colormaps
from matplotlib.colors import LinearSegmentedColormap, to_hex
from PIL import Image
from pyproj import Transformer
from rasterio.windows import from_bounds
from scipy.ndimage import distance_transform_edt, gaussian_filter, zoom

DATI = Path(__file__).resolve().parents[1] / "dati"
CENTRO = (12.455, 37.86)
SCALA_INCERTEZZA = 0.02
OPACITA = 0.86  # quella con cui il sito mostra le mappe (js/strati.js)
AV, IND = Transformer.from_crs(32633, 4326, always_xy=True), Transformer.from_crs(4326, 32633, always_xy=True)


def angoli(x0, y1, lx, ly):
    return [
        [round(v, 7) for v in AV.transform(x, y)]
        for x, y in ((x0, y1), (x0 + lx, y1), (x0 + lx, y1 - ly), (x0, y1 - ly))
    ]


def _fit(a, b, z):
    M = np.c_[np.ones_like(a), a, b, a * b, a * a, b * b]
    c, *_ = np.linalg.lstsq(M, z, rcond=None)
    return [float(f"{v:.10g}") for v in c], float(np.abs(M @ c - z).max())


def polinomi(x0, y1, p, nx, ny):
    """Da longitudine e latitudine a colonna e riga (con decimali) e viceversa, errore massimo in celle."""
    c, r = np.meshgrid(np.linspace(0, nx, 25), np.linspace(0, ny, 25))
    c, r = c.ravel(), r.ravel()
    lo, la = AV.transform(x0 + c * p, y1 - r * p)
    a, b = lo - CENTRO[0], la - CENTRO[1]
    col, e1 = _fit(a, b, c)
    riga, e2 = _fit(a, b, r)
    lon, e3 = _fit(c - nx / 2, r - ny / 2, a)
    lat, e4 = _fit(c - nx / 2, r - ny / 2, b)
    assert max(e1, e2) < 0.1 and max(e3, e4) < 1e-5, (e1, e2, e3, e4)
    return dict(col=col, riga=riga, lon=lon, lat=lat)


def mappa(colori):
    """Da un elenco di colori, o dal nome di una scala di matplotlib, alla funzione che li interpola."""
    return LinearSegmentedColormap.from_list("t", colori) if isinstance(colori, list) else colormaps[colori]


def accosta(z, griglia, altra, sopra, metri=120):
    """Quanto si deve vedere ogni cella di una mappa che in parte si sovrappone a un'altra, da 0 a 1.

    Dove ci sono tutte e due, quella di sopra sfuma nelle ultime celle prima che l'altra resti sola, e l'altra compare nella
    stessa misura. Cosi' l'opacita' e' la stessa dappertutto e la striscia in comune non si riconosce.
    """
    ny, nx = z.shape
    bordi = griglia.c, griglia.f - ny * griglia.a, griglia.c + nx * griglia.a, griglia.f
    with rio.open(altra) as d:
        w = d.read(
            1,
            window=from_bounds(*bordi, d.transform),
            out_shape=z.shape,  # l'altra puo' avere celle piu' grandi o piu' piccole
            boundless=True,
            fill_value=d.nodata,
            masked=True,
        )
    qui, la = np.isfinite(z), ~np.ma.getmaskarray(w)
    sotto, alto = (la & ~qui, qui & ~la) if sopra else (qui & ~la, la & ~qui)  # dove c'e' una mappa soltanto
    da_sotto, da_alto = distance_transform_edt(~sotto), distance_transform_edt(~alto)
    larga = np.clip(
        da_sotto + da_alto - 1, 1, metri / griglia.a
    )  # dove la striscia e' stretta sfuma in meno celle
    t = np.clip(da_sotto / larga, 0, 1)
    alta = t * t * (3 - 2 * t)
    return np.where(qui & la, alta if sopra else (1 - alta) / (1 - OPACITA * alta), 1.0)


def _isobate(v, livelli, k):
    """Quanto schiarire ogni pixel vicino a una linea di profondita', da 0 a 1. Le linee si tracciano sulla mappa lisciata."""
    v = gaussian_filter(v, 3 * k)
    pendio = np.hypot(*np.gradient(v)) + 1e-6
    lontano = np.min([np.abs(v - livello) for livello in livelli], 0) / pendio
    return np.clip(1.4 - lontano, 0, 1)


def _colora(z, ok, colori, vmin, vmax, k, sfuma, velo, soglie, isobate):
    """Immagine ingrandita k volte, con media pesata sulle sole celle valide: i bordi restano puliti e morbidi."""
    w = zoom(ok.astype(float), k, order=1, grid_mode=True, mode="nearest")
    v = zoom(np.where(ok, z, 0.0), k, order=1, grid_mode=True, mode="nearest") / np.maximum(w, 1e-6)
    chiaro = 0.4 * _isobate(np.where(w > 0.5, v, vmax), isobate, k)[..., None] if isobate else 0
    if soglie:  # un colore per soglia: i gradini della scala non sono tutti uguali
        v = np.interp(v, soglie, np.linspace(0, 1, len(soglie)))
    else:
        v = np.clip((v - vmin) / (vmax - vmin), 0, 1)
    im = colori(v)
    im = ((im + (1 - im) * chiaro) * 255).astype("u1")
    alfa = np.clip((w - 0.3) / 0.4, 0, 1)
    if sfuma:
        righe, colonne = np.indices(ok.shape)
        prima = np.where(ok.any(1), ok.argmax(1), 0)[:, None]
        bordo = np.minimum(np.minimum(colonne - prima, righe), ok.shape[0] - 1 - righe)
        t = np.clip(bordo / sfuma, 0, 1)
        alfa = alfa * np.clip(zoom(t * t * (3 - 2 * t), k, order=1, grid_mode=True, mode="nearest"), 0, 1)
    if velo is not None:
        alfa = alfa * np.clip(zoom(velo, k, order=1, grid_mode=True, mode="nearest"), 0, 1)
    im[..., 3] = (alfa * 255).round().astype("u1")
    return im


def _comprimi(file, valori):
    """Un file di valori compresso; senza data dentro, cosi' gli stessi valori danno sempre lo stesso file."""
    file.write_bytes(gzip.compress(valori.tobytes(), 9, mtime=0))


def _impronta(geotiff):
    """Il segno lasciato nel GeoTIFF dall'ultima esportazione."""
    if not geotiff.exists():
        return None
    with rio.open(geotiff) as d:
        return d.tags().get("impronta")


def esporta(
    nome,
    z,
    x0,
    y1,
    p,
    colori,
    vmin,
    vmax,
    scala=0.01,
    decimali=1,
    ingrandisci=4,
    descr="",
    cartella=DATI,
    sfuma=0,
    etichette=None,
    incertezza=None,
    descr_incertezza="",
    velo=None,
    soglie=None,
    isobate=None,
):
    """Scrive immagine, griglia di valori e GeoTIFF, ma solo se valori, colori o testi sono cambiati.

    Con sfuma il bordo in mare aperto, a ovest, a nord e a sud, si dissolve in quel numero di celle. Con velo ogni cella
    dell'immagine ha la sua trasparenza (vedi accosta); valori e GeoTIFF restano interi. L'incertezza di ogni
    cella, se c'e', diventa la seconda banda del GeoTIFF e un secondo file di valori, un byte per cella (255: manca).
    """
    ny, nx = z.shape
    ok = np.isfinite(z)
    pieni = np.where(ok, z, -9999).astype("f4")
    bande = [(pieni, descr)]
    if incertezza is not None:
        bande.append(
            (np.where(ok & np.isfinite(incertezza), incertezza, -9999).astype("f4"), descr_incertezza)
        )
    scelte = (pieni.shape, x0, y1, p, colori, vmin, vmax, scala, ingrandisci, sfuma, descr, etichette)
    scelte += (descr_incertezza,) if incertezza is not None else ()
    scelte += (hashlib.sha1(velo.astype("f4").tobytes()).hexdigest(),) if velo is not None else ()
    scelte += (tuple(soglie),) if soglie else ()
    scelte += (tuple(isobate),) if isobate else ()
    impronta = hashlib.sha1(b"".join(b.tobytes() for b, _ in bande) + repr(scelte).encode()).hexdigest()
    immagine, valori = cartella / f"{nome}.webp", cartella / f"{nome}.bin.gz"
    (DATI / "geotiff").mkdir(exist_ok=True)
    g = (DATI / "geotiff" if cartella == DATI else cartella) / f"{nome}.tif"
    dubbio = cartella / f"{nome}_incertezza.bin.gz"
    if not (
        immagine.exists()
        and valori.exists()
        and _impronta(g) == impronta
        and dubbio.exists() == (len(bande) > 1)
    ):
        im = _colora(z, ok, mappa(colori), vmin, vmax, ingrandisci, sfuma, velo, soglie, isobate)
        Image.fromarray(im).save(immagine, quality=92, method=6)
        _comprimi(valori, np.where(ok, np.round(np.where(ok, z, 0) / scala), -32768).astype("<i2"))
        dubbio.unlink(missing_ok=True)
        if len(bande) > 1:
            b = bande[1][0]
            quanti = np.clip(np.round(b / SCALA_INCERTEZZA), 0, 254)
            _comprimi(dubbio, np.where(b == -9999, 255, quanti).astype("u1"))
        with rio.open(
            g,
            "w",
            driver="GTiff",
            height=ny,
            width=nx,
            count=len(bande),
            dtype="float32",
            crs="EPSG:32633",
            transform=Affine(p, 0, x0, 0, -p, y1),
            nodata=-9999,
            compress="deflate",
            predictor=3,
        ) as d:
            for k, (banda, testo) in enumerate(bande, 1):
                d.write(banda, k)
                d.set_band_description(k, testo)
            d.update_tags(**(etichette or {}), impronta=impronta)
    rel = "dati" if cartella == DATI else f"dati/{cartella.name}"
    q = polinomi(x0, y1, p, nx, ny)
    return dict(
        file=f"{rel}/{nome}.webp",
        angoli=angoli(x0, y1, nx * p, ny * p),
        scarica=f"{rel}/geotiff/{nome}.tif" if cartella == DATI else None,
        griglia=dict(
            file=f"{rel}/{nome}.bin.gz",
            nx=nx,
            ny=ny,
            scala=scala,
            decimali=decimali,
            col=q["col"],
            riga=q["riga"],
            **(
                {"incertezza": [f"{rel}/{nome}_incertezza.bin.gz", SCALA_INCERTEZZA]}
                if len(bande) > 1
                else {}
            ),
        ),
        colori=colori if soglie else [to_hex(mappa(colori)(t)) for t in np.linspace(0, 1, 9)],
    )
