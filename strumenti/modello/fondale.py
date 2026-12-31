"""Il fondale del modello, con soli dati aperti.

Dentro la laguna: la mappa della profondita' di Open Stagnone (Sentinel-2 tarato sul laser ICESat-2, celle di 10 m, errore tipico 0,13 m).
Fuori, e nei pochi buchi lungo riva: il fondale dell'Universita' di Palermo (Zenodo 10.5281/zenodo.25524111, CC BY 4.0),
spostato di SCARTO metri: le sue quote partono da uno zero piu' basso del livello medio di oggi. Lo scarto si misura sul laser, qui sotto.
Le due mappe si fondono lungo una fascia di 60 metri. Tutte le profondita' sono metri sotto il livello medio.

Il mare aperto comincia dove il fondo supera TETTO metri, o al bordo del riquadro: li' il modello riceve livello, sale e temperatura.
Scrive ingressi/fondale_10m.tif e ingressi/griglia_50m.npz. Uso: python fondale.py [palermo]   ("palermo" usa ovunque il fondale di Palermo, per prova)
"""

import sys, warnings

warnings.filterwarnings("ignore")
from pathlib import Path
import geopandas as gpd, numpy as np, pandas as pd, rasterio as rio
from affine import Affine
from pyproj import Transformer
from rasterio.features import geometry_mask
from scipy.interpolate import LinearNDInterpolator
from scipy.ndimage import distance_transform_edt, gaussian_filter, label

QUI = Path(__file__).resolve().parent
SITO = QUI.parents[1]
PAL = QUI / "ingressi/palermo"
X0, Y1, LX, LY, P, PASSO = 273400.0, 4199700.0, 5700.0, 12200.0, 10.0, 50.0
TETTO = 4.0
nome = sys.argv[1] if len(sys.argv) > 1 else ""
utm = Transformer.from_crs(4326, 32633, always_xy=True)
T = Affine(P, 0, X0, 0, -P, Y1)
H, W = int(LY / P), int(LX / P)
x, y = X0 + P * (np.arange(W) + 0.5), Y1 - P * (np.arange(H) + 0.5)
X, Y = np.meshgrid(x, y)
b = np.loadtxt(PAL / "bathymetry_v04.xyz")
bx, by = utm.transform(b[:, 0], b[:, 1])
k = (bx > X0 - 1500) & (bx < X0 + LX + 1500) & (by > Y1 - LY - 1500) & (by < Y1 + 1500)
palermo = LinearNDInterpolator(np.c_[bx[k], by[k]], -b[k, 2])


def campiona(r, x, y):
    v = np.array([q[0] for q in r.sample(np.c_[x, y])], float)
    v[v == r.nodata] = np.nan
    return v


with rio.open(SITO / "dati/geotiff/profondita_laguna.tif") as r:
    l = pd.read_csv(SITO / "dati/profondita/profondita_laser.csv")
    lx, ly = utm.transform(l.lon.values, l.lat.values)
    d = l.profondita_m.values - palermo(lx, ly)
    s = campiona(r, lx, ly)
    ok = np.isfinite(d)
    SCARTO = float(np.nanmedian(d))
    print(
        "laser contro Palermo: %d punti, scarto mediano %.2f m, errore medio tolto lo scarto %.2f m; contro la mappa da satellite %.2f m"
        % (ok.sum(), SCARTO, np.nanmean(np.abs(d - SCARTO)), np.nanmean(np.abs(l.profondita_m.values - s)))
    )
    sat = campiona(r, X.ravel(), Y.ravel()).reshape(X.shape)
pal = palermo(X, Y) + SCARTO
c = gpd.read_file(SITO / "strumenti/costa.geojson").to_crs(32633).set_index("nome").geometry
dentro = lambda g: geometry_mask([g], X.shape, T, invert=True)
acqua = dentro(c["mare"].union(c["laguna"]).buffer(3))
laguna = dentro(c["laguna"].buffer(3))
if nome == "palermo":
    z = np.where(acqua, pal, np.nan)
else:
    peso = np.clip(distance_transform_edt(np.isfinite(sat)) * P / 60.0, 0, 1) * np.isfinite(sat)
    z = np.where(acqua, peso * np.nan_to_num(sat) + (1 - peso) * pal, np.nan)
z = np.where(acqua, np.clip(z, 0.05, 12.0), np.nan)
# ad est delle saline e nei bacini chiusi non c'e' laguna: si tiene solo l'acqua collegata alla laguna, senza i fili d'acqua larghi una cella
lb, _ = label(np.isfinite(z))
z[lb != np.bincount(lb[laguna & np.isfinite(z)]).argmax()] = np.nan
if not nome:
    with rio.open(
        QUI / "ingressi/fondale_10m.tif",
        "w",
        driver="GTiff",
        height=H,
        width=W,
        count=1,
        dtype="float32",
        crs="EPSG:32633",
        transform=T,
        nodata=-9999,
        compress="deflate",
        predictor=3,
    ) as o:
        o.write(np.where(np.isfinite(z), z, -9999).astype("f4"), 1)
        o.update_tags(
            unita="metri sotto il livello medio",
            fonti="Open Stagnone (Sentinel-2 e ICESat-2); Universita' di Palermo, 10.5281/zenodo.25524111",
            licenza="CC BY 4.0",
        )
# --- celle di calcolo di 50 m: ognuna ricorda i suoi 25 quadrati da 10 m, cosi' un canalino stretto porta comunque la sua acqua
k = int(PASSO / P)
n, m = H // k, W // k
q = z[: n * k, : m * k].reshape(n, k, m, k).transpose(0, 2, 1, 3).reshape(n, m, k * k)
quota = np.isfinite(q).mean(2)
med = np.where(quota > 0, np.nansum(q, 2) / np.maximum(np.isfinite(q).sum(2), 1), 0.0)
gx, gy = X0 + PASSO * (np.arange(m) + 0.5), Y1 - PASSO * (np.arange(n) + 0.5)
GX, GY = np.meshgrid(gx, gy)
lag = laguna[: n * k, : m * k].reshape(n, k, m, k).mean((1, 3)) >= 0.5
bagnate = quota >= 0.5
# mare aperto: fondo oltre TETTO, il bordo del riquadro, e le strisce di mare a ovest di Isola Lunga e lungo la costa, che non toccano le bocche
fuori = bagnate & ~lag
mare = fuori & (
    (med > TETTO)
    | (GX < X0 + PASSO)
    | (GY > Y1 - PASSO)
    | (GY < Y1 - LY + PASSO)
    | ((GY > 4191900) & (GY < 4197600))
    | ((GY >= 4197600) & (GX < 275700))
    | ((GY > 4198800) & (GX > 277000))
    | (GY < 4187600)
)
lb, _ = label(bagnate & ~mare)
vivo = lb == np.bincount(lb[lag & bagnate & ~mare]).argmax()
vic = np.zeros_like(vivo)
vic[1:] |= vivo[:-1]
vic[:-1] |= vivo[1:]
vic[:, 1:] |= vivo[:, :-1]
vic[:, :-1] |= vivo[:, 1:]
bordo = mare & vic
acqua_g = vivo | bordo
nord = bordo & (GY > 4195000)
sud = bordo & ~nord
D = np.where(acqua_g, np.minimum(med, TETTO), 0.0)
sett = gpd.read_file(SITO / "dati/temperatura/settori.geojson").to_crs(32633).set_index("id").geometry
TG = Affine(PASSO, 0, X0, 0, -PASSO, Y1)
S = {
    f"s_{i}": geometry_mask([sett[i]], (n, m), TG, invert=True) & vivo & lag
    for i in ("bocca_nord", "nord", "centro", "soglia", "sud", "laguna")
}
np.savez_compressed(
    QUI / f"ingressi/griglia_50m{'_' + nome if nome else ''}.npz",
    x=gx,
    y=gy,
    passo=PASSO,
    profondita=D.astype("f4"),
    sotto=np.where(acqua_g[..., None], np.minimum(q, TETTO), np.nan).astype("f4"),
    acqua=acqua_g,
    laguna=vivo & lag,
    bordo_nord=nord,
    bordo_sud=sud,
    **S,
)
print(
    f"celle da {PASSO:.0f} m: {acqua_g.sum()} d'acqua, {(vivo & lag).sum()} in laguna ({(vivo & lag).sum() * PASSO ** 2 / 1e6:.1f} km2), bordo nord {nord.sum()}, sud {sud.sum()} | fondo medio in laguna {D[vivo & lag].mean():.2f} m, massimo {D.max():.1f}; volume {D[vivo & lag].sum() * PASSO ** 2 / 1e6:.1f} milioni di m3"
)
print({i[2:]: (int(v.sum()), round(float(D[v].mean()), 2)) for i, v in S.items()})
