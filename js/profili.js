/* Analisi delle profondita': i profili del fondo misurati dal laser ICESat-2. Sulla mappa si vede dove passano; toccando un
   punto si sceglie il suo profilo, scorrendo il grafico si vede il posto sulla mappa. */

import { $, annuncia, avviso, esc, leggi, num } from './comuni.js';
import { mediana } from './calcoli.js';
import { profiloDelFondo } from './grafici.js';
import { mappa } from './mappa.js';
import { sezione } from './pannello.js';
import { altraLegenda, legenda } from './schede.js';
import { primoNome, strato } from './strati.js';

const LARGO = 0.1; // chilometri: gli altri passaggi si confrontano se corrono cosi' vicini
const LIVELLI = ['profili-tutti', 'profili-alone', 'profili-scelto', 'profili-qui'];
const VUOTA = { type: 'FeatureCollection', features: [] };

let dati, // elenco dei profili e misure ripetute
  punti, // tutti i tratti da 10 metri, come sulla mappa
  scelto = null, // il nome breve del profilo, com'e' nell'indirizzo
  attivi = false;

export const statoProfili = () => ({ profilo: scelto });

async function carica() {
  if (dati) return;
  const [d, g] = await Promise.all([
    leggi('dati/profondita/profili.json'),
    leggi('dati/profondita/profondita_laser.geojson'),
  ]);
  punti = g.features.map(({ properties: p, geometry: { coordinates } }) => ({
    ...p,
    lng: coordinates[0],
    lat: coordinates[1],
  }));
  dati = { ...d, mappa: g };
}

const metri = (v, decimali = 2) => `${num(v, decimali)} m`;

/* Le tracce sono quasi dritte: una retta basta a dire quanto dista ogni altro punto da quella scelta. */
function vicini(suoi, k) {
  const n = suoi.length,
    media = (f) => suoi.reduce((s, p) => s + f(p), 0) / n,
    [x, y] = [media((p) => p.da), media((p) => p.lng)],
    pendenza = media((p) => (p.da - x) * (p.lng - y)) / media((p) => (p.da - x) ** 2),
    [primo, ultimo] = [suoi[0].da, suoi.at(-1).da];
  return punti.filter(
    (p) => p.k !== k && p.da >= primo && p.da <= ultimo && Math.abs(p.lng - (y + pendenza * (p.da - x))) * 87.8 < LARGO,
  );
}

function racconta(p, suoi) {
  const scarto = Math.round((p.livello - dati.livello) * 100),
    quanto = (v) => `${Math.abs(v)} centimetri ${v > 0 ? 'sopra' : 'sotto'} il`,
    meta = (dove) => {
      const v = suoi.filter(dove).map((q) => q.p);
      return v.length >= 4 ? metri(mediana(v), 1) : v.length ? 'Troppo poche misure' : 'Non ci passa';
    },
    voce = (che, valore) => `<div><dt>${che}</dt><dd>${valore}</dd></div>`,
    { confronti, mediana_cm, p90_cm } = dati.ripetute;
  $('#p-ultimo').innerHTML = `<p><b>${metri(p.mediana, 1)}</b><span>profondità mediana lungo questo profilo</span></p>
    <p>Alle ${esc(p.ora)} UTC. L'acqua quel giorno era ${scarto ? quanto(scarto) : 'al'} livello tipico: le profondità sono già riportate a quel livello.</p>`;
  $('#p-numeri').innerHTML =
    voce(
      'Bacino sud',
      meta((q) => q.da < -200),
    ) +
    voce(
      'Barriera',
      meta((q) => Math.abs(q.da) <= 60),
    ) +
    voce(
      'Bacino nord',
      meta((q) => q.da > 200),
    ) +
    voce(
      'Misure ripetute',
      `${mediana_cm} cm di differenza tipica<small>Dove passaggi di giorni diversi cadono entro 15 metri: ${num(confronti)} confronti, nove su dieci sotto i ${p90_cm} cm.</small>`,
    );
}

function disegna() {
  if (!dati || !attivi) return;
  const k = dati.profili.findIndex((p) => p.id === scelto),
    p = dati.profili[k],
    suoi = punti.filter((q) => q.k === k).sort((a, b) => a.da - b.da);
  $('#p-profilo').value = scelto;
  racconta(p, suoi);
  profiloDelFondo(
    $('#p-grafico'),
    {
      punti: suoi.map((q) => ({
        ...q,
        testo: `${metri(q.p)}, ${q.da < 0 ? 'bacino sud' : 'bacino nord'}, a ${num(Math.abs(q.da))} m dalla barriera`,
      })),
      altri: vicini(suoi, k),
      etichetta: esc(`Profilo del fondo da sud a nord, ${p.nome}: profondità mediana ${metri(p.mediana, 1)}`),
    },
    (q) => mappa.getSource('profili-qui')?.setData(q ? luogo(q) : VUOTA),
  );
  for (const id of ['profili-alone', 'profili-scelto'])
    if (mappa.getLayer(id)) mappa.setFilter(id, ['==', ['get', 'k'], k]);
  annuncia('stato');
}

const luogo = ({ lng, lat }) => ({
  type: 'Feature',
  properties: {},
  geometry: { type: 'Point', coordinates: [lng, lat] },
});

function creaLivelli() {
  if (mappa.getSource('profili')) return;
  const { gradi } = strato('profondita').stile,
    colore = ['interpolate', ['linear'], ['get', 'p'], ...gradi.flat()],
    raggio = (r) => ['interpolate', ['exponential', 1.6], ['zoom'], 11, r, 14, r * 2, 17, r * 4],
    sotto = primoNome();
  mappa.addSource('profili', { type: 'geojson', data: dati.mappa, attribution: 'ICESat-2, NASA' });
  mappa.addSource('profili-qui', { type: 'geojson', data: VUOTA });
  mappa.addLayer(
    {
      id: 'profili-tutti',
      type: 'circle',
      source: 'profili',
      paint: { 'circle-color': colore, 'circle-radius': raggio(1.7), 'circle-opacity': 0.75 },
    },
    sotto,
  );
  /* Il profilo scelto ha un alone bianco continuo sotto i punti: da lontano resta una riga colorata. */
  for (const [id, paint] of [
    ['profili-alone', { 'circle-color': '#ffffff', 'circle-radius': raggio(4.2) }],
    ['profili-scelto', { 'circle-color': colore, 'circle-radius': raggio(2.6) }],
  ])
    mappa.addLayer({ id, type: 'circle', source: 'profili', filter: ['==', ['get', 'k'], -2], paint }, sotto);
  mappa.addLayer({
    id: 'profili-qui',
    type: 'circle',
    source: 'profili-qui',
    paint: {
      'circle-radius': 11,
      'circle-opacity': 0,
      'circle-stroke-color': '#ff7d98',
      'circle-stroke-width': 3.5,
    },
  });
}

const vedi = (si) =>
  LIVELLI.forEach((id) => mappa.getLayer(id) && mappa.setLayoutProperty(id, 'visibility', si ? 'visible' : 'none'));

/* Un tocco sulla mappa sceglie il profilo piu' vicino, se ce n'e' uno sotto il dito. */
export function toccoProfili(dove) {
  const { x, y } = mappa.project(dove),
    trovati = mappa.queryRenderedFeatures(
      [
        [x - 14, y - 14],
        [x + 14, y + 14],
      ],
      { layers: ['profili-tutti'] },
    ),
    distanza = (f) => {
      const q = mappa.project(f.geometry.coordinates);
      return Math.hypot(q.x - x, q.y - y);
    },
    vicino = trovati.filter((f) => f.properties.k >= 0).sort((a, b) => distanza(a) - distanza(b))[0];
  if (!vicino) return avviso('Qui il laser non è passato: tocca uno dei punti colorati.');
  scelto = dati.profili[vicino.properties.k].id;
  disegna();
}

export async function entraProfili() {
  attivi = true;
  try {
    await carica();
  } catch (errore) {
    console.error(errore);
    return avviso('Le profondità non sono disponibili.');
  }
  if (!attivi || sezione !== 'analisi') return;
  $('#p-quanti').textContent = num(dati.tratti);
  $('#p-date').textContent = dati.date;
  $('#p-livello').textContent = num(Math.abs(dati.livello), 2);
  $('#p-profilo').innerHTML = [...dati.profili]
    .reverse()
    .map((p) => `<option value="${esc(p.id)}">${esc(p.nome)}</option>`)
    .join('');
  if (!dati.profili.some((p) => p.id === scelto)) scelto = [...dati.profili].sort((a, b) => b.tratti - a.tratti)[0].id;
  creaLivelli();
  vedi(true);
  altraLegenda('analisi', `<section><h2>Profondità misurata</h2>${legenda(strato('profondita'))}</section>`);
  disegna();
}

export function esciProfili() {
  attivi = false;
  vedi(false);
  altraLegenda('analisi', '');
}

export function avviaProfili(profilo) {
  if (profilo) scelto = profilo;
  $('#p-profilo').onchange = (e) => {
    scelto = e.target.value;
    disegna();
  };
  let larga = 0;
  new ResizeObserver(([{ contentRect }]) => {
    const nuova = Math.round(contentRect.width);
    if (nuova && nuova !== larga) requestAnimationFrame(disegna);
    larga = nuova;
  }).observe($('#p-grafico'));
}
