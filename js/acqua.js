/* Le misure fatte in acqua: sale, temperatura e ossigeno nei sei punti di ARPA Sicilia, mese per mese. Dove una stazione del
   2005-2006 cade nello stesso posto si vede anche quella; per la temperatura si vede che cosa legge il satellite. */

import { $, $$, annuncia, avviso, esc, leggi, num } from './comuni.js';
import { mesePerMese } from './grafici.js';
import { mappa } from './mappa.js';
import { sezione } from './pannello.js';
import { altraLegenda, legenda } from './schede.js';

const MESI =
  'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split(' ');
const nel = (m) => `${MESI[m - 1][0] === 'a' ? 'ad' : 'a'} ${MESI[m - 1]}`;
const LIVELLI = ['acqua-scelto', 'acqua-punti', 'acqua-valori', 'acqua-nomi'];
const VUOTA = { type: 'FeatureCollection', features: [] };

/* Per ogni grandezza: nome, unita', decimali, colori della mappa e come si racconta un valore. */
const GRANDEZZE = {
  sale: {
    nome: 'Sale',
    unita: 'psu',
    decimali: 1,
    colori: ['#fdf0d5', '#f6cf8e', '#e39a4b', '#b5602a', '#6b2d13'],
    intervallo: [37, 51],
    tacche: [37, 44, 51],
    titolo: 'Salinità, psu: circa grammi di sale per chilo d’acqua',
    spiega: 'Salinità in psu: circa grammi di sale per chilo d’acqua.',
    rispetto: (v) => {
      const quota = Math.round((v / dati.mare - 1) * 100);
      return Math.abs(quota) < 3 ? 'Come il mare aperto' : `${Math.abs(quota)}% ${quota > 0 ? 'più' : 'meno'} salata del mare aperto`;
    },
  },
  temperatura: {
    nome: 'Temperatura',
    unita: '°C',
    decimali: 1,
    colori: ['#fbe9dd', '#f3bd9b', '#e5845a', '#bf4a2a', '#7d1f12'],
    intervallo: [11, 31],
    tacche: [11, 21, 31],
    titolo: 'Temperatura misurata in acqua, °C',
    spiega: 'Gradi letti dalla sonda in acqua e dal satellite sulla superficie.',
    rispetto: (v, p, m) => {
      const suoi = p.satellite.filter(([data]) => +data.slice(5, 7) === m).map(([, t]) => t);
      if (!suoi.length) return 'In questo mese nessun passaggio limpido del satellite';
      const t = suoi.reduce((a, b) => a + b, 0) / suoi.length;
      return `Il satellite, nello stesso mese: ${num(t, 1)} °C${suoi.length > 1 ? `, media di ${suoi.length} passaggi` : ''}`;
    },
  },
  ossigeno: {
    nome: 'Ossigeno',
    unita: '%',
    decimali: 0,
    colori: ['#e3f2ee', '#a9d6cb', '#57ab9f', '#1f7a74', '#0b3f4b'],
    intervallo: [80, 170],
    tacche: [80, 125, 170],
    titolo: 'Ossigeno disciolto, % della saturazione',
    spiega: 'Percento della saturazione: 100 è quanto ne tiene l’acqua ferma a contatto con l’aria.',
    rispetto: (v) =>
      v < SOSPETTO
        ? 'Valore isolato, probabile errore di misura'
        : v >= 100
          ? 'Sopra 100: di giorno piante e alghe ne producono più di quanto se ne consuma'
          : 'Appena sotto la saturazione',
  },
};
const SOSPETTO = 50; // percento: un valore solo cosi' basso, con gli altri punti normali, e' quasi certamente un errore
const dubbio = (v) => stato.grandezza === 'ossigeno' && v < SOSPETTO;
const giornoDi = (data) => (Date.parse(data) - Date.parse(`${data.slice(0, 4)}-01-01`)) / 864e5;

let dati,
  attiva = false;
const stato = { grandezza: 'sale', punto: 'SM05', mese: 7 };

export const statoAcqua = () => ({ grandezza: stato.grandezza, punto: stato.punto, mese: stato.mese });

const quello = () => dati.punti.find((p) => p.codice === stato.punto);
const scrivi = (v, g = GRANDEZZE[stato.grandezza]) => `${num(v, g.decimali)}${g.unita === '%' ? '' : ' '}${g.unita}`;

/* ---------- la mappa ---------- */

function tinta(v, { colori, intervallo: [basso, alto] }) {
  const x = Math.max(0, Math.min(1, (v - basso) / (alto - basso))) * (colori.length - 1),
    i = Math.min(colori.length - 2, Math.floor(x)),
    rgb = (c) => [1, 3, 5].map((k) => parseInt(c.slice(k, k + 2), 16)),
    [a, b] = [rgb(colori[i]), rgb(colori[i + 1])];
  return a.map((n, k) => Math.round(n + (b[k] - n) * (x - i)));
}

/* Da lontano, come sul telefono, i cerchi si rimpiccioliscono per non coprirsi. */
const secondoZoom = (piccolo, grande) => ['interpolate', ['linear'], ['zoom'], 11.2, piccolo, 12.4, grande];

function creaLivelli() {
  if (mappa.getSource('acqua')) return;
  mappa.addSource('acqua', { type: 'geojson', data: VUOTA, attribution: 'ARPA Sicilia' });
  mappa.addLayer({
    id: 'acqua-scelto',
    type: 'circle',
    source: 'acqua',
    filter: ['==', ['get', 'codice'], ''],
    paint: { 'circle-radius': secondoZoom(19, 26), 'circle-color': '#ff7d98' },
  });
  mappa.addLayer({
    id: 'acqua-punti',
    type: 'circle',
    source: 'acqua',
    paint: {
      'circle-radius': secondoZoom(14, 20),
      'circle-color': ['get', 'colore'],
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 2.5,
    },
  });
  mappa.addLayer({
    id: 'acqua-valori',
    type: 'symbol',
    source: 'acqua',
    layout: {
      'text-field': ['get', 'valore'],
      'text-font': ['Stagnone Bold'],
      'text-size': secondoZoom(11, 14),
      'text-allow-overlap': true,
      'text-ignore-placement': true,
    },
    paint: { 'text-color': ['get', 'scritta'] },
  });
  mappa.addLayer({
    id: 'acqua-nomi',
    type: 'symbol',
    source: 'acqua',
    layout: {
      'text-field': ['get', 'nome'],
      'text-font': ['Stagnone Bold'],
      'text-size': 13,
      'text-variable-anchor': ['left', 'right', 'top', 'bottom'],
      'text-radial-offset': secondoZoom(1.55, 2.05),
      'text-padding': 1,
    },
    paint: { 'text-color': '#0a2c33', 'text-halo-color': '#ffffff', 'text-halo-width': 1.8 },
  });
}

const vedi = (si) =>
  LIVELLI.forEach((id) => mappa.getLayer(id) && mappa.setLayoutProperty(id, 'visibility', si ? 'visible' : 'none'));

function sullaMappa() {
  const g = GRANDEZZE[stato.grandezza];
  mappa.getSource('acqua').setData({
    type: 'FeatureCollection',
    features: dati.punti.map((p) => {
      const v = p[stato.grandezza][stato.mese - 1],
        c = tinta(v, g),
        chiaro = c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11 > 140;
      return {
        type: 'Feature',
        properties: {
          codice: p.codice,
          nome: p.nome,
          valore: num(v, g.decimali),
          colore: `rgb(${c.join(',')})`,
          scritta: chiaro ? '#0a2c33' : '#ffffff',
        },
        geometry: { type: 'Point', coordinates: [p.lon, p.lat] },
      };
    }),
  });
  mappa.setFilter('acqua-scelto', ['==', ['get', 'codice'], stato.punto]);
  const [basso, , alto] = g.tacche,
    ultima = g.unita === '%' ? `${alto}%` : `${alto} ${g.unita}`;
  altraLegenda(
    'analisi',
    `<section><h2>${g.nome}, ${MESI[stato.mese - 1]} ${dati.anno}</h2>${legenda({
      legenda: {
        colori: g.colori,
        intervallo: g.intervallo,
        titolo: g.titolo,
        tacche: [
          [basso, String(basso)],
          [g.tacche[1], String(g.tacche[1])],
          [alto, ultima],
        ],
      },
    })}</section>`,
  );
}

/* ---------- numeri e testi ---------- */

const media = (v) => v.reduce((a, b) => a + b, 0) / v.length;
const anniPrima = ({ dal, al }) => `${dal.slice(0, 4)}–${al.slice(0, 4)}`;

function racconta(p) {
  const g = GRANDEZZE[stato.grandezza],
    valori = p[stato.grandezza],
    buoni = valori.filter((v) => !dubbio(v)),
    [alto, basso] = [Math.max(...buoni), Math.min(...buoni)],
    quando = (v) => nel(valori.indexOf(v) + 1),
    prima = dati.prima.punti[p.prima]?.[stato.grandezza],
    { confronti } = dati,
    voce = (che, valore, nota) => `<div><dt>${che}</dt><dd>${valore}${nota ? `<small>${nota}</small>` : ''}</dd></div>`,
    v = valori[stato.mese - 1];
  $('#q-dove').textContent = `${p.dove} Punto ${p.codice} di ARPA.`;
  $('#q-valore').innerHTML =
    `<p><b>${scrivi(v)}</b><span>${p.nome}, ${MESI[stato.mese - 1]} ${dati.anno}</span></p><p${dubbio(v) ? ' class="fuori"' : ''}>${g.rispetto(v, p, stato.mese)}</p>`;
  $('#q-spiega').textContent = g.spiega;
  let numeri =
    voce('Massimo', scrivi(alto), `Misurato ${quando(alto)}.`) + voce('Minimo', scrivi(basso), `Misurato ${quando(basso)}.`);
  if (stato.grandezza === 'sale') {
    numeri += voce(
      'In tutta la laguna',
      `${num(confronti.sale_medio, 1)} psu`,
      'Media di sei punti per dodici mesi. Vicino alle bocche resta più bassa; nel mezzo, d’estate, supera il mare di un terzo.',
    );
    if (prima)
      numeri += voce(
        'Vent’anni prima',
        `${conSegno(media(valori.map((x, i) => x - prima[i])))} psu in media`,
        `Dal ${anniPrima(dati.prima)} al ${dati.anno}, ${vicino(p)}. A luglio ${num(prima[6], 1)} allora, ${num(valori[6], 1)} nel ${dati.anno}.`,
      );
  }
  if (stato.grandezza === 'temperatura') {
    numeri += voce(
      'Satellite',
      `${conSegno(p.scarto)} °C in media`,
      `È quanto Landsat legge in più o in meno della sonda in questo punto. In tutti e sei: ${conSegno(confronti.medio)} °C, con un errore tipico di ${num(confronti.tipico, 1)}. Di ARPA si conosce il mese e non il giorno, quindi parte della differenza è solo tempo diverso.`,
    );
    numeri += voce(
      'Superficie e fondo',
      `Al massimo ${num(confronti.fondo, 1)} °C`,
      `Fra mezzo metro e un metro e mezzo, in due punti misurati per dodici mesi nel ${anniPrima(dati.prima)}. Con quelle condizioni l’acqua era rimescolata.`,
    );
    if (prima)
      numeri += voce(
        'Vent’anni prima',
        `${conSegno(media(valori.map((x, i) => x - prima[i])))} °C in media`,
        `Dal ${anniPrima(dati.prima)} al ${dati.anno}, ${vicino(p)}. Sono dodici giorni per parte: troppo pochi per parlare di una tendenza.`,
      );
  }
  if (stato.grandezza === 'ossigeno') {
    const tutte = dati.punti.flatMap((x) => x.ossigeno.map((v_, i) => ({ v: v_, punto: x, mese: i + 1 }))),
      buone = tutte.filter((x) => x.v >= SOSPETTO).map((x) => x.v),
      strana = tutte.find((x) => x.v < SOSPETTO),
      altre = strana && tutte.filter((x) => x.mese === strana.mese && x !== strana).map((x) => x.v);
    numeri += voce(
      'In tutta la laguna',
      `Da ${num(Math.min(...buone))} a ${num(Math.max(...buone))}%`,
      `${buone.length} misure su ${tutte.length}.${
        strana
          ? ` Resta fuori ${num(strana.v, 1)}% ${nel(strana.mese)}, punto ${strana.punto.nome}: è isolato, gli altri quel mese stavano sopra ${Math.floor(Math.min(...altre))}.`
          : ''
      }`,
    );
    numeri += voce(
      'Che cosa non dice',
      'La notte',
      'Le sonde si calano di solito di giorno, quando piante e alghe producono ossigeno. Il minimo arriva prima dell’alba, e d’estate può essere molto più basso.',
    );
  }
  $('#q-numeri').innerHTML = numeri;
}

const conSegno = (v) => {
  const x = Math.round(v * 10) / 10 || 0;
  return `${x > 0 ? '+' : ''}${num(x, 1)}`;
};
const vicino = (p) => {
  const { metri } = dati.prima.punti[p.prima];
  return metri < 100 ? 'nello stesso punto' : `a ${num(Math.round(metri / 50) * 50)} metri da qui`;
};

function chiave(p) {
  const prima = dati.prima.punti[p.prima]?.[stato.grandezza],
    voci = [
      ['passaggio', `${p.nome}, ${dati.anno}`],
      ['altri', 'Gli altri cinque punti'],
      ...(stato.grandezza === 'temperatura' ? [['foto', 'Satellite Landsat, stesso punto']] : []),
      ...(prima ? [['prima', `${anniPrima(dati.prima)}, ${vicino(p)}`]] : []),
      ...(stato.grandezza === 'sale' ? [['riferimento', `Mare aperto, circa ${dati.mare}`]] : []),
      ...(stato.grandezza === 'ossigeno' ? [['riferimento', 'Saturazione, 100%']] : []),
    ];
  $('#q-chiave').innerHTML = voci.map(([segno, testo]) => `<li><i class="${segno}"></i>${esc(testo)}</li>`).join('');
}

function tabella() {
  const g = GRANDEZZE[stato.grandezza];
  $('#q-tabella').innerHTML =
    `<thead><tr><th scope="col">Mese</th>${dati.punti.map((p) => `<th scope="col">${esc(p.nome)}</th>`).join('')}</tr></thead><tbody>${MESI.map(
      (m, i) =>
        `<tr><td>${m[0].toUpperCase()}${m.slice(1, 3)}</td>${dati.punti.map((p) => `<td>${num(p[stato.grandezza][i], g.decimali)}</td>`).join('')}</tr>`,
    ).join('')}</tbody>`;
}

/* ---------- pannello ---------- */

function disegna() {
  if (!dati || !attiva) return;
  const p = quello(),
    g = GRANDEZZE[stato.grandezza],
    prima = dati.prima.punti[p.prima];
  $$('#q-che button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.grandezza === stato.grandezza));
  $$('#q-punti button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.punto === stato.punto));
  $('#q-mese').value = stato.mese;
  racconta(p);
  chiave(p);
  tabella();
  mesePerMese(
    $('#q-grafico'),
    {
      valori: p[stato.grandezza],
      tutti: dati.punti.filter((x) => x !== p).map((x) => x[stato.grandezza]),
      prima: prima?.[stato.grandezza],
      satellite: stato.grandezza === 'temperatura' ? p.satellite.map(([data, t]) => [giornoDi(data), t]) : null,
      riferimento: { sale: dati.mare, ossigeno: 100 }[stato.grandezza],
      dubbio,
      mese: stato.mese,
      testo: (v, m) =>
        `${MESI[m - 1][0].toUpperCase()}${MESI[m - 1].slice(1)}: ${scrivi(v)}${dubbio(v) ? ', probabile errore' : ''}`,
      etichetta: esc(
        `${g.nome} a ${p.nome}, mese per mese nel ${dati.anno}: ${p[stato.grandezza].map((v, i) => `${MESI[i]} ${num(v, g.decimali)}`).join(', ')}`,
      ),
    },
    (mese) => cambia({ mese }),
  );
  annuncia('stato');
}

function cambia(nuovo) {
  Object.assign(stato, nuovo);
  disegna();
  sullaMappa();
}

/* ---------- entrare e uscire ---------- */

/* Un tocco sulla mappa sceglie il punto di misura sotto il dito. */
export function toccoAcqua(dove) {
  const { x, y } = mappa.project(dove),
    [vicino_] = mappa.queryRenderedFeatures(
      [
        [x - 8, y - 8],
        [x + 8, y + 8],
      ],
      { layers: ['acqua-punti'] },
    );
  if (!vicino_) return avviso('Tocca uno dei sei cerchi: le sonde sono scese lì.');
  cambia({ punto: vicino_.properties.codice });
}

export async function entraAcqua() {
  attiva = true;
  try {
    dati ||= await leggi('dati/acqua/acqua.json');
  } catch (errore) {
    console.error(errore);
    return avviso('Le misure in acqua non sono disponibili.');
  }
  if (!attiva || sezione !== 'analisi') return;
  if (!GRANDEZZE[stato.grandezza]) stato.grandezza = 'sale';
  if (!quello()) stato.punto = 'SM05';
  if (!(stato.mese >= 1 && stato.mese <= 12)) stato.mese = 7;
  $('#q-punti').innerHTML = dati.punti
    .map((p) => `<button data-punto="${p.codice}" aria-pressed="false">${esc(p.nome)}</button>`)
    .join('');
  creaLivelli();
  vedi(true);
  cambia({});
}

export function esciAcqua() {
  attiva = false;
  vedi(false);
  altraLegenda('analisi', '');
}

export function avviaAcqua({ grandezza, punto, mese } = {}) {
  Object.assign(stato, {
    ...(GRANDEZZE[grandezza] && { grandezza }),
    ...(punto && { punto }),
    ...(mese && { mese: Math.round(+mese) }),
  });
  $('#q-che').innerHTML = Object.entries(GRANDEZZE)
    .map(([id, g]) => `<button data-grandezza="${id}" aria-pressed="false">${g.nome}</button>`)
    .join('');
  $('#q-mese').innerHTML = MESI.map(
    (m, i) => `<option value="${i + 1}">${m[0].toUpperCase()}${m.slice(1)}</option>`,
  ).join('');
  $('#q-che').onclick = (e) => {
    const b = e.target.closest('button');
    if (b && dati) cambia({ grandezza: b.dataset.grandezza });
  };
  $('#q-punti').onclick = (e) => {
    const b = e.target.closest('button');
    if (b && dati) cambia({ punto: b.dataset.punto });
  };
  $('#q-mese').onchange = (e) => dati && cambia({ mese: +e.target.value });
  let larga = 0;
  new ResizeObserver(([{ contentRect }]) => {
    const nuova = Math.round(contentRect.width);
    if (nuova && nuova !== larga) requestAnimationFrame(disegna);
    larga = nuova;
  }).observe($('#q-grafico'));
}
