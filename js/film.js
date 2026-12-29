/* Le immagini di tutte le estati stanno in un file solo, una accanto all'altra. Si disegnano su una tela posata sulla mappa, con
   il bordo che si scioglie nello sfondo; da un'estate all'altra si passa sfumando. */

import { calmo } from './comuni.js';
import { mappa } from './mappa.js';

const BORDO = 26; // punti da 10 metri: sul bordo l'immagine si scioglie nello sfondo
const FUSIONE = 240; // millesimi di secondo per passare da un'immagine alla successiva

export async function leggiFoglio(d) {
  const foglio = new Image();
  foglio.src = d.file;
  await foglio.decode();
  return foglio;
}

/* Crea il livello `id` sotto il livello `sotto` e restituisce la funzione che mostra l'estate numero k. */
export function creaFilm(id, { largo, alto, colonne, angoli }, foglio, sotto) {
  const nuova = () => Object.assign(document.createElement('canvas'), { width: largo, height: alto }),
    tela = nuova(),
    maschera = nuova(),
    m = maschera.getContext('2d'),
    punti = m.createImageData(largo, alto);
  for (let y = 0; y < alto; y++)
    for (let x = 0; x < largo; x++) {
      const t = Math.min(1, Math.min(x, y, largo - 1 - x, alto - 1 - y) / BORDO);
      punti.data[(y * largo + x) * 4 + 3] = 255 * t * t * (3 - 2 * t);
    }
  m.putImageData(punti, 0, 0);
  mappa.addSource(id, { type: 'canvas', canvas: tela, coordinates: angoli, animate: false });
  mappa.addLayer(
    { id, type: 'raster', source: id, paint: { 'raster-fade-duration': 0, 'raster-resampling': 'linear' } },
    sotto,
  );

  function posa(da, a, quanto) {
    const c = tela.getContext('2d'),
      metti = (k, opaca) => {
        c.globalAlpha = opaca;
        c.drawImage(foglio, (k % colonne) * largo, Math.floor(k / colonne) * alto, largo, alto, 0, 0, largo, alto);
      };
    c.globalCompositeOperation = 'source-over';
    metti(da, 1);
    if (quanto > 0) metti(a, quanto);
    c.globalAlpha = 1;
    c.globalCompositeOperation = 'destination-in';
    c.drawImage(maschera, 0, 0);
    const sorgente = mappa.getSource(id);
    sorgente?.play();
    sorgente?.pause();
  }

  let mostrata = null,
    disegno = 0;
  return (k) => {
    const vecchia = mostrata ?? k,
      mio = ++disegno,
      inizio = performance.now();
    mostrata = k;
    const avanti = (ora) => {
      if (mio !== disegno) return;
      const t = calmo || vecchia === k ? 1 : Math.min(1, (ora - inizio) / FUSIONE);
      posa(vecchia, k, t);
      if (t < 1) requestAnimationFrame(avanti);
    };
    requestAnimationFrame(avanti);
  };
}
