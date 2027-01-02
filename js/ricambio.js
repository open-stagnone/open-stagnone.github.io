/* Il ricambio dell'acqua: da quanti giorni e' in laguna, quanto sale ha, come si muove e che cosa cambierebbe con un'apertura.
   Sono risultati di un modello, non misure: accanto a ogni numero si vede quanto cambia secondo le ipotesi provate. */

import { $, $$, annuncia, ascolta, avviso, esc, leggi, leggiCompresso, num } from './comuni.js';
import {
  MESI,
  MESI_EN,
  inInglese,
  traduciAcquaPunto,
  traduciGiornoCorrenti,
  traduciOpera,
  traduciSettore,
} from './lingua.js';
import { sostituto } from './colori.js';
import { correnti } from './correnti.js';
import { mesiDelModello, portataOraria } from './grafici.js';
import { NIENTE, VUOTA, angoliDi, cellaDi, immagineDi, segnoDi, sfuma } from './griglia.js';
import { aggiornaFonte, mappa } from './mappa.js';
import { sezione } from './pannello.js';
import { altraLegenda, legenda } from './schede.js';
import { catalogo, primoNome } from './strati.js';

const mesiNomi = () => (inInglese() ? MESI_EN : MESI);
const LIVELLI = ['ricambio-mappa', 'ricambio-bordi', 'ricambio-scelto', 'ricambio-cella', 'ricambio-mirino', 'ricambio-opera', 'ricambio-posto', 'ricambio-nomi'];
const NIENTE_QUI = 255;
const COME = {
  giorni: { nome: 'Giorni', nome_en: 'Days' },
  sale: { nome: 'Sale', nome_en: 'Salinity' },
  correnti: { nome: 'Correnti', nome_en: 'Currents' },
  aperture: { nome: 'Aperture', nome_en: 'Openings' },
};
const GRANDEZZE = {
  giorni: {
    titolo: 'Giorni in laguna',
    titolo_en: 'Days in lagoon',
    colori: ['#eef6f3', '#a9d6cb', '#57ab9f', '#1f7a74', '#0b3f4b'],
    decimali: 0,
    spiega: 'Giorni passati, in media, da quando quell’acqua è entrata dal mare.',
    spiega_en: 'Average days since that water entered from the sea.',
    legenda: 'Giorni dall’ultimo contatto con il mare',
    legenda_en: 'Days since last contact with the sea',
    scrivi: (v) =>
      inInglese()
        ? `${num(v)} ${Math.round(v) === 1 ? 'day' : 'days'}`
        : `${num(v)} ${Math.round(v) === 1 ? 'giorno' : 'giorni'}`,
  },
  sale: {
    titolo: 'Sale calcolato',
    titolo_en: 'Computed salinity',
    colori: ['#fdf0d5', '#f6cf8e', '#e39a4b', '#b5602a', '#6b2d13'],
    decimali: 1,
    spiega: 'Salinità in psu: circa grammi di sale per chilo d’acqua.',
    spiega_en: 'Salinity in psu: roughly grams of salt per kilo of water.',
    legenda: 'Salinità, psu: circa grammi di sale per chilo d’acqua',
    legenda_en: 'Salinity, psu: roughly grams of salt per kilo of water',
    scrivi: (v) => `${num(v, 1)} psu`,
  },
};
const grandezza = (id = stato.mostra) => {
  const g = GRANDEZZE[id];
  return g
    ? {
        ...g,
        titolo: inInglese() ? g.titolo_en : g.titolo,
        spiega: inInglese() ? g.spiega_en : g.spiega,
        legenda: inInglese() ? g.legenda_en : g.legenda,
      }
    : null;
};
/* Marrone e viola si distinguono anche per chi non vede il rosso o il verde. */
const CAMBIO = ['#8a4a0b', '#dba45c', '#f1efe9', '#a99acb', '#4b2f83'];

let dati, // numeri, zone, opere e verifiche
  mesi, // giorni e sale di ogni cella, mese per mese
  opere, // quanto cambia ogni cella con ogni opera
  attiva = false,
  pronta = false, // dati arrivati e indirizzo controllato: prima non si disegna niente
  giro = 0;
const stato = { mostra: 'giorni', dove: 'centro', mese: 7, giorno: 'brezza', opera: null };

export const statoRicambio = () => {
  const { mostra, dove, mese, giorno, opera } = stato,
    luogo = typeof dove === 'string' ? dove : (Array.isArray(dove) ? dove : [dove.lng, dove.lat]).map((v) => v.toFixed(5)).join(',');
  return { mostra, ...(mostra === 'correnti' ? { giorno } : mostra === 'aperture' ? { opera } : { dove: luogo, mese }) };
};

const zona = () => dati.zone.find((z) => z.id === stato.dove);
const opera = () => dati.opere.find((o) => o.id === stato.opera);
const maiuscola = (t) => t[0].toUpperCase() + t.slice(1);

/* Il valore di una cella in un mese, dal file compatto: un byte per numero. */
function letto(che, mese, cella) {
  const { scala, zero, posto } = dati.mappe.campi[che],
    n = dati.griglia.nx * dati.griglia.ny,
    v = mesi[(posto * 12 + mese - 1) * n + cella];
  return v === NIENTE_QUI ? null : zero + v * scala;
}

/* ---------- la mappa ---------- */

let zoneBase = [];
const nomiZone = () => ({
  type: 'FeatureCollection',
  features: zoneBase.map(({ properties: p }) => ({
    type: 'Feature',
    properties: { nome: traduciSettore(p.id, p.nome).nome },
    geometry: { type: 'Point', coordinates: [p.lon, p.lat] },
  })),
});

const creditoRicambio = () => (inInglese() ? 'Open Stagnone model' : 'Modello Open Stagnone');

async function creaLivelli() {
  if (mappa.getSource('ricambio-zone')) return;
  const zone = await leggi('dati/temperatura/settori.geojson'),
    sotto = primoNome();
  if (mappa.getSource('ricambio-zone')) return;
  /* Solo i settori della laguna: il modello si ferma alle bocche. */
  zone.features = zone.features.filter((f) => f.properties.id !== 'laguna' && dati.zone.some((z) => z.id === f.properties.id));
  zoneBase = zone.features;
  mappa.addSource('ricambio-mappa', { type: 'image', url: NIENTE, coordinates: angoliDi(dati.griglia) });
  mappa.addSource('ricambio-zone', {
    type: 'geojson',
    data: zone,
    attribution: creditoRicambio(),
  });
  mappa.addSource('ricambio-cella', { type: 'geojson', data: VUOTA });
  mappa.addSource('ricambio-opera', { type: 'geojson', data: VUOTA });
  mappa.addSource('ricambio-nomi', { type: 'geojson', data: nomiZone() });
  const aggiungi = (id, type, source, paint, altro = {}) =>
    mappa.addLayer({ id: `ricambio-${id}`, type, source: `ricambio-${source}`, paint, ...altro }, sotto);
  aggiungi('mappa', 'raster', 'mappa', { 'raster-opacity': 0.88, 'raster-fade-duration': 0 });
  aggiungi('bordi', 'line', 'zone', { 'line-color': '#ffffff', 'line-width': 1.3, 'line-opacity': 0.85 });
  aggiungi('scelto', 'line', 'zone', { 'line-color': '#ffffff', 'line-width': 4 }, { filter: ['==', ['get', 'id'], ''] });
  aggiungi('cella', 'line', 'cella', { 'line-color': sostituto('#ff7d98'), 'line-width': 3.5 });
  aggiungi(
    'mirino',
    'circle',
    'cella',
    { 'circle-radius': 13, 'circle-opacity': 0, 'circle-stroke-color': sostituto('#ff7d98'), 'circle-stroke-width': 3 },
    { maxzoom: 14, filter: ['==', ['geometry-type'], 'Point'] },
  );
  aggiungi('opera', 'line', 'opera', { 'line-color': sostituto('#ff7d98'), 'line-width': 5 }, { layout: { 'line-cap': 'round' } });
  aggiungi(
    'posto',
    'circle',
    'opera',
    { 'circle-radius': 8, 'circle-color': sostituto('#ff7d98'), 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 2.5 },
    { filter: ['==', ['geometry-type'], 'Point'] },
  );
  mappa.addLayer({
    id: 'ricambio-nomi',
    type: 'symbol',
    source: 'ricambio-nomi',
    layout: { 'text-field': ['get', 'nome'], 'text-font': ['Stagnone Bold'], 'text-size': 14, 'text-padding': 1 },
    paint: { 'text-color': '#0a2c33', 'text-halo-color': '#ffffff', 'text-halo-width': 1.8 },
  });
}

function vedi(ids) {
  for (const id of LIVELLI)
    if (mappa.getLayer(id)) mappa.setLayoutProperty(id, 'visibility', ids.includes(id) ? 'visible' : 'none');
}

function chiaveMappa(titolo, scala, colori, [basso, alto], tacche) {
  altraLegenda(
    'analisi',
    `<section><h2>${titolo}</h2>${legenda({ legenda: { colori, intervallo: [basso, alto], titolo: scala, tacche } })}</section>`,
  );
}

async function sullaMappa() {
  const mio = ++giro,
    { mostra } = stato;
  await creaLivelli();
  if (mio !== giro || !attiva) return;
  if (mostra === 'correnti') {
    vedi([]);
    altraLegenda('analisi', '');
    return correnti.mostra(true, stato.giorno);
  }
  correnti.mostra(false);
  if (mostra === 'aperture') {
    opere ||= new Int8Array(await leggiCompresso(dati.mappe.opere.file));
    if (mio !== giro || !attiva) return;
    const { nx, ny } = dati.griglia,
      { scala, massimo } = dati.mappe.opere,
      da = dati.opere.indexOf(opera()) * nx * ny;
    mappa.getSource('ricambio-mappa').updateImage({
      url: immagineDi(dati.griglia, (k) => {
        const v = opere[da + k];
        return v === -128 ? null : [...sfuma(CAMBIO, (1 - (v * scala) / massimo) / 2), 255];
      }),
    });
    mappa.getSource('ricambio-opera').setData({ type: 'Feature', properties: {}, geometry: opera().dove });
    vedi(['ricambio-mappa', 'ricambio-bordi', 'ricambio-opera', 'ricambio-posto', 'ricambio-nomi']);
    return chiaveMappa(
      inInglese() ? 'If a passage is opened' : 'Se si apre un passaggio',
      inInglese()
        ? 'Change in days in lagoon, July and August'
        : 'Quanto cambiano i giorni in laguna, luglio e agosto',
      CAMBIO,
      [-massimo, massimo],
      [
        [-massimo, `+${massimo}`],
        [0, inInglese() ? 'same' : 'uguale'],
        [massimo, `−${massimo} ${inInglese() ? 'days' : 'giorni'}`],
      ],
    );
  }
  const g = grandezza(mostra),
    [basso, alto] = dati.mappe.campi[mostra].intervallo;
  mappa.getSource('ricambio-mappa').updateImage({
    url: immagineDi(dati.griglia, (k) => {
      const v = letto(mostra, stato.mese, k);
      return v === null ? null : [...sfuma(g.colori, (v - basso) / (alto - basso)), 255];
    }),
  });
  const settore = typeof stato.dove === 'string';
  mappa.setFilter('ricambio-scelto', ['==', ['get', 'id'], settore ? stato.dove : '']);
  mappa.getSource('ricambio-cella').setData(settore ? VUOTA : segnoDi(dati.griglia, stato.dove));
  vedi(['ricambio-mappa', 'ricambio-bordi', 'ricambio-scelto', 'ricambio-cella', 'ricambio-mirino', 'ricambio-nomi']);
  const mezzo = Math.round((basso + alto) / 2);
  chiaveMappa(`${g.titolo}, ${mesiNomi()[stato.mese - 1]} ${dati.anno}`, g.legenda, g.colori, [basso, alto], [
    [basso, String(basso)],
    [mezzo, String(mezzo)],
    [alto, mostra === 'giorni' ? `${alto} ${inInglese() ? 'days' : 'giorni'}` : `${alto} psu`],
  ]);
}

/* ---------- numeri e testi ---------- */

const voce = (che, valore, nota) =>
  `<div><dt>${che}</dt><dd>${valore}${nota ? `<small>${nota}</small>` : ''}</dd></div>`;
const chiave = (voci) =>
  ($('#w-chiave').innerHTML = voci.map(([segno, testo]) => `<li><i class="${segno}"></i>${esc(testo)}</li>`).join(''));
const daA = (basso, alto, g) => {
  if (inInglese()) {
    return num(basso, g.decimali) === num(alto, g.decimali)
      ? `${g.scrivi(alto)} across all hypotheses`
      : `from ${num(basso, g.decimali)} to ${g.scrivi(alto)} across hypotheses`;
  }
  return num(basso, g.decimali) === num(alto, g.decimali)
    ? `${g.scrivi(alto)} in tutte le ipotesi`
    : `da ${num(basso, g.decimali)} a ${g.scrivi(alto)} secondo le ipotesi`;
};

function disegnaMesi() {
  const en = inInglese(),
    mNomi = mesiNomi(),
    g = grandezza(stato.mostra),
    z = zona(),
    zLoc = z ? traduciSettore(z.id, z.nome, z.dove) : null,
    valori = z ? z[stato.mostra] : mNomi.map((_, i) => letto(stato.mostra, i + 1, stato.dove.r * dati.griglia.nx + stato.dove.c)),
    basso = z?.[`${stato.mostra}_basso`],
    alto = z?.[`${stato.mostra}_alto`],
    misure = stato.mostra === 'sale' && z ? dati.misure[z.id] || [] : [],
    m = stato.mese - 1,
    [cima, fondo] = [Math.max(...valori), Math.min(...valori)],
    nome = zLoc ? zLoc.nome : en ? 'Selected cell' : 'Cella scelta';
  $('#w-luogo').textContent = zLoc
    ? `${zLoc.nome}. ${zLoc.dove}.`
    : en
      ? `A ${dati.griglia.passo}-metre cell: ${num(stato.dove.lat, 4)} N, ${num(stato.dove.lng, 4)} E.`
      : `Una cella di ${dati.griglia.passo} metri: ${num(stato.dove.lat, 4)} N, ${num(stato.dove.lng, 4)} E.`;
  $('#w-valore').innerHTML = `<p><b>${g.scrivi(valori[m])}</b><span>${esc(nome)}, ${mNomi[m]} ${dati.anno}</span></p><p>${
    z ? maiuscola(daA(basso[m], alto[m], g)) : en ? 'Computed with reference assumptions' : 'Calcolato con le ipotesi di riferimento'
  }</p>`;
  $('#w-titolo').textContent = en ? 'Month by month' : 'Mese per mese';
  $('#w-spiega').textContent = g.spiega;
  mesiDelModello(
    $('#w-grafico'),
    {
      valori,
      basso,
      alto,
      misure: misure.flatMap((p) => p.sale.map((v, i) => [i + 1, v])),
      riferimento: stato.mostra === 'sale' ? dati.mare : null,
      mese: stato.mese,
      testo: (v, i) => `${maiuscola(mNomi[i - 1])}: ${g.scrivi(v)}`,
      etichetta: esc(
        en
          ? `${g.titolo}, ${nome}, month by month in ${dati.anno}: ${valori.map((v, i) => `${mNomi[i]} ${num(v, g.decimali)}`).join(', ')}`
          : `${g.titolo}, ${nome}, mese per mese nel ${dati.anno}: ${valori.map((v, i) => `${mNomi[i]} ${num(v, g.decimali)}`).join(', ')}`,
      ),
    },
    (mese) => cambia({ mese }),
  );
  chiave([
    ['passaggio', `${nome}, ${en ? 'computed' : 'calcolato'}`],
    ...(z ? [['banda', en ? 'Range across hypotheses' : 'Quanto cambia secondo le ipotesi']] : []),
    ...(misure.length
      ? [
          [
            'foto',
            `${en ? 'Measured by ARPA:' : 'Misurato da ARPA:'} ${misure
              .map((p) => traduciAcquaPunto(p).nome)
              .join(en ? ' and ' : ' e ')}`,
          ],
        ]
      : []),
    ...(stato.mostra === 'sale'
      ? [['riferimento', `${en ? 'Open sea' : 'Mare aperto'}, ${num(dati.mare, 1)}`]]
      : []),
  ]);
  $('#w-numeri').innerHTML =
    voce(en ? 'Highest month' : 'Il mese più alto', g.scrivi(cima), maiuscola(mNomi[valori.indexOf(cima)])) +
    voce(en ? 'Lowest month' : 'Il mese più basso', g.scrivi(fondo), maiuscola(mNomi[valori.indexOf(fondo)]));
}

function disegnaCorrenti() {
  const en = inInglese(),
    g = traduciGiornoCorrenti(catalogo.correnti.giorni.find((x) => x.id === stato.giorno)),
    netto = g.nord.reduce((a, b) => a + b, 0) / 24,
    entra = netto >= 0;
  $('#w-luogo').textContent = g.testo;
  $('#w-valore').innerHTML = `<p><b>${num(g.velocita, 1)} cm/s</b><span>${en ? 'mean speed' : 'velocità media'}, ${esc(g.quando)}</span></p><p>${esc(g.breve)}</p>`;
  $('#w-titolo').textContent = en ? 'At Bocca Nord, hour by hour' : 'Alla Bocca Nord, ora per ora';
  $('#w-spiega').textContent = en
    ? 'Cubic metres of water per second: above zero enters, below zero exits. Tap an hour to see it on the map.'
    : 'Metri cubi d’acqua al secondo: sopra lo zero entrano, sotto escono. Tocca un’ora per vederla sulla mappa.';
  portataOraria(
    $('#w-grafico'),
    {
      valori: g.nord,
      etichetta: esc(
        en
          ? `Flow at Bocca Nord hour by hour, ${g.quando}: ${g.nord.map((v, i) => `hour ${i}, ${num(v)}`).join('; ')}`
          : `Portata alla Bocca Nord ora per ora, ${g.quando}: ${g.nord.map((v, i) => `ore ${i}, ${num(v)}`).join('; ')}`,
      ),
    },
    (ora) => correnti.allOra(ora),
  );
  chiave([
    ['entra', en ? 'Entering from the sea' : 'Entra dal mare'],
    ['esce', en ? 'Exiting to the sea' : 'Esce verso il mare'],
  ]);
  $('#w-numeri').innerHTML =
    voce(
      en ? 'Over the whole day' : 'In tutto il giorno',
      `${num(Math.abs(netto))} m³/s ${en ? (entra ? 'inflow' : 'outflow') : entra ? 'in entrata' : 'in uscita'}`,
      en
        ? `At Bocca Nord, net of tidal back-and-forth. ${entra ? 'Roughly as much exits from the south.' : 'Roughly as much enters from the south.'}`
        : `Alla Bocca Nord, tolto l’andirivieni della marea. ${entra ? 'Circa altrettanta esce da sud.' : 'Circa altrettanta entra da sud.'}`,
    ) +
    voce(
      en ? 'Wind' : 'Vento',
      `${num(g.vento.reduce((a, [v]) => a + v, 0) / 24, 1)} m/s`,
      en ? `On average, mainly from ${esc(g.da)}.` : `In media, soprattutto da ${esc(g.da)}.`,
    );
}

function disegnaOpere() {
  const en = inInglese(),
    oRaw = opera(),
    o = traduciOpera(oRaw),
    peggio = Math.max(...dati.opere.map((x) => Math.abs(x.basso)));
  $('#w-luogo').textContent = o.testo;
  $('#w-valore').innerHTML = `<p><b>${num(o.giorni)} ${en ? 'days' : 'giorni'}</b><span>${en ? `in the Centre, July and August ${dati.anno}` : `nel Centro, luglio e agosto ${dati.anno}`}</span></p><p>${
    num(o.basso) === num(o.alto)
      ? en
        ? 'Same across all hypotheses'
        : 'Lo stesso in tutte le ipotesi'
      : en
        ? `From ${num(o.alto)} to ${num(o.basso)} across hypotheses`
        : `Da ${num(o.alto)} a ${num(o.basso)} secondo le ipotesi`
  }. ${
    en
      ? `Today water there stays ${num(dati.oggi.giorni)} days`
      : `Oggi l’acqua lì ha ${num(dati.oggi.giorni)} giorni`
  }</p>`;
  $('#w-titolo').textContent = en ? 'Tests compared' : 'Le prove a confronto';
  $('#w-spiega').textContent = en
    ? `How many fewer days water would stay in the Centre, where it stagnates most. The thin line spans from lowest to highest across ${dati.ipotesi} hypotheses.`
    : `Quanti giorni in meno resterebbe l’acqua nel Centro, dove ristagna di più. La riga sottile va dal risultato più basso al più alto fra ${dati.ipotesi} ipotesi.`;
  $('#w-grafico').innerHTML = `<div class="opere">${dati.opere
    .map((xRaw) => {
      const x = traduciOpera(xRaw);
      return `<button data-opera="${x.id}" aria-pressed="${xRaw === oRaw}"><span>${esc(x.nome)}<small>${esc(x.breve)}</small></span><b>${num(x.giorni)}</b>
      <i class="barra"><i style="width:${((Math.abs(x.giorni) / peggio) * 100).toFixed(1)}%"></i><i class="fascia" style="left:${((Math.abs(x.alto) / peggio) * 100).toFixed(1)}%;right:${(100 - (Math.abs(x.basso) / peggio) * 100).toFixed(1)}%"></i></i></button>`;
    })
    .join('')}</div>`;
  chiave([]);
  $('#w-numeri').innerHTML =
    voce(
      en ? 'Salinity' : 'Sale',
      `${num(o.sale, 1)} psu`,
      en
        ? `In the Centre, July and August. Today it is ${num(dati.oggi.sale, 1)}, open sea ${num(dati.mare, 1)}.`
        : `Nel Centro, luglio e agosto. Oggi ne hanno ${num(dati.oggi.sale, 1)}, il mare ${num(dati.mare, 1)}.`,
    ) +
    voce(
      en ? 'Temperature' : 'Temperatura',
      o.temperatura === 0 ? (en ? 'No change' : 'Non cambia') : `${num(o.temperatura, 1)} °C`,
      en
        ? 'Shallow water takes the air temperature within about a day, before reaching the centre.'
        : 'L’acqua bassa prende la temperatura dell’aria in circa un giorno, prima di arrivare al centro.',
    ) +
    (o.scavo
      ? voce(
          en ? 'To be dredged' : 'Da togliere',
          `${num(o.scavo)} m³`,
          en ? 'Of seabed, just to open the channel.' : 'Di fondale, solo per aprire il canale.',
        )
      : '');
}

/* Le prove contro la realta', sempre in vista: chi legge un numero calcolato deve sapere quanto puo' sbagliare. */
function verifiche() {
  const en = inInglese(),
    { livelli, sale, temperatura, galleggianti: g } = dati.verifica;
  $('#w-verifica').innerHTML =
    voce(
      en ? 'Water level' : 'Livello dell’acqua',
      `${num(livelli.verifica, 1)} ${en ? 'cm error' : 'cm di errore'}`,
      en
        ? `Inside the lagoon, across four days never used for calibration. Driven only by the Marettimo tide gauge, error is ${num(livelli.intero, 1)} cm.`
        : `Dentro la laguna, in quattro giorni mai usati per tarare. Partendo dal solo mareografo di Marettimo sono ${num(livelli.intero, 1)}.`,
    ) +
    voce(
      en ? 'Salinity' : 'Sale',
      `${num(sale.errore, 1)} ${en ? 'psu error' : 'psu di errore'}`,
      en
        ? `Against ARPA’s ${sale.misure} measurements in ${dati.anno}, which were also used to choose hypotheses. Fitting on half the months and testing on the rest gives ${num(sale.mai_visti, 1)}. Only the month, not the day, is known for ARPA: part of the error is simply timing.`
        : `Contro le ${sale.misure} misure di ARPA del ${dati.anno}, che però sono servite anche a scegliere le ipotesi. Scegliendo su metà dei mesi e provando sugli altri sono ${num(sale.mai_visti, 1)}. Di ARPA si conosce il mese e non il giorno: parte dell’errore è solo tempo diverso.`,
    ) +
    voce(
      en ? 'Temperature' : 'Temperatura',
      `${num(temperatura.errore, 1)} ${en ? '°C error' : '°C di errore'}`,
      en
        ? `Against the same measurements. On average ${temperatura.scarto ? `${temperatura.scarto > 0 ? '+' : ''}${num(temperatura.scarto, 1)}` : 'bias is zero'}.`
        : `Contro le stesse misure. In media ${temperatura.scarto ? `${temperatura.scarto > 0 ? '+' : ''}${num(temperatura.scarto, 1)}` : 'lo scarto è zero'}.`,
    ) +
    voce(
      en ? 'Currents' : 'Correnti',
      en ? `Half of drifters within ${num(g.mediana)} m` : `Metà dei galleggianti entro ${num(g.mediana)} metri`,
      en
        ? `${g.quanti} drifters, tracked with GPS for a few hours on 8–9 July 2025. Wind drives them most: they say little about currents, which remain the least certain part.`
        : `Sono ${g.quanti}, seguiti con il GPS per qualche ora l’8 e 9 luglio 2025. Li spinge soprattutto il vento: provano poco sulle correnti, che restano la parte meno sicura.`,
    );
}

/* ---------- pannello ---------- */

function disegna() {
  if (!pronta || !attiva) return;
  const en = inInglese(),
    { mostra } = stato,
    mensile = mostra in GRANDEZZE;
  $$('#w-che button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.mostra === mostra));
  $('#w-dove').hidden = mostra === 'aperture';
  $('#w-dove').innerHTML =
    mostra === 'correnti'
      ? catalogo.correnti.giorni
          .map((gRaw) => {
            const g = traduciGiornoCorrenti(gRaw);
            return `<button data-giorno="${g.id}" aria-pressed="${g.id === stato.giorno}">${esc(g.nome)}</button>`;
          })
          .join('')
      : `${typeof stato.dove === 'string' ? '' : `<button aria-pressed="true">${en ? 'Selected cell' : 'Cella scelta'}</button>`}${dati.zone
          .map(
            (z) =>
              `<button data-dove="${z.id}" aria-pressed="${z.id === stato.dove}">${esc(traduciSettore(z.id, z.nome).nome)}</button>`,
          )
          .join('')}`;
  $('#w-quale').hidden = !mensile;
  $('#w-mese').value = stato.mese;
  if (mensile) disegnaMesi();
  else if (mostra === 'correnti') disegnaCorrenti();
  else disegnaOpere();
  annuncia('stato');
}

function cambia(nuovo) {
  Object.assign(stato, nuovo);
  disegna();
  sullaMappa().catch((errore) => {
    console.error(errore);
    avviso(inInglese() ? 'This map is not available.' : 'Questa mappa non è disponibile.');
  });
}

/* Un tocco sulla mappa sceglie la cella; nelle correnti e nelle aperture non c'e' niente da scegliere. */
export function toccoRicambio(dove) {
  if (!pronta || !(stato.mostra in GRANDEZZE)) return;
  const q = cellaDi(dati.griglia, dove);
  if (!q || letto(stato.mostra, stato.mese, q.r * dati.griglia.nx + q.c) === null)
    return avviso(
      inInglese()
        ? 'The model does not compute here: tap a point inside the lagoon.'
        : 'Qui il modello non calcola: tocca un punto dentro la laguna.',
    );
  cambia({ dove: { ...q, lng: dove.lng, lat: dove.lat } });
  $('#w-dove').scrollLeft = 0;
}

export async function entraRicambio() {
  attiva = true;
  try {
    dati ||= await leggi('dati/correnti/ricambio.json');
    mesi ||= new Uint8Array(await leggiCompresso(dati.mappe.file));
  } catch (errore) {
    console.error(errore);
    return avviso(
      inInglese()
        ? 'Model results are not available.'
        : 'I risultati del modello non sono disponibili.',
    );
  }
  if (!attiva || sezione !== 'analisi') return;
  if (!COME[stato.mostra]) stato.mostra = 'giorni';
  if (Array.isArray(stato.dove)) {
    const [lng, lat] = stato.dove,
      q = cellaDi(dati.griglia, { lng, lat });
    stato.dove = q && letto('giorni', 7, q.r * dati.griglia.nx + q.c) !== null ? { ...q, lng, lat } : 'centro';
  } else if (!zona()) stato.dove = 'centro';
  if (!(stato.mese >= 1 && stato.mese <= 12)) stato.mese = 7;
  if (!catalogo.correnti.giorni.some((g) => g.id === stato.giorno)) stato.giorno = catalogo.correnti.giorni[0].id;
  if (!opera()) stato.opera = dati.opere[0]?.id;
  if (!dati.opere.length) {
    $('#w-che [data-mostra="aperture"]')?.remove();
    if (stato.mostra === 'aperture') stato.mostra = 'giorni';
  }
  pronta = true;
  verifiche();
  cambia({});
}

/* La vista da trovare aperta la prossima volta che si entra. */
export const mostraRicambio = (vista) => COME[vista] && (stato.mostra = vista);

export function esciRicambio() {
  if (!attiva) return;
  attiva = false;
  giro++;
  vedi([]);
  correnti.mostra(false);
  altraLegenda('analisi', '');
}

function popolaControlliRicambio() {
  const en = inInglese();
  $('#w-che').innerHTML = Object.entries(COME)
    .filter(([id]) => id !== 'aperture' || !dati || dati.opere.length)
    .map(([id, c]) => `<button data-mostra="${id}" aria-pressed="${id === stato.mostra}">${en ? c.nome_en : c.nome}</button>`)
    .join('');
  $('#w-mese').innerHTML = mesiNomi()
    .map((m, i) => `<option value="${i + 1}">${maiuscola(m)}</option>`)
    .join('');
  $('#w-mese').value = stato.mese;
}

export function avviaRicambio({ mostra, dove, mese, giorno, opera } = {}) {
  const coordinate = dove?.split(',').map(Number);
  Object.assign(stato, {
    ...(COME[mostra] && { mostra }),
    ...(dove && { dove: coordinate.length === 2 && coordinate.every(Number.isFinite) ? coordinate : dove }),
    ...(mese && { mese: Math.round(+mese) }),
    ...(giorno && { giorno }),
    ...(opera && { opera }),
  });
  popolaControlliRicambio();
  $('#w-che').onclick = (e) => {
    const b = e.target.closest('button');
    if (b && pronta) cambia({ mostra: b.dataset.mostra });
  };
  $('#w-dove').onclick = (e) => {
    const b = e.target.closest('button');
    if (b?.dataset.dove) cambia({ dove: b.dataset.dove });
    if (b?.dataset.giorno) cambia({ giorno: b.dataset.giorno });
  };
  $('#w-grafico').addEventListener('click', (e) => {
    const b = e.target.closest('[data-opera]');
    if (b) cambia({ opera: b.dataset.opera });
  });
  $('#w-mese').onchange = (e) => pronta && cambia({ mese: +e.target.value });
  /* Il giorno si cambia anche dalla barra dell'ora, sulla mappa. */
  ascolta('correnti', (c) => {
    if (!attiva || stato.mostra !== 'correnti' || c.giorno === stato.giorno) return;
    stato.giorno = c.giorno;
    disegna();
  });
  ascolta('lingua', () => {
    popolaControlliRicambio();
    aggiornaFonte('ricambio-zone', creditoRicambio());
    if (mappa.getSource('ricambio-nomi') && zoneBase.length) {
      mappa.getSource('ricambio-nomi').setData(nomiZone());
    }
    if (attiva && pronta) {
      verifiche();
      disegna();
      sullaMappa();
    }
  });
  let larga = 0;
  new ResizeObserver(([{ contentRect }]) => {
    const nuova = Math.round(contentRect.width);
    if (nuova && nuova !== larga) requestAnimationFrame(disegna);
    larga = nuova;
  }).observe($('#w-grafico'));
}
