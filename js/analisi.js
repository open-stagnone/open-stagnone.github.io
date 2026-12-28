/* Analisi. Temperatura superficiale nel tempo, per settore o per singola cella, con la mappa dei mesi scelti. Le misure
   fatte in acqua sono in acqua.js, le profondita' in profili.js, la riva di Punta d'Alga in riva.js. */

import { $, $$, annuncia, ascolta, avviso, esc, leggi, num } from './comuni.js';
import { avviaAcqua, entraAcqua, esciAcqua, statoAcqua, toccoAcqua } from './acqua.js';
import { ciclo, fascia, mappaDeiMesi, mediana, ordina, quantile, tendenza } from './calcoli.js';
import { annoPerAnno, cicloDellAnno } from './grafici.js';
import { inquadra, mappa } from './mappa.js';
import { sezione } from './pannello.js';
import { avviaProfili, entraProfili, esciProfili, statoProfili, toccoProfili } from './profili.js';
import { avviaRiva, entraRiva, esciRiva, statoRiva, toccoRiva } from './riva.js';
import { altraLegenda, legenda } from './schede.js';
import { accesi, catalogo, deviaClic, polinomio, primoNome, soltanto } from './strati.js';

const VUOTO = -32768;
const PERIODI = {
  estate: ['Luglio e agosto', [7, 8]],
  autunno: ['Settembre–novembre', [9, 10, 11]],
  inverno: ['Dicembre–febbraio', [12, 1, 2]],
  primavera: ['Marzo–maggio', [3, 4, 5]],
  anno: ['Tutto l’anno', [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]],
};
const MISURE = {
  valore: [
    'Temperatura',
    'Temperatura superficiale',
    ['Nella norma', 'Più caldo del solito', 'Più freddo del solito'],
    '',
  ],
  mare: [
    'ΔT dal mare',
    'Differenza dal mare a ovest',
    ['Nella norma', 'Sopra il solito', 'Sotto il solito'],
    ' rispetto al mare a ovest',
  ],
  laguna: [
    'ΔT dalla laguna',
    'Differenza dalla laguna',
    ['Nella norma', 'Sopra il solito', 'Sotto il solito'],
    ' rispetto a tutta la laguna',
  ],
};
const COLORI = ['#1c5a9c', '#7fb0d8', '#ecebe6', '#e39a6b', '#a93a17'];
const ESTREMO = 2; // gradi: oltre, il colore non cambia piu'
const OVEST = 40; // colonna della griglia da cui il mare compare nella mappa

const stato = { dove: 'laguna', misura: 'valore', mesi: 'estate', anno: null, colora: true };
let serie, // passaggi, settori e mediane
  cubo, // ogni cella, in decimi di grado
  prima = null, // strati accesi quando si e' entrati, da ritrovare all'uscita
  ferma = false, // con un indirizzo condiviso la mappa resta dove dice l'indirizzo
  tema = 'temperatura';

const TEMI = ['temperatura', 'acqua', 'profondita', 'riva'];

/* Il luogo com'e' scritto nell'indirizzo: un settore oppure longitudine e latitudine, anche prima di trovare la cella. */
const luogo = (d) =>
  typeof d === 'string' ? d : Array.isArray(d) ? d.join(',') : `${d.lng.toFixed(5)},${d.lat.toFixed(5)}`;
const ALTRI = { acqua: statoAcqua, profondita: statoProfili, riva: statoRiva };
export const statoAnalisi = () =>
  ALTRI[tema]
    ? { che: tema, ...ALTRI[tema]() }
    : { dove: luogo(stato.dove), misura: stato.misura, mesi: stato.mesi, anno: stato.anno };

/* ---------- dati ---------- */

async function carica(opzioni) {
  const s = await leggi('dati/temperatura/serie.json', 'json', opzioni);
  s.giorno = s.quando.map((d) => Math.round((Date.parse(d) - Date.parse(`${d.slice(0, 4)}-01-01`)) / 864e5));
  s.anno = s.quando.map((d) => +d.slice(0, 4));
  s.mese = s.quando.map((d) => +d.slice(5, 7));
  s.decenni = s.quando.map((d) => (Date.parse(d) - Date.parse('2020-01-01')) / 864e5 / 3652.5);
  s.anni = [...new Set(s.anno)];
  s.posto = new Map(s.griglia.celle.map((cella, k) => [cella, k]));
  serie = s;
  stato.anno = s.anni.includes(stato.anno) ? stato.anno : s.anni.at(-1);
}

async function leggiCelle(opzioni) {
  let dati = await leggi('dati/temperatura/celle.bin.gz', 'arrayBuffer', opzioni);
  const [a, b] = new Uint8Array(dati);
  if (a === 0x1f && b === 0x8b) {
    const flusso = new Blob([dati]).stream().pipeThrough(new DecompressionStream('gzip'));
    dati = await new Response(flusso).arrayBuffer();
  }
  return new Int16Array(dati);
}

/* Le celle pesano un megabyte: si scaricano solo quando servono. Se nel frattempo il sito e' stato aggiornato, serie e
   celle hanno un numero di passaggi diverso e i valori finirebbero nelle date sbagliate: allora si rilegge tutto. */
let attesa;
function caricaCelle() {
  const combaciano = (celle) => celle.length === serie.quando.length * serie.griglia.celle.length;
  attesa ||= leggiCelle()
    .then(async (celle) => {
      const vecchie = !combaciano(celle);
      if (vecchie) {
        [celle] = await Promise.all([leggiCelle({ cache: 'reload' }), carica({ cache: 'reload' })]);
        if (!combaciano(celle)) throw new Error('Serie e celle non combaciano');
      }
      cubo = celle;
      if (vecchie) {
        controllo();
        disegna();
      }
    })
    .catch((errore) => {
      attesa = null;
      throw errore;
    });
  return attesa;
}

const eSettore = (dove) => typeof dove === 'string';
const settore = (id) => serie.settori.find((s) => s.id === id);

function grezzi(dove) {
  if (eSettore(dove)) return serie.valori[dove];
  const quante = serie.griglia.celle.length;
  return serie.quando.map((_, i) => {
    const v = cubo[i * quante + dove.k];
    return v === VUOTO ? null : v / 10;
  });
}

/* La serie da guardare: solo i passaggi con un valore, con la misura scelta gia' applicata. */
function scelta() {
  const v = grezzi(stato.dove),
    meno = stato.misura === 'valore' ? null : serie.valori[stato.misura],
    righe = [];
  v.forEach((x, i) => {
    if (x === null || (meno && meno[i] === null)) return;
    righe.push({ i, v: meno ? x - meno[i] : x, giorno: serie.giorno[i], anno: serie.anno[i], mese: serie.mese[i] });
  });
  const atteso = ciclo(
    righe.map((r) => r.giorno),
    righe.map((r) => r.v),
  );
  righe.forEach((r) => (r.scarto = r.v - atteso(r.giorno)));
  return { righe, atteso };
}

/* ---------- testi ---------- */

const DATA = new Intl.DateTimeFormat('it-IT', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
const GIORNO = new Intl.DateTimeFormat('it-IT', { day: 'numeric', month: 'long', timeZone: 'UTC' });
const data = (i) => DATA.format(Date.parse(serie.quando[i]));
const FERMO = 21; // giorni: il controllo e' settimanale, dopo tre volte saltate va detto
const gradi = (v, segno = stato.misura !== 'valore') => {
  const x = Math.round(v * 10) / 10 || 0; // niente meno zero
  return `${segno && x > 0 ? '+' : ''}${num(x, 1)} °C`;
};
/* Un intervallo che non tocca lo zero non deve leggersi "da 0,0": in quel caso si aggiunge un decimale. */
const intervallo = (basso, alto) => {
  const fini = basso * alto > 0 && Math.min(Math.abs(basso), Math.abs(alto)) < 0.05,
    scrivi = (v) => (fini ? `${v > 0 ? '+' : ''}${num(v, 2)} °C` : gradi(v, true));
  return `da ${scrivi(basso).replace(' °C', '')} a ${scrivi(alto)}`;
};
const punto = ({ lng, lat }) => `${num(lat, 4)} N, ${num(lng, 4)} E`;
const nome = (dove) => (eSettore(dove) ? settore(dove).nome : `Cella ${punto(dove)}`);

function ultimo({ righe, atteso }) {
  const u = righe.at(-1),
    norma = fascia(
      righe.slice(0, -1).map((r) => r.giorno),
      righe.slice(0, -1).map((r) => r.scarto),
      atteso,
    ).reduce((a, b) => (Math.abs(b.giorno - u.giorno) < Math.abs(a.giorno - u.giorno) ? b : a)),
    [, , [solito, sopra, sotto], rispetto] = MISURE[stato.misura],
    giudizio = u.v > norma.alto ? sopra : u.v < norma.basso ? sotto : solito;
  $('#a-ultimo').innerHTML =
    `<p><b>${gradi(u.v)}</b><span>${rispetto ? `${rispetto},` : ''} ${data(u.i)}, ultimo passaggio</span></p>
    <p class="${giudizio === solito ? '' : 'fuori'}">${giudizio}: in questi giorni di solito fra ${gradi(norma.basso).replace(' °C', '')} e ${gradi(norma.alto)}</p>`;
}

/* Quanti passaggi ci sono e quando e' stata guardata l'ultima volta la fonte: chi legge deve sapere se il dato manca
   perche' c'erano nubi o perche' il controllo automatico si e' fermato. */
function controllo() {
  const { controllato, coperti } = serie,
    fermo = Date.now() - Date.parse(controllato) > FERMO * 864e5,
    p = $('#a-controllo');
  $('#a-quanti').textContent = serie.quando.length;
  p.classList.toggle('fuori', fermo);
  p.textContent = fermo
    ? `L'ultimo controllo dell'archivio Landsat è del ${DATA.format(Date.parse(controllato))}: possono mancare passaggi più recenti.`
    : `Archivio controllato il ${DATA.format(Date.parse(controllato))}.${
        coperti
          ? ` Dopo il ${GIORNO.format(Date.parse(serie.ultimo))} ${coperti === 1 ? 'un altro passaggio, coperto' : `altri ${coperti} passaggi, coperti`} da nubi.`
          : ''
      }`;
}

function numeri(righe) {
  const s = ordina(righe.map((r) => r.v)),
    t = tendenza(
      righe.map((r) => serie.decenni[r.i]),
      righe.map((r) => r.anno),
      righe.map((r) => r.scarto),
    ),
    voce = (che, valore) => `<div><dt>${che}</dt><dd>${valore}</dd></div>`;
  $('#a-numeri').innerHTML =
    voce('Passaggi', righe.length) +
    voce('Mediana', gradi(quantile(s, 0.5))) +
    voce('10°–90° percentile', `da ${gradi(quantile(s, 0.1)).replace(' °C', '')} a ${gradi(quantile(s, 0.9))}`) +
    voce(
      'Tendenza',
      t
        ? `${gradi(t.stima, true)} per decennio<small>Intervallo al 95%: ${intervallo(t.basso, t.alto)}. ${t.basso <= 0 && t.alto >= 0 ? 'Non si distingue da zero.' : 'Si distingue da zero, ma la serie è ancora corta.'}</small>`
        : 'Troppo pochi passaggi per calcolarla',
    );
}

function tabella(righe) {
  $('#a-tabella').innerHTML =
    `<thead><tr><th scope="col">Data</th><th scope="col">Landsat</th><th scope="col">°C</th></tr></thead><tbody>${[
      ...righe,
    ]
      .reverse()
      .map(
        (r) =>
          `<tr><td>${data(r.i)}</td><td>${serie.satellite[r.i]}</td><td>${gradi(r.v).replace(' °C', '')}</td></tr>`,
      )
      .join('')}</tbody>`;
}

/* ---------- pannello ---------- */

function disegna() {
  /* Una cella si puo' disegnare solo quando le celle sono arrivate. */
  if (
    !serie ||
    sezione !== 'analisi' ||
    tema !== 'temperatura' ||
    !(eSettore(stato.dove) || (cubo && 'k' in stato.dove))
  )
    return;
  const q = scelta(),
    [titolo, mesi] = PERIODI[stato.mesi],
    nelPeriodo = q.righe.filter((r) => mesi.includes(r.mese)),
    altri = q.righe.filter((r) => r.anno !== stato.anno),
    che = MISURE[stato.misura][1];
  $$('#a-dove [data-dove]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.dove === stato.dove));
  $('#a-punto').hidden = eSettore(stato.dove);
  $$('#a-misura button').forEach((b) => {
    b.setAttribute('aria-pressed', b.dataset.misura === stato.misura);
    b.disabled = b.dataset.misura === stato.dove;
  });
  $('#a-anno').value = stato.anno;
  $('#a-mesi').value = stato.mesi;
  $('#a-colora').setAttribute('aria-checked', stato.colora);
  $('#a-luogo').textContent = eSettore(stato.dove)
    ? `${settore(stato.dove).nome}. ${settore(stato.dove).dove}.`
    : `${nome(stato.dove)}, larga ${serie.griglia.lato} metri`;
  ultimo(q);
  cicloDellAnno($('#a-ciclo'), {
    punti: q.righe.map((r) => ({ ...r, testo: `${data(r.i)}: ${gradi(r.v)}` })),
    fascia: fascia(
      altri.map((r) => r.giorno),
      altri.map((r) => r.scarto),
      q.atteso,
    ),
    mesi,
    anno: stato.anno,
    segno: stato.misura !== 'valore',
    etichetta: esc(`${che}, ${nome(stato.dove)}: i passaggi del ${stato.anno} e la fascia degli altri anni`),
  });
  $('#a-chiave-anno').textContent = stato.anno;
  annoPerAnno(
    $('#a-anni'),
    {
      punti: nelPeriodo.map((r) => ({ anno: r.anno, v: r.scarto })),
      mediane: serie.anni.map((anno) => {
        const v = nelPeriodo.filter((r) => r.anno === anno).map((r) => r.scarto),
          m = v.length ? mediana(v) : null;
        return {
          anno,
          v: m,
          testo:
            m === null ? '' : `${anno}: ${gradi(m, true)}, ${v.length} ${v.length === 1 ? 'passaggio' : 'passaggi'}`,
        };
      }),
      anno: stato.anno,
      etichetta: esc(`Scarto dal valore tipico, ${titolo.toLowerCase()}, anno per anno`),
    },
    (anno) => cambia({ anno }),
  );
  numeri(nelPeriodo);
  tabella(nelPeriodo);
  annuncia('stato');
}

async function cambia(nuovo) {
  Object.assign(stato, nuovo);
  if (stato.misura === stato.dove) stato.misura = 'valore';
  if (!eSettore(stato.dove)) await caricaCelle();
  disegna();
  sullaMappa();
}

/* Il file contiene i passaggi che si vedono: il periodo scelto e' anche nel nome. */
function csv() {
  const righe = scelta().righe.filter((r) => PERIODI[stato.mesi][1].includes(r.mese)),
    dove = eSettore(stato.dove) ? stato.dove : `${stato.dove.lat.toFixed(5)}N_${stato.dove.lng.toFixed(5)}E`,
    colonna = { valore: 'temperatura_c', mare: 'differenza_dal_mare_c', laguna: 'differenza_dalla_laguna_c' }[
      stato.misura
    ],
    testo = [
      `data,satellite,luogo,${colonna}`,
      ...righe.map((r) => `${serie.quando[r.i]},${serie.satellite[r.i]},${dove},${r.v.toFixed(2)}`),
    ],
    a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([`${testo.join('\n')}\n`], { type: 'text/csv' }));
  a.download = `open-stagnone_temperatura_${dove}_${stato.mesi}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

/* ---------- mappa ---------- */

/* Dall'angolo di una cella alle coordinate: gli stessi polinomi che servono per il percorso inverso. */
function angolo(colonna, riga) {
  const { nx, ny, lon, lat } = serie.griglia,
    [lon0, lat0] = catalogo.centro;
  return [
    lon0 + polinomio(lon, colonna - nx / 2, riga - ny / 2),
    lat0 + polinomio(lat, colonna - nx / 2, riga - ny / 2),
  ];
}

function cellaIn({ lng, lat }) {
  const { col, riga, nx, ny } = serie.griglia,
    [lon0, lat0] = catalogo.centro,
    c = Math.floor(polinomio(col, lng - lon0, lat - lat0)),
    r = Math.floor(polinomio(riga, lng - lon0, lat - lat0));
  if (c < 0 || r < 0 || c >= nx || r >= ny) return null;
  const k = serie.posto.get(r * nx + c);
  return k === undefined ? null : { k, c, r, lng, lat };
}

function tinta(v) {
  const x = Math.max(0, Math.min(1, (v / ESTREMO + 1) / 2)) * (COLORI.length - 1),
    i = Math.min(COLORI.length - 2, Math.floor(x)),
    rgb = (c) => [1, 3, 5].map((k) => parseInt(c.slice(k, k + 2), 16)),
    [a, b] = [rgb(COLORI[i]), rgb(COLORI[i + 1])];
  return a.map((n, k) => n + (b[k] - n) * (x - i));
}

function immagine() {
  const { nx, ny, celle } = serie.griglia,
    mesi = PERIODI[stato.mesi][1],
    scelti = serie.mese.flatMap((m, i) => (mesi.includes(m) ? [i] : [])),
    valori = mappaDeiMesi(cubo, celle.length, scelti, serie.valori.laguna, VUOTO),
    piccola = new OffscreenCanvas(nx, ny),
    p = piccola.getContext('2d'),
    dati = p.createImageData(nx, ny);
  celle.forEach((cella, k) => {
    if (!Number.isFinite(valori[k])) return;
    const c = cella % nx,
      r = (cella - c) / nx,
      forza = Math.min(1, Math.max(0, (c - OVEST) / 5), r / 5, (ny - 1 - r) / 5);
    dati.data.set([...tinta(valori[k]), forza * 255], cella * 4);
  });
  p.putImageData(dati, 0, 0);
  const grande = document.createElement('canvas');
  [grande.width, grande.height] = [nx * 6, ny * 6];
  const g = grande.getContext('2d');
  g.imageSmoothingQuality = 'high';
  g.filter = 'blur(3px)'; // mezza cella: toglie i gradini lungo la riva
  g.drawImage(piccola, 0, 0, grande.width, grande.height);
  return { url: grande.toDataURL(), quanti: scelti.length };
}

const LIVELLI = ['analisi-mappa', 'analisi-bordi', 'analisi-scelto', 'analisi-cella', 'analisi-mirino', 'analisi-nomi'];
const VUOTA = { type: 'FeatureCollection', features: [] };

async function creaLivelli() {
  if (mappa.getSource('analisi-settori')) return;
  const settori = await leggi('dati/temperatura/settori.geojson'),
    { nx, ny } = serie.griglia,
    sotto = primoNome();
  if (mappa.getSource('analisi-settori')) return;
  settori.features = settori.features.filter((f) => f.properties.id !== 'laguna');
  const nomi = settori.features.map(({ properties: p }) => ({
    type: 'Feature',
    properties: { nome: p.nome },
    geometry: { type: 'Point', coordinates: [p.lon, p.lat] },
  }));
  mappa.addSource('analisi-mappa', {
    type: 'image',
    url: 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
    coordinates: [angolo(0, 0), angolo(nx, 0), angolo(nx, ny), angolo(0, ny)],
  });
  mappa.addSource('analisi-settori', { type: 'geojson', data: settori, attribution: 'Landsat, USGS' });
  mappa.addSource('analisi-cella', { type: 'geojson', data: VUOTA });
  mappa.addSource('analisi-nomi', { type: 'geojson', data: { type: 'FeatureCollection', features: nomi } });
  mappa.addLayer(
    {
      id: 'analisi-mappa',
      type: 'raster',
      source: 'analisi-mappa',
      paint: { 'raster-opacity': 0.88, 'raster-fade-duration': 0 },
    },
    sotto,
  );
  mappa.addLayer(
    {
      id: 'analisi-bordi',
      type: 'line',
      source: 'analisi-settori',
      paint: { 'line-color': '#ffffff', 'line-width': 1.3, 'line-opacity': 0.85 },
    },
    sotto,
  );
  mappa.addLayer(
    {
      id: 'analisi-scelto',
      type: 'line',
      source: 'analisi-settori',
      paint: { 'line-color': '#ffffff', 'line-width': 4 },
      filter: ['==', ['get', 'id'], ''],
    },
    sotto,
  );
  mappa.addLayer(
    {
      id: 'analisi-cella',
      type: 'line',
      source: 'analisi-cella',
      paint: { 'line-color': '#ff7d98', 'line-width': 3.5 },
    },
    sotto,
  );
  /* Da lontano una cella e' un puntino: un cerchio attorno aiuta a trovarla. */
  mappa.addLayer(
    {
      id: 'analisi-mirino',
      type: 'circle',
      source: 'analisi-cella',
      maxzoom: 14,
      filter: ['==', ['geometry-type'], 'Point'],
      paint: {
        'circle-radius': 13,
        'circle-opacity': 0,
        'circle-stroke-color': '#ff7d98',
        'circle-stroke-width': 3,
      },
    },
    sotto,
  );
  mappa.addLayer({
    id: 'analisi-nomi',
    type: 'symbol',
    source: 'analisi-nomi',
    layout: {
      'text-field': ['get', 'nome'],
      'text-font': ['Stagnone Bold'],
      'text-size': 14,
      'text-padding': 1,
      'symbol-placement': 'point',
    },
    paint: { 'text-color': '#0a2c33', 'text-halo-color': '#ffffff', 'text-halo-width': 1.8 },
  });
}

function vedi(si) {
  for (const id of LIVELLI) if (mappa.getLayer(id)) mappa.setLayoutProperty(id, 'visibility', si ? 'visible' : 'none');
}

let giro = 0;
async function sullaMappa() {
  const mio = ++giro;
  await creaLivelli();
  if (sezione !== 'analisi' || tema !== 'temperatura') return;
  vedi(true);
  mappa.setFilter('analisi-scelto', ['==', ['get', 'id'], eSettore(stato.dove) ? stato.dove : '']);
  const c = stato.dove,
    contorno = eSettore(c)
      ? VUOTA
      : {
          type: 'GeometryCollection',
          geometries: [
            { type: 'Point', coordinates: angolo(c.c + 0.5, c.r + 0.5) },
            {
              type: 'LineString',
              coordinates: [
                [0, 0],
                [1, 0],
                [1, 1],
                [0, 1],
                [0, 0],
              ].map(([x, y]) => angolo(c.c + x, c.r + y)),
            },
          ],
        };
  mappa.getSource('analisi-cella').setData(contorno);
  mappa.setLayoutProperty('analisi-mappa', 'visibility', stato.colora ? 'visible' : 'none');
  if (!stato.colora) return altraLegenda('analisi', '');
  await caricaCelle();
  if (mio !== giro || sezione !== 'analisi' || tema !== 'temperatura') return;
  const { url, quanti } = immagine();
  mappa.getSource('analisi-mappa').updateImage({ url });
  altraLegenda(
    'analisi',
    `<section><h2>Temperatura, ${esc(PERIODI[stato.mesi][0].toLowerCase())}</h2>${legenda({
      legenda: {
        colori: COLORI,
        intervallo: [-ESTREMO, ESTREMO],
        titolo: `Scarto dal valore mediano della laguna, ${quanti} passaggi`,
        tacche: [
          [-2, '−2'],
          [-1, '−1'],
          [0, '0'],
          [1, '+1'],
          [2, '+2 °C'],
        ],
      },
    })}</section>`,
  );
}

async function tocco(dove) {
  const cella = cellaIn(dove);
  if (!cella) return avviso('Qui non ci sono dati: vicino a riva il sensore mescola acqua e terra.');
  await cambia({ dove: cella });
  $('#a-dove').scrollLeft = 0;
}

/* ---------- entrare e uscire ---------- */

async function entra() {
  prima ??= [...accesi];
  soltanto([]);
  mappa.getContainer().classList.add('mirino');
  $$('#a-che button').forEach((b) => b.setAttribute('aria-selected', b.dataset.che === tema));
  for (const t of TEMI) $(`#a-${t}`).hidden = tema !== t;
  if (tema === 'riva') {
    const sposta = !ferma;
    ferma = false;
    deviaClic(toccoRiva);
    return entraRiva(sposta);
  }
  if (tema === 'acqua' || tema === 'profondita') {
    if (!ferma) inquadra(catalogo.vista);
    ferma = false;
    deviaClic(tema === 'acqua' ? toccoAcqua : toccoProfili);
    return tema === 'acqua' ? entraAcqua() : entraProfili();
  }
  try {
    if (!serie) await carica();
  } catch (errore) {
    console.error(errore);
    return avviso('La serie di temperatura non è disponibile.');
  }
  if (sezione !== 'analisi' || tema !== 'temperatura') return;
  deviaClic(tocco);
  controllo();
  $('#a-anno').innerHTML = [...serie.anni]
    .reverse()
    .map((a) => `<option>${a}</option>`)
    .join('');
  $('#a-dove').innerHTML = `<button id="a-punto" aria-pressed="true" hidden>Cella scelta</button>${serie.settori
    .map((s) => `<button data-dove="${s.id}" aria-pressed="false">${esc(s.nome)}</button>`)
    .join('')}`;
  if (!ferma) inquadra(catalogo.vista);
  ferma = false;
  if (Array.isArray(stato.dove)) {
    const [lat, lng] = [stato.dove[1], stato.dove[0]];
    stato.dove = cellaIn({ lng, lat }) || 'laguna';
  } else if (!settore(stato.dove)) stato.dove = 'laguna';
  await cambia({});
}

function esci() {
  deviaClic(null);
  mappa.getContainer().classList.remove('mirino');
  vedi(false);
  esciAcqua();
  esciProfili();
  esciRiva();
  if (prima) soltanto(prima);
  prima = null;
}

/* Fra una linguetta e l'altra la vista sulla mappa resta dov'e'; la riva invece riguarda un posto solo. */
function passaA(nuovo) {
  if (nuovo === tema) return;
  vedi(false);
  esciAcqua();
  esciProfili();
  esciRiva();
  giro++; // una mappa dei mesi ancora in preparazione non deve comparire
  ferma = tema !== 'riva' && nuovo !== 'riva';
  tema = nuovo;
  entra();
  annuncia('stato');
}

/* Un indirizzo condiviso puo' dire luogo, misura, mesi e anno. */
function ricorda(q = {}) {
  if (TEMI.includes(q.che)) tema = q.che;
  const coordinate = q.dove?.split(',').map(Number);
  if (coordinate?.length === 2 && coordinate.every(Number.isFinite)) stato.dove = coordinate;
  else if (q.dove) stato.dove = q.dove;
  if (MISURE[q.misura]) stato.misura = q.misura;
  if (PERIODI[q.mesi]) stato.mesi = q.mesi;
  if (q.anno) stato.anno = +q.anno;
}

export function avviaAnalisi(q, vistaDecisa) {
  $('#a-misura').innerHTML = Object.entries(MISURE)
    .map(([id, [testo]]) => `<button data-misura="${id}" aria-pressed="false">${testo}</button>`)
    .join('');
  $('#a-mesi').innerHTML = Object.entries(PERIODI)
    .map(([id, [testo]]) => `<option value="${id}">${testo}</option>`)
    .join('');
  $('#a-dove').onclick = (e) => {
    const b = e.target.closest('[data-dove]');
    if (b) cambia({ dove: b.dataset.dove });
  };
  $('#a-misura').onclick = (e) => {
    const b = e.target.closest('button');
    if (b && !b.disabled) cambia({ misura: b.dataset.misura });
  };
  $('#a-anno').onchange = (e) => cambia({ anno: +e.target.value });
  $('#a-mesi').onchange = (e) => cambia({ mesi: e.target.value });
  $('#a-colora').onclick = () => cambia({ colora: !stato.colora });
  $('#a-csv').onclick = csv;
  $('#a-che').onclick = (e) => {
    const b = e.target.closest('[data-che]');
    if (b) passaA(b.dataset.che);
  };
  ricorda(q);
  avviaAcqua(q);
  avviaProfili(q?.profilo);
  avviaRiva(q?.estate);
  ascolta('tema', (t) => TEMI.includes(t) && (tema = t)); // chi manda qui puo' dire quale linguetta aprire
  ascolta('cambio', ({ da, a }) => {
    if (a === 'analisi' && da !== 'analisi') entra();
    if (da === 'analisi' && a !== 'analisi') esci();
  });
  let larga = 0;
  new ResizeObserver(([{ contentRect }]) => {
    const nuova = Math.round(contentRect.width);
    if (nuova && nuova !== larga) requestAnimationFrame(disegna);
    larga = nuova;
  }).observe($('#a-ciclo'));
  if (sezione === 'analisi') {
    ferma = vistaDecisa;
    entra();
  }
}
