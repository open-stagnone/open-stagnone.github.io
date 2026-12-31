/* I colori per chi e' daltonico. Una serie sola per tutti e tre i tipi, cosi' nessuno deve sapere quale ha: la tabella dei sostituti sta in
   strati.toml. Cambiano mappe, legende e grafici, mai i valori. La scelta resta per la prossima visita. */

import { $$, annuncia } from './comuni.js';
import { mappa } from './mappa.js';
import { catalogo } from './strati.js';

const RICORDO = 'open-stagnone-colori';
let accesa = false;

/* Un colore scritto nel codice, com'e' adesso. */
export const sostituto = (colore) => (accesa && catalogo.daltonici[colore]) || colore;

/* Lo stesso oggetto con i colori cambiati, a qualunque profondita' stiano. */
function scambia(cosa, tabella) {
  if (typeof cosa === 'string') return tabella[cosa] || cosa;
  if (Array.isArray(cosa)) return cosa.map((x) => scambia(x, tabella));
  if (cosa && typeof cosa === 'object')
    return Object.fromEntries(Object.entries(cosa).map(([k, v]) => [k, scambia(v, tabella)]));
  return cosa;
}

function cambia(si) {
  if (si === accesa) return;
  accesa = si;
  const coppie = Object.entries(catalogo.daltonici),
    tabella = Object.fromEntries(si ? coppie : coppie.map(([a, b]) => [b, a])),
    immagini = {};
  for (const s of catalogo.strati) {
    if (s.daltonici) {
      /* Le mappe a colori hanno gia' pronta la seconda immagine. */
      const altra = s.daltonici;
      immagini[s.file] = altra.file;
      s.daltonici = { file: s.file, colori: s.legenda.colori };
      s.file = altra.file;
      s.legenda.colori = altra.colori;
    } else {
      s.legenda = scambia(s.legenda, tabella);
      s.stile = scambia(s.stile, tabella);
    }
  }
  if (mappa) {
    const { sources, layers } = mappa.getStyle();
    for (const [id, { url }] of Object.entries(sources))
      if (immagini[url]) mappa.getSource(id).updateImage({ url: immagini[url] });
    for (const { id, paint } of layers)
      for (const [voce, valore] of Object.entries(paint || {})) {
        const nuovo = scambia(valore, tabella);
        if (JSON.stringify(nuovo) !== JSON.stringify(valore)) mappa.setPaintProperty(id, voce, nuovo);
      }
  }
  document.documentElement.dataset.colori = si ? 'daltonici' : '';
  $$('[data-tavolozza]').forEach((b) => b.setAttribute('aria-pressed', si));
  annuncia('tavolozza', si);
}

export function avviaColori() {
  let ricordo;
  try {
    ricordo = localStorage.getItem(RICORDO);
  } catch {
    /* senza memoria del browser si parte dai colori di sempre */
  }
  cambia(ricordo === 'daltonici');
  document.addEventListener('click', (e) => {
    if (!e.target.closest('[data-tavolozza]')) return;
    cambia(!accesa);
    try {
      localStorage.setItem(RICORDO, accesa ? 'daltonici' : 'normali');
    } catch {
      /* vale solo per questa visita */
    }
  });
}
