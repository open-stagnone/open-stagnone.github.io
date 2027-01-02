/* La costa esterna, da Birgi a Capo Lilibeo: dove la riva avanza e dove arretra dal 1984. La linea sulla mappa e' la riva di
   oggi, colorata secondo quanto si e' spostata; si tocca un punto e se ne legge la storia. Le immagini delle estati coprono solo
   il lato mare di Isola Lunga, dove cambia di piu'. Il cursore degli anni e' in riva.js. */

import { $, $$, avviso, esc, leggi, num } from './comuni.js';
import { campo, inInglese, traduciLuogoCosta, traduciSceltoCosta } from './lingua.js';
import { creaFilm, leggiFoglio } from './film.js';
import { costaNelTempo } from './grafici.js';
import { aggiornaFonte, inquadra, mappa } from './mappa.js';
import { altraLegenda, legenda } from './schede.js';
import { primoNome, strato } from './strati.js';

const LIVELLI = ['costa-estate', 'costa-bordo', 'costa-riva', 'costa-qui'];
const DITO = 24; // punti dello schermo entro cui un tocco sceglie la riva
const ATTORNO = [0.0105, 0.0083]; // gradi: circa novecento metri per parte
const DETTI = {
  avanza: 'La riva avanza verso il mare.',
  arretra: 'La riva arretra.',
  ferma: 'La riva è ferma: sotto i 10 metri non si può parlare di spostamento.',
  rotta: 'Il cordone di sabbia si è rotto e poi riformato.',
  incerta: 'Non si può dire se avanza o arretra: la tendenza o le foto aeree non lo confermano.',
};
const DETTI_EN = {
  avanza: 'The shoreline is advancing seaward.',
  arretra: 'The shoreline is retreating.',
  ferma: 'The shoreline is stable: under 10 metres cannot be called a shift.',
  rotta: 'The sand spit broke and later reformed.',
  incerta: 'Cannot tell whether it is advancing or retreating: the trend or aerial photos do not confirm it.',
};
const detto = (stato) => (inInglese() ? DETTI_EN[stato] : DETTI[stato]);
const PUNTA_LUNGA = 100; // metri: da qui si dice che la punta dell'isola si era allungata

let dati, // estati, punti, numeri e posto delle immagini
  punti, // per numero di taglio
  foglio,
  film,
  scelto = null;

export const statoCosta = () => ({ taglio: scelto });
export const estatiCosta = () => dati.estati.map(([anno]) => anno);

export async function caricaCosta() {
  if (dati) return;
  const d = await leggi('dati/riva/costa.json');
  foglio = await leggiFoglio(d.fotogrammi);
  punti = new Map(
    d.tagli.map(([taglio, luogo, lon, lat, stato, metri, velocita, serie, sentinel, foto]) => [
      taglio,
      { taglio, luogo, dove: [lon, lat], stato, metri, velocita, serie, sentinel, foto },
    ]),
  );
  dati = d;
}

/* ---------- la mappa ---------- */

export function aggiornaFonteCosta() {
  aggiornaFonte('costa', esc(campo(strato('costa'), 'credito')));
}

export function creaCosta() {
  if (mappa.getSource('costa')) return;
  const { stile, file } = strato('costa'),
    credito = campo(strato('costa'), 'credito'),
    sotto = primoNome(),
    colore = ['match', ['get', 'stato'], ...Object.entries(stile.classi).flat(), '#888888'],
    largo = (v) => ['interpolate', ['linear'], ['zoom'], 11, v * 0.7, 14, v, 17, v * 1.8];
  film = creaFilm('costa-estate', dati.fotogrammi, foglio, sotto);
  mappa.addSource('costa', { type: 'geojson', data: file, attribution: esc(credito) });
  mappa.addSource('costa-qui', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  for (const [id, larga, tinta, opaca] of [
    ['costa-bordo', 6, '#06202a', 0.6],
    ['costa-riva', 3.2, colore, 1],
  ])
    mappa.addLayer(
      {
        id,
        type: 'line',
        source: 'costa',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': tinta, 'line-opacity': opaca, 'line-width': largo(larga) },
      },
      sotto,
    );
  mappa.addLayer(
    {
      id: 'costa-qui',
      type: 'circle',
      source: 'costa-qui',
      paint: {
        'circle-radius': 8,
        'circle-color': colore,
        'circle-stroke-color': '#ffffff',
        'circle-stroke-width': 3,
      },
    },
    sotto,
  );
}

export const vediCosta = (si) =>
  LIVELLI.forEach((id) => mappa.getLayer(id) && mappa.setLayoutProperty(id, 'visibility', si ? 'visible' : 'none'));

/* All'inizio si vede tutto il lato mare di Isola Lunga; il punto scelto con un pulsante si guarda da vicino. */
export function guardaCosta(daVicino = true) {
  const { angoli } = dati.fotogrammi,
    { dove, luogo } = punti.get(scelto);
  if (!daVicino && luogo.startsWith('Isola Lunga')) return inquadra([angoli[3], angoli[1]]);
  const [dx, dy] = ATTORNO;
  inquadra([
    [dove[0] - dx, dove[1] - dy],
    [dove[0] + dx, dove[1] + dy],
  ]);
}

/* ---------- numeri e grafico ---------- */

const metri = (v) => `${num(Math.abs(v))} m`;
const verso = (v) =>
  inInglese() ? (v > 0 ? 'further seaward' : 'further landward') : v > 0 ? 'più al largo' : 'più verso terra';
const prime = () => `${dati.estati[0][0]}–${dati.estati[4][0]}`;

/* L'estate in cui la riva era piu' al largo o piu' verso terra. */
function estremo(serie, quale) {
  const v = quale(...serie.filter((x) => x !== null));
  return `${metri(v)} ${verso(v)} ${inInglese() ? 'in' : 'nel'} ${dati.estati[serie.indexOf(v)][0]}`;
}

/* Una frase sul punto scelto: per il cordone gli estremi, dove la riva si muove anche la velocita'. */
function giudizio({ stato, serie, velocita }) {
  const en = inInglese();
  if (stato === 'rotta')
    return en
      ? `${detto('rotta')} The shoreline was ${estremo(serie, Math.max)} and ${estremo(serie, Math.min)}.`
      : `${detto('rotta')} La riva è stata ${estremo(serie, Math.max)} e ${estremo(serie, Math.min)}.`;
  if (stato !== 'avanza' && stato !== 'arretra') return detto(stato);
  const [media, ...margini] = velocita.map(Math.abs);
  return en
    ? `${detto(stato)} On average ${num(media, 1)} m per year, between ${num(Math.min(...margini), 1)} and ${num(Math.max(...margini), 1)}.`
    : `${detto(stato)} In media ${num(media, 1)} m all'anno, fra ${num(Math.min(...margini), 1)} e ${num(Math.max(...margini), 1)}.`;
}

function numeri() {
  const en = inInglese(),
    { km, ettari, cordone, avanza_fino_a_m: fino, punta_sud_m: punta, birgi, controlli, verso_il_1950: carte } =
      dati.riassunto,
    voce = (che, valore, nota) => `<div><dt>${che}</dt><dd>${valore}<small>${nota}</small></dd></div>`,
    lunga = Object.values(km).reduce((a, b) => a + b, 0),
    [primo, ultimo] = [dati.estati[0][0], dati.estati.at(-1)[0]],
    [prima_, birgi_] = ['Isola Lunga, il cordone', 'Birgi'].map((l) => Math.round(carte.metri[l] / 10) * 10), // l'errore e' di 20 metri
    lunghe = dati.estati.map(([anno]) => anno).filter((_, i) => punta[i] >= PUNTA_LUNGA),
    fianco = [...punti.values()].filter((p) => p.luogo === 'Isola Lunga, punta sud' && p.stato === 'arretra'); // un taglio ogni 50 metri
  return (
    voce(
      en ? 'Whole coast' : 'Tutta la costa',
      en ? `Stable for ${num(km.ferma)} km of ${num(lunga)}` : `Ferma per ${num(km.ferma)} km su ${num(lunga)}`,
      en
        ? `Advancing along ${num(km.avanza, 1)} km and retreating along ${num(km.arretra, 1)} km. Along ${num(km.rotta, 0)} km a sand spit broke and reformed; for ${num(km.incerta, 1)} km it cannot be told. Breakwaters, harbours and Punta d'Alga are excluded.`
        : `Avanza per ${num(km.avanza, 1)} km e arretra per ${num(km.arretra, 1)}. Per ${num(km.rotta, 0)} km un cordone di sabbia si è rotto e riformato; per ${num(km.incerta, 1)} non si può dire. Moli, porti e Punta d'Alga sono esclusi.`,
    ) +
    voce(
      'Isola Lunga',
      en ? `About ${num(ettari[0])} more hectares of beach` : `Circa ${num(ettari[0])} ettari di spiaggia in più`,
      en
        ? `On the sea side, from ${primo}–${primo + 4} to ${ultimo - 4}–${ultimo}; between ${num(ettari[1])} and ${num(ettari[2])} depending on the summers chosen. The satellite does not distinguish sand from dead seagrass leaves, but aerial photos show rows of ridges, one per former shoreline.`
        : `Sul lato mare, dal ${primo}–${primo + 4} al ${ultimo - 4}–${ultimo}; fra ${num(ettari[1])} e ${num(ettari[2])} secondo le estati che si prendono. Il satellite non distingue la sabbia dalle foglie morte, ma nelle foto aeree si vedono file di creste, una per ogni vecchia riva.`,
    ) +
    voce(
      en ? 'The spit' : 'Il cordone',
      en ? `Disappeared in ${cordone.sparito}` : `Sparito nel ${cordone.sparito}`,
      en
        ? `At the north-west end of the island it enclosed a small marsh. It had reached ${metri(cordone.metri)} further seaward than in ${primo}; then the sea reached the inner shore. Since ${cordone.tornato} the shoreline has returned to where it was in ${primo}.`
        : `A nord-ovest dell'isola chiudeva una piccola palude. Era arrivato ${metri(cordone.metri)} più al largo del ${primo}; poi il mare ha raggiunto la riva interna. Dal ${cordone.tornato} la riva è di nuovo dov'era nel ${primo}.`,
    ) +
    voce(
      'Bocca Sud',
      en ? 'The tip of the island is stable' : 'La punta dell’isola è ferma',
      en
        ? `The advancing beach reaches within about ${metri(fino)} of the tip. Between ${lunghe[0]} and ${lunghe.at(-1)} the tip had lengthened up to ${metri(Math.max(...punta))}, then pulled back.${
            fianco.length
              ? ` On its seaward flank the shoreline retreated by about ${metri(Math.min(...fianco.map((p) => p.metri)))} over ${num(fianco.length * 50)} metres.`
              : ''
          }`
        : `La spiaggia che avanza arriva a circa ${metri(fino)} dalla punta. Fra il ${lunghe[0]} e il ${lunghe.at(-1)} la punta si era allungata fino a ${metri(Math.max(...punta))}, poi è tornata indietro.${
            fianco.length
              ? ` Sul suo lato verso il mare la riva è arretrata di circa ${metri(Math.min(...fianco.map((p) => p.metri)))} per ${num(fianco.length * 50)} metri.`
              : ''
          }`,
    ) +
    voce(
      'Birgi',
      en ? `Stable for ${num(birgi.ferma * 100)}%` : `Ferma per il ${num(birgi.ferma * 100)}%`,
      en
        ? `Along ${num(birgi.arretra_km, 1)} km, in ${num(birgi.tratti)} stretches, the shoreline retreated by about ${metri(birgi.arretra_m)}. The longest is ${esc(traduciLuogoCosta(birgi.piu_lungo).toLowerCase())}.`
        : `Per ${num(birgi.arretra_km, 1)} km, in ${num(birgi.tratti)} tratti, la riva è arretrata di circa ${metri(birgi.arretra_m)}. Il più lungo è ${esc(birgi.piu_lungo.toLowerCase())}.`,
    ) +
    voce(
      en ? 'Before satellites' : 'Prima dei satelliti',
      en ? 'The spit is absent on old maps' : 'Sulle carte il cordone non c’è',
      en
        ? `On IGM maps around 1950, the shoreline there is about ${metri(prima_)} ${verso(prima_)} than in ${prime()}; at Birgi it is about ${metri(birgi_)} ${verso(birgi_)}. Those maps are less accurate: along the rocky coast they are off by up to ${metri(carte.errore_m)}.`
        : `In quelle IGM, attorno al 1950, la riva lì è circa ${metri(prima_)} ${verso(prima_)} che nel ${prime()}; a Birgi invece è circa ${metri(birgi_)} ${verso(birgi_)}. Sono carte meno precise: sulla costa rocciosa sbagliano fino a ${metri(carte.errore_m)}.`,
    ) +
    voce(
      en ? 'Check' : 'Controllo',
      en
        ? `${num(controlli.foto_m)} metres difference from aerial photos`
        : `${num(controlli.foto_m)} metri di differenza dalle foto aeree`,
      en
        ? `Typical difference in shift between 1999 and 2019 against shorelines hand-drawn by ISPRA. Along the rocky coast, which cannot move, nine out of ten points stay within ${num(controlli.roccia_m)} metres.`
        : `È la differenza tipica sullo spostamento fra il 1999 e il 2019, contro le rive tracciate a mano da ISPRA. Sulla costa rocciosa, che non può muoversi, nove punti su dieci restano entro ${num(controlli.roccia_m)} metri.`,
    )
  );
}

function racconta(anno) {
  const en = inInglese(),
    p = punti.get(scelto),
    luogo = traduciLuogoCosta(p.luogo);
  $('#c-luogo').textContent = en
    ? `${luogo}. Transect ${p.taglio} in the table.`
    : `${luogo}. Nella tabella è il taglio ${p.taglio}.`;
  $('#c-insieme').innerHTML =
    `<p><b>${metri(p.metri)}</b><span>${
      p.metri
        ? `${verso(p.metri)} ${en ? 'than in' : 'che nel'}`
        : en
          ? 'difference from'
          : 'di differenza dal'
    } ${prime()}</span></p><p>${giudizio(p)}</p>`;
  const [, satelliti, immagini] = dati.estati.find(([a]) => a === anno),
    sat = en ? satelliti.replace(' e ', ' and ') : satelliti,
    qui = p.serie[anno - dati.estati[0][0]];
  $('#r-scena').textContent = en
    ? `${immagini} ${sat} images over Isola Lunga, between June and September. ` +
      (qui === null
        ? 'At the selected point the shoreline is not clearly visible that summer.'
        : qui
          ? `At the selected point the shoreline is ${metri(qui)} ${verso(qui)} than in ${prime()}.`
          : `At the selected point the shoreline is where it was in ${prime()}.`)
    : `${immagini} immagini di ${satelliti} su Isola Lunga, fra giugno e settembre. ` +
      (qui === null
        ? 'Nel punto scelto quell’estate la riva non si vede bene.'
        : qui
          ? `Nel punto scelto la riva è ${metri(qui)} ${verso(qui)} che nel ${prime()}.`
          : `Nel punto scelto la riva è dov'era nel ${prime()}.`);
  altraLegenda(
    'analisi',
    `<section><h2>${en ? 'The shoreline since' : 'La riva dal'} ${dati.estati[0][0]}</h2>${legenda(strato('costa'))}</section>`,
    `${en ? 'Summer' : 'Estate'} ${anno}, ${sat}`,
  );
}

/* Mostra l'estate e il punto scelti: immagine, segno sulla mappa, numeri e grafico. */
export function disegnaCosta(anno, scegliAnno) {
  if (!dati) return;
  const p = punti.get(scelto),
    primo = dati.estati[0][0];
  racconta(anno);
  $$('#c-dove button').forEach((b) => b.setAttribute('aria-pressed', +b.dataset.taglio === scelto));
  mappa.getSource('costa-qui')?.setData({
    type: 'Feature',
    properties: { stato: p.stato },
    geometry: { type: 'Point', coordinates: p.dove },
  });
  costaNelTempo(
    $('#c-grafico'),
    {
      primo,
      serie: p.serie,
      sentinel: p.sentinel,
      dal: dati.sentinel_dal,
      foto: p.foto.map((v, i) => [dati.foto[i], v]).filter(([, v]) => v !== null),
      anno,
      etichetta: esc(
        inInglese()
          ? `${traduciLuogoCosta(p.luogo)}: shoreline shift from ${primo} to ${dati.estati.at(-1)[0]}, in metres relative to the first five summers. Today ${metri(p.metri)} ${verso(p.metri)}. ${giudizio(p)}`
          : `${p.luogo}: spostamento della riva dal ${primo} al ${dati.estati.at(-1)[0]}, in metri rispetto alle prime cinque estati. Oggi ${metri(p.metri)} ${verso(p.metri)}. ${giudizio(p)}`,
      ),
    },
    scegliAnno,
  );
}

export const mostraEstate = (anno) => film?.(anno - dati.estati[0][0]);

/* ---------- scegliere un punto ---------- */

export function scegliPunto(taglio) {
  if (!punti.has(+taglio)) return false;
  scelto = +taglio;
  return true;
}

/* Il punto della riva piu' vicino al tocco, se e' abbastanza vicino. */
export function puntoToccato(dove) {
  const qui = mappa.project(dove);
  let vicino = null,
    meno = DITO;
  for (const p of punti.values()) {
    const { x, y } = mappa.project(p.dove),
      lontano = Math.hypot(x - qui.x, y - qui.y);
    if (lontano < meno) [vicino, meno] = [p.taglio, lontano];
  }
  if (vicino === null)
    avviso(
      inInglese()
        ? 'Tap the coloured shoreline to view the history of that point.'
        : 'Tocca la riva colorata per vedere la storia di quel punto.',
    );
  return vicino;
}

export function preparaCosta() {
  if (!punti.has(scelto)) scelto = Object.values(dati.scelti)[0];
  $('#c-dove').innerHTML = Object.entries(dati.scelti)
    .map(
      ([nome, taglio]) =>
        `<button data-taglio="${taglio}" aria-pressed="${taglio === scelto}">${esc(traduciSceltoCosta(nome))}</button>`,
    )
    .join('');
  $('#c-numeri').innerHTML = numeri();
}

export const ricordaTaglio = (taglio) => (scelto = +taglio || null);
