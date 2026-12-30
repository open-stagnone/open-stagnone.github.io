/* Analisi delle profondita'. La mappa e' stimata dai colori di Sentinel-2 e tarata sul laser di ICESat-2: qui si vede quanta
   acqua c'e' in ogni settore e, lungo ogni passaggio del laser, quanto stima e misura si somigliano. Toccando un punto del
   laser si sceglie il suo profilo, toccando altrove si legge la mappa. */

import { $, $$, annuncia, avviso, esc, leggi, num } from './comuni.js';
import { mediana, posto } from './calcoli.js';
import { profiloDelFondo } from './grafici.js';
import { mappa } from './mappa.js';
import { sezione } from './pannello.js';
import { altraLegenda, legenda } from './schede.js';
import { primoNome, strato, valore } from './strati.js';

const LARGO = 0.1; // chilometri: gli altri passaggi si confrontano se corrono cosi' vicini
const CLASSI = [
  ['Meno di 0,5 m', 0.25],
  ['0,5–1', 0.75],
  ['1–1,5', 1.25],
  ['1,5–2', 1.75],
  ['Oltre 2 m', 2.5],
]; // le stesse di prepara_batimetria.py, con la profondita' che da' il colore
const LIVELLI = ['profili-largo', 'profili-mappa', 'profili-mare', 'profili-settore', 'profili-tutti', 'profili-alone', 'profili-scelto', 'profili-qui'];
const VUOTA = { type: 'FeatureCollection', features: [] };

let dati, // elenco dei profili e misure ripetute
  stima, // errori della mappa e quanta acqua c'e' in ogni settore
  punti, // tutti i tratti da 10 metri, come sulla mappa, con la stima del satellite nello stesso posto
  scelto = null, // il nome breve del profilo, com'e' nell'indirizzo
  attivi = false;

export const statoProfili = () => ({ profilo: scelto });

async function carica() {
  if (dati) return;
  const [d, g, m, mare, largo] = await Promise.all([
    leggi('dati/profondita/profili.json'),
    leggi('dati/profondita/profondita_laser.geojson'),
    leggi('dati/profondita/mappa.json'),
    leggi('dati/profondita/mare.json'),
    leggi('dati/profondita/largo.json'),
  ]);
  punti = g.features.map(({ properties: p, geometry: { coordinates } }, i) => ({
    ...p,
    lng: coordinates[0],
    lat: coordinates[1],
    stima: m.stime[i],
  }));
  stima = m;
  dati = { ...d, tracce: g };
  fuori(mare, largo);
}

const metri = (v, decimali = 2) => `${num(v, decimali)} m`;

/* Il colore di una profondita', dalla stessa scala della mappa. */
function tinta(v) {
  const scala = strato('batimetria').legenda,
    { colori } = scala,
    x = posto(v, scala) * (colori.length - 1),
    i = Math.min(colori.length - 2, Math.floor(x)),
    rgb = (c) => [1, 3, 5].map((k) => parseInt(c.slice(k, k + 2), 16)),
    [a, b] = [rgb(colori[i]), rgb(colori[i + 1])];
  return `rgb(${a.map((n, k) => Math.round(n + (b[k] - n) * (x - i))).join(' ')})`;
}

/* ---------- il mare ---------- */

function fuori({ km2, massima, giorni, errore: e, laser }, largo) {
  $('#p-fuori').innerHTML = [
    ['Vicino a riva', `${num(km2, 1)} km²`, `quasi tutto sotto i ${num(massima)} metri, da ${giorni} giorni limpidi. Qui conta la luce rossa`],
    ['Errore medio, riva', `${e.medio_cm} cm`, `RMSE ${e.rmse_cm} cm, r ${num(e.r, 2)}, su ${num(e.tratti)} misure del laser in ${e.zone} zone escluse a turno`],
    ['Laser, ripetuto', `${laser.ripetute_cm} cm`, 'differenza tipica fra date diverse nello stesso punto: la mappa non può fare molto meglio'],
    ['Al largo, fino a 25 m', `${num(largo.km2)} km²`, 'dal blu e dal verde, tarati sui rilievi raccolti da EMODnet'],
    ['Errore medio, largo', `${num(largo.fino_a_20, 1)} m`, `fra 5 e 20 metri, ${num(largo.da_20_a_25, 1)} fra 20 e 25, su rilievi mai visti. Contro ${num(largo.laser.tratti)} misure del laser, ${largo.laser.medio_cm} cm`],
  ]
    .map(([che, quanto, come]) => `<div><dt>${che}</dt><dd>${quanto}<small>${esc(come)}</small></dd></div>`)
    .join('');
}

/* ---------- tutta la laguna ---------- */

function insieme() {
  const [tutta] = stima.bacini,
    { medio_cm, zone } = stima.errore;
  $('#p-insieme').innerHTML =
    `<p><b>${metri(tutta.media, 1)}</b><span>profondità media della laguna, circa ${num(tutta.volume, 1)} milioni di metri cubi d'acqua</span></p>
    <p>La mappa sbaglia in media di ${medio_cm} centimetri, misurati in ${zone} zone escluse a turno dalla taratura.</p>`;
  $('#p-settori').innerHTML =
    `<thead><tr><th scope="col">Settore</th><th scope="col" aria-label="Quote per profondità"></th><th scope="col">Media</th><th scope="col">Mln m³</th></tr></thead><tbody>${stima.bacini
      .map(
        (b) =>
          `<tr${b.id === 'laguna' ? ' class="totale"' : ''}><th scope="row"><button data-settore="${b.id}" aria-pressed="false">${esc(b.nome)}</button></th><td><span class="quote" role="img" aria-label="${esc(CLASSI.map(([nome], i) => `${nome}: ${b.quote[i]}%`).join(', '))}">${b.quote
            .map(
              (q, i) =>
                q &&
                `<i style="flex-grow:${q};background:${tinta(CLASSI[i][1])}" title="${esc(CLASSI[i][0])}: ${q}%"></i>`,
            )
            .filter(Boolean)
            .join('')}</span></td><td>${metri(b.media, 1)}</td><td>${num(b.volume, 1)}</td></tr>`,
      )
      .join('')}</tbody>`;
  $('#p-classi').innerHTML = CLASSI.map(
    ([nome, v]) => `<li><i class="casella" style="background:${tinta(v)}"></i>${esc(nome)}</li>`,
  ).join('');
  const soglia = (v) => String(v).replace('.', ',');
  $('#p-fasce').textContent = stima.fasce
    .map(([da, a, cm], i, tutte) =>
      i === 0
        ? `${cm} centimetri sotto ${soglia(a)} metri`
        : i === tutte.length - 1
          ? `${cm} oltre i ${soglia(da)}`
          : `${cm} fra ${soglia(da)} e ${soglia(a)}`,
    )
    .join(', ');
}

/* Il contorno del settore scelto nella tabella. Un secondo tocco lo toglie. */
function segnaSettore(id) {
  const righe = [...$$('#p-settori [data-settore]')],
    gia = righe.find((b) => b.getAttribute('aria-pressed') === 'true')?.dataset.settore,
    ora = id === gia ? null : id;
  righe.forEach((b) => b.setAttribute('aria-pressed', b.dataset.settore === ora));
  if (mappa.getLayer('profili-settore')) mappa.setFilter('profili-settore', ['==', ['get', 'id'], ora || '']);
}

/* ---------- un passaggio del laser ---------- */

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
    con = suoi.filter((q) => q.stima !== null),
    errore = Math.round((con.reduce((s, q) => s + Math.abs(q.stima - q.p), 0) / con.length) * 100),
    { confronti, mediana_cm, p90_cm } = dati.ripetute;
  $('#p-numeri').innerHTML =
    voce(
      'Mediana',
      `${metri(p.mediana, 1)}<small>Alle ${esc(p.ora)} UTC l'acqua era ${scarto ? quanto(scarto) : 'al'} livello tipico. Le profondità sono già riportate a quel livello.</small>`,
    ) +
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
      'Errore della mappa',
      `${errore} cm in media lungo questo profilo<small>La stima di ogni zona è fatta con una taratura che non l'ha mai vista.</small>`,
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
        testo: `Laser ${metri(q.p)}${q.stima === null ? '' : `, satellite ${metri(q.stima)}`}`,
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
    { credito } = strato('batimetria'),
    colore = ['interpolate', ['linear'], ['get', 'p'], ...gradi.flat()],
    raggio = (r) => ['interpolate', ['exponential', 1.6], ['zoom'], 11, r, 14, r * 2, 17, r * 4],
    sotto = primoNome();
  mappa.addSource('profili-settore', {
    type: 'geojson',
    data: 'dati/temperatura/settori.geojson',
    attribution: credito,
  });
  mappa.addSource('profili', { type: 'geojson', data: dati.tracce });
  mappa.addSource('profili-qui', { type: 'geojson', data: VUOTA });
  /* Il largo, la laguna e il mare vicino a riva, con la stessa scala di colori: dove si toccano una sfuma nell'altra. */
  for (const [id, quale] of [
    ['profili-largo', 'batimetria_largo'],
    ['profili-mappa', 'batimetria'],
    ['profili-mare', 'batimetria_mare'],
  ]) {
    const { file, angoli } = strato(quale);
    mappa.addSource(id, { type: 'image', url: file, coordinates: angoli });
    mappa.addLayer(
      { id, type: 'raster', source: id, paint: { 'raster-opacity': 0.92, 'raster-fade-duration': 0 } },
      sotto,
    );
  }
  mappa.addLayer(
    {
      id: 'profili-settore',
      type: 'line',
      source: 'profili-settore',
      paint: { 'line-color': '#ffffff', 'line-width': 3.5 },
      filter: ['==', ['get', 'id'], ''],
    },
    sotto,
  );
  mappa.addLayer(
    {
      id: 'profili-tutti',
      type: 'circle',
      source: 'profili',
      paint: {
        'circle-color': colore,
        'circle-radius': raggio(1.7),
        'circle-stroke-color': '#0a2c33',
        'circle-stroke-opacity': 0.5,
        'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 12, 0.35, 14, 0.8],
      },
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

/* Un tocco sulla mappa sceglie il profilo piu' vicino, se ce n'e' uno sotto il dito; altrimenti legge la stima. */
export async function toccoProfili(dove) {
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
  if (!vicino) {
    let v = null;
    for (const quale of ['batimetria_mare', 'batimetria', 'batimetria_largo']) v ||= await valore(strato(quale), dove);
    return avviso(
      v
        ? `Qui circa ${metri(v.valore, 1)} d’acqua, più o meno ${metri(v.dubbio, 1)}, stimati dal satellite.`
        : 'Qui non c’è una stima: la mappa arriva fino a 25 metri di profondità.',
    );
  }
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
  insieme();
  $('#p-giorni').textContent = stima.giorni;
  $('#p-quanti').textContent = num(dati.tratti);
  $('#p-date').textContent = dati.date;
  $('#p-livello').textContent = num(Math.abs(dati.livello), 2);
  $('#p-profilo').innerHTML = [...dati.profili]
    .reverse()
    .map((p) => `<option value="${esc(p.id)}">${esc(p.nome)}</option>`)
    .join('');
  if (!dati.profili.some((p) => p.id === scelto)) scelto = [...dati.profili].sort((a, b) => b.tratti - a.tratti)[0].id;
  creaLivelli();
  segnaSettore(null);
  vedi(true);
  altraLegenda(
    'analisi',
    `<section><h2>Batimetria da satellite</h2>${legenda(strato('batimetria'))}<p class="nota">I puntini sono le misure del laser.</p></section>`,
  );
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
  $('#p-settori').onclick = (e) => {
    const b = e.target.closest('[data-settore]');
    if (b) segnaSettore(b.dataset.settore);
  };
  let larga = 0;
  new ResizeObserver(([{ contentRect }]) => {
    const nuova = Math.round(contentRect.width);
    if (nuova && nuova !== larga) requestAnimationFrame(disegna);
    larga = nuova;
  }).observe($('#p-grafico'));
}
