/* Le misure fatte in acqua: sale, temperatura e ossigeno nei sei punti di ARPA Sicilia, mese per mese. Dove una stazione del
   2005-2006 cade nello stesso posto si vede anche quella; per la temperatura si vede che cosa legge il satellite. */

import { $, $$, annuncia, ascolta, avviso, esc, leggi, num } from './comuni.js';
import { MESI, MESI_EN, inInglese, traduciAcquaPunto } from './lingua.js';
import { sostituto } from './colori.js';
import { mesePerMese } from './grafici.js';
import { VUOTA, sfuma } from './griglia.js';
import { mappa } from './mappa.js';
import { sezione } from './pannello.js';
import { altraLegenda, legenda } from './schede.js';

const mesi = () => (inInglese() ? MESI_EN : MESI);
const nel = (m) => {
  const nomeMese = mesi()[m - 1];
  return inInglese() ? `in ${nomeMese}` : `${nomeMese[0] === 'a' ? 'ad' : 'a'} ${nomeMese}`;
};
const LIVELLI = ['acqua-scelto', 'acqua-punti', 'acqua-valori', 'acqua-nomi'];

/* Per ogni grandezza: nome, unita', decimali, colori della mappa e come si racconta un valore. */
const GRANDEZZE = {
  sale: {
    nome: 'Sale',
    nome_en: 'Salinity',
    unita: 'psu',
    decimali: 1,
    colori: ['#fdf0d5', '#f6cf8e', '#e39a4b', '#b5602a', '#6b2d13'],
    intervallo: [37, 51],
    tacche: [37, 44, 51],
    titolo: 'Salinità, psu: circa grammi di sale per chilo d’acqua',
    titolo_en: 'Salinity, psu: roughly grams of salt per kilo of water',
    spiega: 'Salinità in psu: circa grammi di sale per chilo d’acqua.',
    spiega_en: 'Salinity in psu: roughly grams of salt per kilo of water.',
    rispetto: (v) => {
      const quota = Math.round((v / dati.mare - 1) * 100);
      if (inInglese()) {
        return Math.abs(quota) < 3
          ? 'Like the open sea'
          : `${Math.abs(quota)}% ${quota > 0 ? 'saltier' : 'less salty'} than the open sea`;
      }
      return Math.abs(quota) < 3
        ? 'Come il mare aperto'
        : `${Math.abs(quota)}% ${quota > 0 ? 'più' : 'meno'} salata del mare aperto`;
    },
  },
  temperatura: {
    nome: 'Temperatura',
    nome_en: 'Temperature',
    unita: '°C',
    decimali: 1,
    colori: ['#fbe9dd', '#f3bd9b', '#e5845a', '#bf4a2a', '#7d1f12'],
    intervallo: [11, 31],
    tacche: [11, 21, 31],
    titolo: 'Temperatura misurata in acqua, °C',
    titolo_en: 'Temperature measured in water, °C',
    spiega: 'Gradi letti dalla sonda in acqua e dal satellite sulla superficie.',
    spiega_en: 'Degrees measured by the probe in water and by the satellite at the surface.',
    rispetto: (v, p, m) => {
      const suoi = p.satellite.filter(([data]) => +data.slice(5, 7) === m).map(([, t]) => t);
      if (!suoi.length)
        return inInglese()
          ? 'No clear satellite pass in this month'
          : 'In questo mese nessun passaggio limpido del satellite';
      const t = suoi.reduce((a, b) => a + b, 0) / suoi.length;
      return inInglese()
        ? `Satellite, in the same month: ${num(t, 1)} °C${suoi.length > 1 ? `, average of ${suoi.length} passes` : ''}`
        : `Il satellite, nello stesso mese: ${num(t, 1)} °C${suoi.length > 1 ? `, media di ${suoi.length} passaggi` : ''}`;
    },
  },
  ossigeno: {
    nome: 'Ossigeno',
    nome_en: 'Oxygen',
    unita: '%',
    decimali: 0,
    colori: ['#e3f2ee', '#a9d6cb', '#57ab9f', '#1f7a74', '#0b3f4b'],
    intervallo: [80, 170],
    tacche: [80, 125, 170],
    titolo: 'Ossigeno disciolto, % della saturazione',
    titolo_en: 'Dissolved oxygen, % saturation',
    spiega: 'Percento della saturazione: 100 è quanto ne tiene l’acqua ferma a contatto con l’aria.',
    spiega_en: 'Percentage of saturation: 100 is what still water holds in contact with air.',
    rispetto: (v) =>
      inInglese()
        ? v < SOSPETTO
          ? 'Isolated reading, likely measurement error'
          : v >= 100
            ? 'Above 100: during the day plants and algae produce more than is consumed'
            : 'Just below saturation'
        : v < SOSPETTO
          ? 'Valore isolato, probabile errore di misura'
          : v >= 100
            ? 'Sopra 100: di giorno piante e alghe ne producono più di quanto se ne consuma'
            : 'Appena sotto la saturazione',
  },
};
const grandezza = (id = stato.grandezza) => {
  const g = GRANDEZZE[id];
  return {
    ...g,
    nome: inInglese() ? g.nome_en : g.nome,
    titolo: inInglese() ? g.titolo_en : g.titolo,
    spiega: inInglese() ? g.spiega_en : g.spiega,
  };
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

const tinta = (v, { colori, intervallo: [basso, alto] }) => sfuma(colori, (v - basso) / (alto - basso)).map(Math.round);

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
    paint: { 'circle-radius': secondoZoom(19, 26), 'circle-color': sostituto('#ff7d98') },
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
  const g = grandezza();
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
          nome: traduciAcquaPunto(p).nome,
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
    `<section><h2>${g.nome}, ${mesi()[stato.mese - 1]} ${dati.anno}</h2>${legenda({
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
  const en = inInglese(),
    loc = traduciAcquaPunto(p),
    g = grandezza(),
    valori = p[stato.grandezza],
    buoni = valori.filter((v) => !dubbio(v)),
    [alto, basso] = [Math.max(...buoni), Math.min(...buoni)],
    quando = (v) => nel(valori.indexOf(v) + 1),
    prima = dati.prima.punti[p.prima]?.[stato.grandezza],
    { confronti } = dati,
    voce = (che, valore, nota) => `<div><dt>${che}</dt><dd>${valore}${nota ? `<small>${nota}</small>` : ''}</dd></div>`,
    v = valori[stato.mese - 1];
  $('#q-dove').textContent = en ? `${loc.dove} ARPA point ${p.codice}.` : `${loc.dove} Punto ${p.codice} di ARPA.`;
  $('#q-valore').innerHTML =
    `<p><b>${scrivi(v)}</b><span>${loc.nome}, ${mesi()[stato.mese - 1]} ${dati.anno}</span></p><p${dubbio(v) ? ' class="fuori"' : ''}>${g.rispetto(v, p, stato.mese)}</p>`;
  $('#q-spiega').textContent = g.spiega;
  let numeri =
    voce(
      en ? 'Maximum' : 'Massimo',
      scrivi(alto),
      en ? `Measured ${quando(alto)}.` : `Misurato ${quando(alto)}.`,
    ) +
    voce(
      en ? 'Minimum' : 'Minimo',
      scrivi(basso),
      en ? `Measured ${quando(basso)}.` : `Misurato ${quando(basso)}.`,
    );
  if (stato.grandezza === 'sale') {
    numeri += voce(
      en ? 'Across the lagoon' : 'In tutta la laguna',
      `${num(confronti.sale_medio, 1)} psu`,
      en
        ? 'Average of six points over twelve months. Near the mouths it stays lower; in the middle, in summer, it exceeds the sea by a third.'
        : 'Media di sei punti per dodici mesi. Vicino alle bocche resta più bassa; nel mezzo, d’estate, supera il mare di un terzo.',
    );
    if (prima)
      numeri += voce(
        en ? 'Twenty years earlier' : 'Vent’anni prima',
        en
          ? `${conSegno(media(valori.map((x, i) => x - prima[i])))} psu on average`
          : `${conSegno(media(valori.map((x, i) => x - prima[i])))} psu in media`,
        en
          ? `From ${anniPrima(dati.prima)} to ${dati.anno}, ${vicino(p)}. In July ${num(prima[6], 1)} then, ${num(valori[6], 1)} in ${dati.anno}.`
          : `Dal ${anniPrima(dati.prima)} al ${dati.anno}, ${vicino(p)}. A luglio ${num(prima[6], 1)} allora, ${num(valori[6], 1)} nel ${dati.anno}.`,
      );
  }
  if (stato.grandezza === 'temperatura') {
    numeri += voce(
      'Satellite',
      en ? `${conSegno(p.scarto)} °C on average` : `${conSegno(p.scarto)} °C in media`,
      en
        ? `How much higher or lower Landsat reads compared to the probe at this point. Across all six: ${conSegno(confronti.medio)} °C, with a typical error of ${num(confronti.tipico, 1)}. Only the month, not the day, is known for ARPA readings, so part of the difference is simply timing.`
        : `È quanto Landsat legge in più o in meno della sonda in questo punto. In tutti e sei: ${conSegno(confronti.medio)} °C, con un errore tipico di ${num(confronti.tipico, 1)}. Di ARPA si conosce il mese e non il giorno, quindi parte della differenza è solo tempo diverso.`,
    );
    numeri += voce(
      en ? 'Surface and bottom' : 'Superficie e fondo',
      en ? `At most ${num(confronti.fondo, 1)} °C` : `Al massimo ${num(confronti.fondo, 1)} °C`,
      en
        ? `Between half a metre and one and a half metres, at two points measured for twelve months in ${anniPrima(dati.prima)}. Under those conditions the water column was well mixed.`
        : `Fra mezzo metro e un metro e mezzo, in due punti misurati per dodici mesi nel ${anniPrima(dati.prima)}. Con quelle condizioni l’acqua era rimescolata.`,
    );
    if (prima)
      numeri += voce(
        en ? 'Twenty years earlier' : 'Vent’anni prima',
        en
          ? `${conSegno(media(valori.map((x, i) => x - prima[i])))} °C on average`
          : `${conSegno(media(valori.map((x, i) => x - prima[i])))} °C in media`,
        en
          ? `From ${anniPrima(dati.prima)} to ${dati.anno}, ${vicino(p)}. Those are twelve days on each side: too few to speak of a trend.`
          : `Dal ${anniPrima(dati.prima)} al ${dati.anno}, ${vicino(p)}. Sono dodici giorni per parte: troppo pochi per parlare di una tendenza.`,
      );
  }
  if (stato.grandezza === 'ossigeno') {
    const tutte = dati.punti.flatMap((x) => x.ossigeno.map((v_, i) => ({ v: v_, punto: x, mese: i + 1 }))),
      buone = tutte.filter((x) => x.v >= SOSPETTO).map((x) => x.v),
      strana = tutte.find((x) => x.v < SOSPETTO),
      altre = strana && tutte.filter((x) => x.mese === strana.mese && x !== strana).map((x) => x.v);
    numeri += voce(
      en ? 'Across the lagoon' : 'In tutta la laguna',
      en
        ? `From ${num(Math.min(...buone))} to ${num(Math.max(...buone))}%`
        : `Da ${num(Math.min(...buone))} a ${num(Math.max(...buone))}%`,
      en
        ? `${buone.length} readings out of ${tutte.length}.${
            strana
              ? ` ${num(strana.v, 1)}% ${nel(strana.mese)} at ${traduciAcquaPunto(strana.punto).nome} stands out: it is isolated, while the others that month were above ${Math.floor(Math.min(...altre))}.`
              : ''
          }`
        : `${buone.length} misure su ${tutte.length}.${
            strana
              ? ` Resta fuori ${num(strana.v, 1)}% ${nel(strana.mese)}, punto ${strana.punto.nome}: è isolato, gli altri quel mese stavano sopra ${Math.floor(Math.min(...altre))}.`
              : ''
          }`,
    );
    numeri += voce(
      en ? 'What it misses' : 'Che cosa non dice',
      en ? 'Night-time' : 'La notte',
      en
        ? 'Probes are usually lowered during the day, when plants and algae produce oxygen. The daily low comes before dawn, and in summer can be much lower.'
        : 'Le sonde si calano di solito di giorno, quando piante e alghe producono ossigeno. Il minimo arriva prima dell’alba, e d’estate può essere molto più basso.',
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
  if (inInglese()) {
    return metri < 100
      ? 'at the same point'
      : `${num(Math.round(metri / 50) * 50)} metres from here`;
  }
  return metri < 100 ? 'nello stesso punto' : `a ${num(Math.round(metri / 50) * 50)} metri da qui`;
};

function chiave(p) {
  const en = inInglese(),
    loc = traduciAcquaPunto(p),
    prima = dati.prima.punti[p.prima]?.[stato.grandezza],
    voci = [
      ['passaggio', `${loc.nome}, ${dati.anno}`],
      ['altri', en ? 'The other five points' : 'Gli altri cinque punti'],
      ...(stato.grandezza === 'temperatura'
        ? [['foto', en ? 'Landsat satellite, same point' : 'Satellite Landsat, stesso punto']]
        : []),
      ...(prima ? [['prima', `${anniPrima(dati.prima)}, ${vicino(p)}`]] : []),
      ...(stato.grandezza === 'sale'
        ? [['riferimento', en ? `Open sea, about ${dati.mare}` : `Mare aperto, circa ${dati.mare}`]]
        : []),
      ...(stato.grandezza === 'ossigeno'
        ? [['riferimento', en ? 'Saturation, 100%' : 'Saturazione, 100%']]
        : []),
    ];
  $('#q-chiave').innerHTML = voci.map(([segno, testo]) => `<li><i class="${segno}"></i>${esc(testo)}</li>`).join('');
}

function tabella() {
  const g = grandezza();
  $('#q-tabella').innerHTML =
    `<thead><tr><th scope="col">${inInglese() ? 'Month' : 'Mese'}</th>${dati.punti
      .map((p) => `<th scope="col">${esc(traduciAcquaPunto(p).nome)}</th>`)
      .join('')}</tr></thead><tbody>${mesi()
      .map(
        (m, i) =>
          `<tr><td>${m[0].toUpperCase()}${m.slice(1, 3)}</td>${dati.punti.map((p) => `<td>${num(p[stato.grandezza][i], g.decimali)}</td>`).join('')}</tr>`,
      )
      .join('')}</tbody>`;
}

/* ---------- pannello ---------- */

function disegna() {
  if (!dati || !attiva) return;
  const en = inInglese(),
    p = quello(),
    loc = traduciAcquaPunto(p),
    g = grandezza(),
    prima = dati.prima.punti[p.prima],
    mNomi = mesi();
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
        `${mNomi[m - 1][0].toUpperCase()}${mNomi[m - 1].slice(1)}: ${scrivi(v)}${
          dubbio(v) ? (en ? ', likely error' : ', probabile errore') : ''
        }`,
      etichetta: esc(
        en
          ? `${g.nome} at ${loc.nome}, month by month in ${dati.anno}: ${p[stato.grandezza].map((v, i) => `${mNomi[i]} ${num(v, g.decimali)}`).join(', ')}`
          : `${g.nome} a ${loc.nome}, mese per mese nel ${dati.anno}: ${p[stato.grandezza].map((v, i) => `${mNomi[i]} ${num(v, g.decimali)}`).join(', ')}`,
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
  if (!vicino_)
    return avviso(
      inInglese()
        ? 'Tap one of the six circles: the probes were lowered there.'
        : 'Tocca uno dei sei cerchi: le sonde sono scese lì.',
    );
  cambia({ punto: vicino_.properties.codice });
}

export async function entraAcqua() {
  attiva = true;
  try {
    dati ||= await leggi('dati/acqua/acqua.json');
  } catch (errore) {
    console.error(errore);
    return avviso(
      inInglese()
        ? 'In-water measurements are not available.'
        : 'Le misure in acqua non sono disponibili.',
    );
  }
  if (!attiva || sezione !== 'analisi') return;
  if (!GRANDEZZE[stato.grandezza]) stato.grandezza = 'sale';
  if (!quello()) stato.punto = 'SM05';
  if (!(stato.mese >= 1 && stato.mese <= 12)) stato.mese = 7;
  popolaPunti();
  creaLivelli();
  vedi(true);
  cambia({});
}

function popolaPunti() {
  if (!dati) return;
  $('#q-punti').innerHTML = dati.punti
    .map((p) => `<button data-punto="${p.codice}" aria-pressed="${p.codice === stato.punto}">${esc(traduciAcquaPunto(p).nome)}</button>`)
    .join('');
}

export function esciAcqua() {
  attiva = false;
  vedi(false);
  altraLegenda('analisi', '');
}

function popolaControlli() {
  $('#q-che').innerHTML = Object.keys(GRANDEZZE)
    .map((id) => `<button data-grandezza="${id}" aria-pressed="${id === stato.grandezza}">${grandezza(id).nome}</button>`)
    .join('');
  $('#q-mese').innerHTML = mesi()
    .map((m, i) => `<option value="${i + 1}">${m[0].toUpperCase()}${m.slice(1)}</option>`)
    .join('');
  $('#q-mese').value = stato.mese;
}

export function avviaAcqua({ grandezza: gInit, punto, mese } = {}) {
  Object.assign(stato, {
    ...(GRANDEZZE[gInit] && { grandezza: gInit }),
    ...(punto && { punto }),
    ...(mese && { mese: Math.round(+mese) }),
  });
  popolaControlli();
  $('#q-che').onclick = (e) => {
    const b = e.target.closest('button');
    if (b && dati) cambia({ grandezza: b.dataset.grandezza });
  };
  $('#q-punti').onclick = (e) => {
    const b = e.target.closest('button');
    if (b && dati) cambia({ punto: b.dataset.punto });
  };
  $('#q-mese').onchange = (e) => dati && cambia({ mese: +e.target.value });
  ascolta('lingua', () => {
    popolaControlli();
    if (attiva && dati) {
      popolaPunti();
      disegna();
      sullaMappa();
    }
  });
  let larga = 0;
  new ResizeObserver(([{ contentRect }]) => {
    const nuova = Math.round(contentRect.width);
    if (nuova && nuova !== larga) requestAnimationFrame(disegna);
    larga = nuova;
  }).observe($('#q-grafico'));
}
