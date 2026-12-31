/* Le griglie di celle quadrate: dalla riga e colonna alle coordinate e ritorno, e il disegno come immagine sulla mappa.
   Le celle sono allineate a una proiezione in metri: sei coefficienti per verso bastano a passare a longitudine e latitudine. */

import { rgb } from './comuni.js';
import { catalogo, polinomio } from './strati.js';

/* Coordinate di un punto della griglia: 0, 0 e' l'angolo in alto a sinistra della prima cella. */
export function angoloDi({ nx, ny, lon, lat }, colonna, riga) {
  const [lon0, lat0] = catalogo.centro;
  return [
    lon0 + polinomio(lon, colonna - nx / 2, riga - ny / 2),
    lat0 + polinomio(lat, colonna - nx / 2, riga - ny / 2),
  ];
}

export const angoliDi = (g) => [[0, 0], [g.nx, 0], [g.nx, g.ny], [0, g.ny]].map(([c, r]) => angoloDi(g, c, r));

/* La cella sotto un punto della mappa, oppure niente se cade fuori. */
export function cellaDi({ nx, ny, col, riga }, { lng, lat }) {
  const [lon0, lat0] = catalogo.centro,
    c = Math.floor(polinomio(col, lng - lon0, lat - lat0)),
    r = Math.floor(polinomio(riga, lng - lon0, lat - lat0));
  return c < 0 || r < 0 || c >= nx || r >= ny ? null : { c, r };
}

/* Contorno di una cella, piu' un punto al centro per il cerchio che da lontano aiuta a trovarla. */
export const segnoDi = (g, { c, r }) => ({
  type: 'GeometryCollection',
  geometries: [
    { type: 'Point', coordinates: angoloDi(g, c + 0.5, r + 0.5) },
    {
      type: 'LineString',
      coordinates: [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]].map(([x, y]) => angoloDi(g, c + x, r + y)),
    },
  ],
});

/* Colore di un numero fra 0 e 1 lungo una scala. */
export function sfuma(colori, quanto) {
  const x = Math.max(0, Math.min(1, quanto)) * (colori.length - 1),
    i = Math.min(colori.length - 2, Math.floor(x)),
    [a, b] = [rgb(colori[i]), rgb(colori[i + 1])];
  return a.map((n, k) => n + (b[k] - n) * (x - i));
}

/* Immagine di una griglia: `pixel(cella)` restituisce rosso, verde, blu e opacita', oppure niente. Si ingrandisce sei volte,
   quattro se la griglia e' grande, con una sfocatura di mezza cella, che toglie i gradini lungo la riva. */
export const immagineDi = (g, pixel) => telaDi(g, pixel, g.nx * g.ny > 2e4 ? 4 : 6).toDataURL();

function telaDi({ nx, ny }, pixel, volte) {
  const piccola = new OffscreenCanvas(nx, ny),
    p = piccola.getContext('2d'),
    dati = p.createImageData(nx, ny);
  for (let k = 0; k < nx * ny; k++) {
    const colore = pixel(k);
    if (colore) dati.data.set(colore, k * 4);
  }
  p.putImageData(dati, 0, 0);
  const grande = document.createElement('canvas');
  [grande.width, grande.height] = [nx * volte, ny * volte];
  const g = grande.getContext('2d');
  g.imageSmoothingQuality = 'high';
  g.filter = `blur(${volte / 2}px)`;
  g.drawImage(piccola, 0, 0, grande.width, grande.height);
  return grande;
}

/* Due griglie in un'immagine sola: quella larga, con le celle piu' grandi, e sopra quella fitta. Le due stanno sulla stessa proiezione:
   `dove` dice a quante celle fitte dall'angolo della larga comincia l'altra. La fitta svanisce ai bordi e sotto si vede la larga. */
export function immagineDoppia(larga, pixelLarga, fitta, pixelFitta, dove) {
  const volte = 4,
    quante = larga.lato / fitta.lato,
    tela = telaDi(larga, pixelLarga, volte * quante),
    sopra = telaDi(fitta, pixelFitta, volte);
  tela.getContext('2d').drawImage(sopra, dove[0] * volte, dove[1] * volte);
  return tela.toDataURL();
}

/* Un'immagine trasparente di un punto: tiene il posto finche' non arriva quella vera. */
export const NIENTE = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';
export const VUOTA = { type: 'FeatureCollection', features: [] };
