/* Analisi. Temperatura superficiale nel tempo, per settore o per singola cella, con la mappa dei mesi scelti. Le misure
   fatte in acqua sono in acqua.js, il ricambio calcolato dal modello in ricambio.js, le profondita' in profili.js, la riva
   in riva.js e costa.js. */

import { $, $$, annuncia, ascolta, avviso, esc, leggi, leggiCompresso, num } from './comuni.js';
import { inInglese, traduciSettore } from './lingua.js';
import { sostituto } from './colori.js';
import { avviaAcqua, entraAcqua, esciAcqua, statoAcqua, toccoAcqua } from './acqua.js';
import { ciclo, fascia, mappaDeiMesi, mediana, ordina, quantile, tendenza } from './calcoli.js';
import { annoPerAnno, cicloDellAnno } from './grafici.js';
import { NIENTE, VUOTA, angoliDi, cellaDi, immagineDoppia, segnoDi, sfuma } from './griglia.js';
import { inquadra, mappa, siVede } from './mappa.js';
import { sezione } from './pannello.js';
import { avviaProfili, entraProfili, esciProfili, statoProfili, toccoProfili } from './profili.js';
import {
  avviaRicambio,
  entraRicambio,
  esciRicambio,
  mostraRicambio,
  statoRicambio,
  toccoRicambio,
} from './ricambio.js';
import { avviaRiva, entraRiva, esciRiva, mostraRiva, statoRiva, toccoRiva } from './riva.js';
import { altraLegenda, legenda } from './schede.js';
import { accesi, catalogo, deviaClic, primoNome, soltanto } from './strati.js';

const VUOTO = -32768;
const PERIODI = {
  estate: ['Luglio e agosto', [7, 8], 'July and August'],
  autunno: ['Settembre–novembre', [9, 10, 11], 'September–November'],
  inverno: ['Dicembre–febbraio', [12, 1, 2], 'December–February'],
  primavera: ['Marzo–maggio', [3, 4, 5], 'March–May'],
  anno: ['Tutto l’anno', [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], 'All year'],
};
const nomePeriodo = (id) => (inInglese() ? PERIODI[id][2] : PERIODI[id][0]);
const MISURE = {
  valore: [
    'Temperatura',
    'Temperatura superficiale',
    ['Nella norma', 'Più caldo del solito', 'Più freddo del solito'],
    '',
  ],
  mare: [
    'ΔT dal mare',
    'Differenza dal Mare delle Egadi',
    ['Nella norma', 'Sopra il solito', 'Sotto il solito'],
    ' rispetto al Mare delle Egadi',
  ],
  laguna: [
    'ΔT dalla laguna',
    'Differenza dalla laguna',
    ['Nella norma', 'Sopra il solito', 'Sotto il solito'],
    ' rispetto a tutta la laguna',
  ],
};
const MISURE_EN = {
  valore: [
    'Temperature',
    'Surface temperature',
    ['Within normal range', 'Warmer than usual', 'Cooler than usual'],
    '',
  ],
  mare: [
    'ΔT vs sea',
    'Difference from the Egadi Sea',
    ['Within normal range', 'Above usual', 'Below usual'],
    ' relative to the Egadi Sea',
  ],
  laguna: [
    'ΔT vs lagoon',
    'Difference from the lagoon',
    ['Within normal range', 'Above usual', 'Below usual'],
    ' relative to the whole lagoon',
  ],
};
const misura = (id) => (inInglese() ? MISURE_EN[id] : MISURE[id]);
const RIFERIMENTO = { mare: 'egadi', laguna: 'laguna' }; // da quale zona si misura la differenza
const COLORI = ['#1c5a9c', '#7fb0d8', '#ecebe6', '#e39a6b', '#a93a17'];
const ESTREMO = 2; // gradi: oltre, il colore non cambia piu'

/* Da quando e con quali satelliti. */
const INIZI = { 2013: 'Landsat 8 e 9', 1984: 'Landsat 5, 7, 8 e 9' };

const stato = { dove: 'laguna', misura: 'valore', mesi: 'estate', anno: null, colora: true, dal: '2013' };
let serie, // quella che si guarda: passaggi, settori, mediane e, quando servono, le celle
  prima = null, // strati accesi quando si e' entrati, da ritrovare all'uscita
  ferma = false, // con un indirizzo condiviso la mappa resta dove dice l'indirizzo
  tema = 'temperatura';

const TEMI = ['temperatura', 'acqua', 'ricambio', 'profondita', 'riva'];

/* Il luogo com'e' scritto nell'indirizzo: un settore oppure longitudine e latitudine, anche prima di trovare la cella. */
const luogo = (d) =>
  typeof d === 'string' ? d : Array.isArray(d) ? d.join(',') : `${d.lng.toFixed(5)},${d.lat.toFixed(5)}`;
const ALTRI = { acqua: statoAcqua, ricambio: statoRicambio, profondita: statoProfili, riva: statoRiva };
export const statoAnalisi = () =>
  ALTRI[tema]
    ? { che: tema, ...ALTRI[tema]() }
    : {
        dal: stato.dal === '2013' ? null : stato.dal,
        dove: luogo(stato.dove),
        misura: stato.misura,
        mesi: stato.mesi,
        anno: stato.anno,
      };

/* ---------- dati ---------- */

/* Due serie. Quella di Landsat 8 e 9 comincia nel 2013 e si aggiorna da sola; quella lunga ha in piu' i passaggi di
   Landsat 5 e 7, gia' corretti, che non cambiano piu'. Ognuna tiene con se' le sue celle. */
const CARTELLA = 'dati/temperatura/';
let pronte = {};

function prepara(s) {
  s.giorno = s.quando.map((d) => Math.round((Date.parse(d) - Date.parse(`${d.slice(0, 4)}-01-01`)) / 864e5));
  s.anno = s.quando.map((d) => +d.slice(0, 4));
  s.mese = s.quando.map((d) => +d.slice(5, 7));
  s.decenni = s.quando.map((d) => (Date.parse(d) - Date.parse('2020-01-01')) / 864e5 / 3652.5);
  s.anni = [...new Set(s.anno)];
  /* Due griglie: celle da 90 metri in laguna e vicino a riva, da 270 nel mare fino alle Egadi. */
  for (const n of ['griglia', 'griglia_mare']) s[n] = { ...s[n], posto: new Map(s[n].celle.map((cella, k) => [cella, k])) };
  return s;
}

/* I passaggi vecchi e nuovi in un'unica fila: Landsat 7 ha volato anche insieme a Landsat 8, quindi si mescolano. */
function unisci(oggi, storica) {
  const quando = [...storica.quando, ...oggi.quando],
    ordine = quando.map((_, i) => i).sort((a, b) => quando[a].localeCompare(quando[b]) || a - b),
    fila = (vecchi, nuovi) => {
      const tutti = [...vecchi, ...nuovi];
      return ordine.map((i) => tutti[i]);
    };
  return {
    ...oggi,
    ordine,
    storici: storica.quando.length,
    quando: fila(storica.quando, oggi.quando),
    satellite: fila(storica.satellite, oggi.satellite),
    gruppo: fila(
      storica.gruppo,
      oggi.quando.map(() => null),
    ),
    valori: Object.fromEntries(Object.entries(oggi.valori).map(([k, v]) => [k, fila(storica.valori[k], v)])),
    taratura: storica.taratura,
  };
}

async function carica(opzioni) {
  const dal = stato.dal;
  if (opzioni) pronte = {};
  if (!pronte[dal]) {
    const [oggi, storica] = await Promise.all([
      leggi(`${CARTELLA}serie.json`, 'json', opzioni),
      dal === '1984' ? leggi(`${CARTELLA}storica.json`, 'json', opzioni) : null,
    ]);
    pronte[dal] = prepara(storica ? unisci(oggi, storica) : oggi);
  }
  if (dal !== stato.dal) return; // nel frattempo e' stata scelta l'altra
  serie = pronte[dal];
  if (!serie.anni.includes(stato.anno)) stato.anno = serie.anni.at(-1);
}

/* Un numero per cella e per passaggio, nell'ordine della serie. Null se la serie e le celle non hanno gli stessi passaggi. */
async function leggiGriglia(s, griglia, nome, opzioni) {
  const quante = griglia.celle.length,
    apri = async (nome) => new Int16Array(await leggiCompresso(`${CARTELLA}${nome}.bin.gz`, opzioni)),
    [nuove, vecchie] = await Promise.all([apri(nome), s.ordine ? apri(`${nome}_storiche`) : new Int16Array()]),
    storici = s.storici || 0;
  if (vecchie.length !== storici * quante || nuove.length !== (s.quando.length - storici) * quante) return null;
  if (!s.ordine) return nuove;
  const fila = new Int16Array(s.quando.length * quante);
  s.ordine.forEach((da, a) => {
    const i = da < storici ? da : da - storici;
    fila.set((da < storici ? vecchie : nuove).subarray(i * quante, (i + 1) * quante), a * quante);
  });
  return fila;
}

async function leggiCelle(s, opzioni) {
  const cubi = await Promise.all([
    leggiGriglia(s, s.griglia, 'celle', opzioni),
    leggiGriglia(s, s.griglia_mare, 'celle_mare', opzioni),
  ]);
  if (!cubi.every(Boolean)) return false;
  [s.griglia.cubo, s.griglia_mare.cubo] = cubi;
  return true;
}

/* Le celle pesano da due a sei megabyte: si scaricano solo quando servono. Se nel frattempo il sito e' stato aggiornato,
   serie e celle hanno un numero di passaggi diverso e i valori finirebbero nelle date sbagliate: allora si rilegge tutto. */
function caricaCelle() {
  const s = serie;
  s.attesa ||= leggiCelle(s)
    .then(async (celle) => {
      s.pronta = celle;
      if (celle) return;
      await carica({ cache: 'reload' });
      const nuova = serie;
      nuova.pronta = await leggiCelle(nuova, { cache: 'reload' });
      if (!nuova.pronta) throw new Error('Serie e celle non combaciano');
      nuova.attesa = Promise.resolve();
      controllo();
      disegna();
    })
    .catch((errore) => {
      s.attesa = null;
      throw errore;
    });
  return s.attesa;
}

/* Con la rete lenta le celle tardano parecchi secondi: dopo un momento lo si dice. */
async function celleConAvviso() {
  if (serie.pronta) return;
  let detto = false;
  const tra = setTimeout(() => {
    detto = true;
    avviso(
      inInglese()
        ? 'Downloading cell data, one moment.'
        : 'Sto scaricando i dati delle celle, un momento.',
    );
  }, 700);
  try {
    await caricaCelle();
    if (detto) avviso('');
  } finally {
    clearTimeout(tra);
  }
}

const eSettore = (dove) => typeof dove === 'string';
const grigliaDi = (dove) => (dove.larga ? serie.griglia_mare : serie.griglia);
const settore = (id) => serie.settori.find((s) => s.id === id);

function grezzi(dove) {
  if (eSettore(dove)) return serie.valori[dove];
  const { celle, cubo } = grigliaDi(dove),
    quante = celle.length;
  return serie.quando.map((_, i) => {
    const v = cubo[i * quante + dove.k];
    return v === VUOTO ? null : v / 10;
  });
}

/* La serie da guardare: solo i passaggi con un valore, con la misura scelta gia' applicata. */
function scelta() {
  const v = grezzi(stato.dove),
    meno = stato.misura === 'valore' ? null : serie.valori[RIFERIMENTO[stato.misura]],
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

const DATA = {
  it: new Intl.DateTimeFormat('it-IT', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }),
  en: new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }),
};
const GIORNO = {
  it: new Intl.DateTimeFormat('it-IT', { day: 'numeric', month: 'long', timeZone: 'UTC' }),
  en: new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', timeZone: 'UTC' }),
};
const formattaData = (d, anno = true) => (anno ? DATA : GIORNO)[inInglese() ? 'en' : 'it'].format(Date.parse(d));
const data = (i) => formattaData(serie.quando[i]);
const FERMO = 21; // giorni: il controllo e' settimanale, dopo tre volte saltate va detto
const gradi = (v, segno = stato.misura !== 'valore') => {
  const x = Math.round(v * 10) / 10 || 0; // niente meno zero
  return `${segno && x > 0 ? '+' : ''}${num(x, 1)} °C`;
};
/* Un intervallo che non tocca lo zero non deve leggersi "da 0,0": in quel caso si aggiunge un decimale. */
const intervallo = (basso, alto) => {
  const fini = basso * alto > 0 && Math.min(Math.abs(basso), Math.abs(alto)) < 0.05,
    scrivi = (v) => (fini ? `${v > 0 ? '+' : ''}${num(v, 2)} °C` : gradi(v, true));
  return inInglese()
    ? `from ${scrivi(basso).replace(' °C', '')} to ${scrivi(alto)}`
    : `da ${scrivi(basso).replace(' °C', '')} a ${scrivi(alto)}`;
};
const punto = ({ lng, lat }) => `${num(lat, 4)} N, ${num(lng, 4)} E`;
const nome = (dove) => {
  if (eSettore(dove)) return traduciSettore(dove, settore(dove).nome).nome;
  return `${inInglese() ? 'Cell' : 'Cella'} ${punto(dove)}`;
};

function ultimo({ righe, atteso }) {
  const en = inInglese(),
    u = righe.at(-1),
    norma = fascia(
      righe.slice(0, -1).map((r) => r.giorno),
      righe.slice(0, -1).map((r) => r.scarto),
      atteso,
    ).reduce((a, b) => (Math.abs(b.giorno - u.giorno) < Math.abs(a.giorno - u.giorno) ? b : a)),
    [, , [solito, sopra, sotto], rispetto] = misura(stato.misura),
    giudizio = u.v > norma.alto ? sopra : u.v < norma.basso ? sotto : solito;
  $('#a-ultimo').innerHTML =
    `<p><b>${gradi(u.v)}</b><span>${rispetto ? `${rispetto},` : ''} ${data(u.i)}, ${en ? 'latest pass' : 'ultimo passaggio'}</span></p>
    <p class="${giudizio === solito ? '' : 'fuori'}">${giudizio}: ${
      en
        ? `usually between ${gradi(norma.basso).replace(' °C', '')} and ${gradi(norma.alto)} around these dates`
        : `in questi giorni di solito fra ${gradi(norma.basso).replace(' °C', '')} e ${gradi(norma.alto)}`
    }</p>`;
}

/* Quanti passaggi ci sono e quando e' stata guardata l'ultima volta la fonte: chi legge deve sapere se il dato manca
   perche' c'erano nubi o perche' il controllo automatico si e' fermato. */
function controllo() {
  const en = inInglese(),
    { controllato, coperti } = serie,
    fermo = Date.now() - Date.parse(controllato) > FERMO * 864e5,
    p = $('#a-controllo');
  $('#a-serie').textContent = en
    ? `since ${stato.dal}, from ${num(serie.quando.length)} passes of ${INIZI[stato.dal].replace(' e ', ' and ')}.`
    : `dal ${stato.dal}, da ${num(serie.quando.length)} passaggi di ${INIZI[stato.dal]}.`;
  p.classList.toggle('fuori', fermo);
  p.textContent = en
    ? fermo
      ? `The Landsat archive was last checked on ${formattaData(controllato)}: more recent passes may be missing.`
      : `Archive checked on ${formattaData(controllato)}.${
          coperti
            ? ` After ${formattaData(serie.ultimo, false)}, ${coperti === 1 ? 'one more pass, cloud-covered' : `${coperti} more passes, cloud-covered`}.`
            : ''
        }`
    : fermo
      ? `L'ultimo controllo dell'archivio Landsat è del ${formattaData(controllato)}: possono mancare passaggi più recenti.`
      : `Archivio controllato il ${formattaData(controllato)}.${
          coperti
            ? ` Dopo il ${formattaData(serie.ultimo, false)} ${coperti === 1 ? 'un altro passaggio, coperto' : `altri ${coperti} passaggi, coperti`} da nubi.`
            : ''
        }`;
}

/* Di quanto puo' sbagliare la correzione di un passaggio vecchio, in ognuna delle prove di taratura. Le differenze fra due
   luoghi nello stesso passaggio non ne risentono. */
function sbagli(righe) {
  if (!serie.taratura || stato.misura !== 'valore') return null;
  return serie.taratura.errori.map((e) =>
    righe.map(({ i, giorno }) => {
      if (serie.gruppo[i] === null) return 0;
      const w = (2 * Math.PI * (giorno + 1)) / 365.25;
      return e[serie.gruppo[i]] + e.at(-2) * Math.cos(w) + e.at(-1) * Math.sin(w);
    }),
  );
}

const certa = (t) => t && t.basso * t.alto > 0;
const quantoSale = (righe) =>
  tendenza(
    righe.map((r) => serie.decenni[r.i]),
    righe.map((r) => r.anno),
    righe.map((r) => r.scarto),
    sbagli(righe),
  );

function numeri(righe, t) {
  const en = inInglese(),
    s = ordina(righe.map((r) => r.v)),
    voce = (che, valore) => `<div><dt>${che}</dt><dd>${valore}</dd></div>`;
  $('#a-numeri').innerHTML =
    voce(en ? 'Passes' : 'Passaggi', righe.length) +
    voce(en ? 'Median' : 'Mediana', gradi(quantile(s, 0.5))) +
    voce(
      en ? '10th–90th percentile' : '10°–90° percentile',
      `${en ? 'from' : 'da'} ${gradi(quantile(s, 0.1)).replace(' °C', '')} ${en ? 'to' : 'a'} ${gradi(quantile(s, 0.9))}`,
    ) +
    voce(
      en ? 'Trend' : 'Tendenza',
      t
        ? `${gradi(t.stima, true)} ${en ? 'per decade' : 'per decennio'}<small>${en ? '95% interval:' : 'Intervallo al 95%:'} ${intervallo(t.basso, t.alto)}. ${
            certa(t)
              ? en
                ? `Distinguishable from zero${stato.dal === '2013' ? ', though the series is still short' : ''}.`
                : `Si distingue da zero${stato.dal === '2013' ? ', ma la serie è ancora corta' : ''}.`
              : en
                ? 'Indistinguishable from zero.'
                : 'Non si distingue da zero.'
          }</small>`
        : en
          ? 'Too few passes to compute'
          : 'Troppo pochi passaggi per calcolarla',
    );
}

function tabella(righe) {
  $('#a-tabella').innerHTML =
    `<thead><tr><th scope="col">${inInglese() ? 'Date' : 'Data'}</th><th scope="col">Landsat</th><th scope="col">°C</th></tr></thead><tbody>${[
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
    !(eSettore(stato.dove) || (serie.pronta && 'k' in stato.dove))
  )
    return;
  const en = inInglese(),
    q = scelta(),
    titolo = nomePeriodo(stato.mesi),
    mesi = PERIODI[stato.mesi][1],
    nelPeriodo = q.righe.filter((r) => mesi.includes(r.mese)),
    altri = q.righe.filter((r) => r.anno !== stato.anno),
    che = misura(stato.misura)[1],
    t = quantoSale(nelPeriodo);
  $$('#a-dal button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.dal === stato.dal));
  $$('#a-dove [data-dove]').forEach((b) => b.setAttribute('aria-pressed', b.dataset.dove === stato.dove));
  $('#a-punto').hidden = eSettore(stato.dove);
  $$('#a-misura button').forEach((b) => {
    b.setAttribute('aria-pressed', b.dataset.misura === stato.misura);
    b.disabled = RIFERIMENTO[b.dataset.misura] === stato.dove;
  });
  $('#a-anno').value = stato.anno;
  $('#a-mesi').value = stato.mesi;
  $('#a-colora').setAttribute('aria-checked', stato.colora);
  if (eSettore(stato.dove)) {
    const s = settore(stato.dove),
      loc = traduciSettore(stato.dove, s.nome, s.dove);
    $('#a-luogo').textContent = `${loc.nome}. ${loc.dove}.`;
  } else {
    $('#a-luogo').textContent = en
      ? `${nome(stato.dove)}, ${grigliaDi(stato.dove).lato} metres wide`
      : `${nome(stato.dove)}, larga ${grigliaDi(stato.dove).lato} metri`;
  }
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
    etichetta: esc(
      en
        ? `${che}, ${nome(stato.dove)}: ${stato.anno} passes and the band of other years`
        : `${che}, ${nome(stato.dove)}: i passaggi del ${stato.anno} e la fascia degli altri anni`,
    ),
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
            m === null
              ? ''
              : `${anno}: ${gradi(m, true)}, ${v.length} ${
                  v.length === 1 ? (en ? 'pass' : 'passaggio') : en ? 'passes' : 'passaggi'
                }`,
        };
      }),
      anno: stato.anno,
      retta: certa(t) && ((anno) => t.zero + (t.stima * (anno + 0.5 - 2020)) / 10),
      etichetta: esc(
        en
          ? `Difference from typical value, ${titolo.toLowerCase()}, year by year`
          : `Scarto dal valore tipico, ${titolo.toLowerCase()}, anno per anno`,
      ),
    },
    (anno) => cambia({ anno }),
  );
  $('#a-chiave-retta').hidden = !certa(t);
  numeri(nelPeriodo, t);
  tabella(nelPeriodo);
  annuncia('stato');
}

/* L'introduzione, i file da scaricare e gli anni fra cui scegliere dipendono dalla serie. */
function presenta() {
  controllo();
  for (const id of ['#a-corretti', '#a-storiche']) $(id).hidden = !serie.storici;
  $('#a-anno').innerHTML = [...serie.anni]
    .reverse()
    .map((a) => `<option>${a}</option>`)
    .join('');
}

async function daQuando(dal) {
  const era = stato.dal;
  stato.dal = dal;
  try {
    await carica();
  } catch (errore) {
    console.error(errore);
    stato.dal = era;
    return avviso(
      inInglese()
        ? 'The time series from 1984 is not available.'
        : 'La serie dal 1984 non è disponibile.',
    );
  }
  if (stato.dal !== dal) return;
  presenta();
  await cambia({});
}

async function cambia(nuovo) {
  Object.assign(stato, nuovo);
  if (RIFERIMENTO[stato.misura] === stato.dove) stato.misura = 'valore';
  if (!eSettore(stato.dove)) {
    try {
      await celleConAvviso();
    } catch (errore) {
      console.error(errore);
      avviso(
        inInglese()
          ? 'Cell data could not be loaded. Staying on the whole lagoon for now.'
          : 'I dati delle celle non sono arrivati. Intanto resta tutta la laguna.',
      );
      Object.assign(stato, { dove: 'laguna', misura: 'valore' });
    }
  }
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
  a.download = `open-stagnone_temperatura_${dove}_${stato.mesi}${stato.dal === '2013' ? '' : `_dal${stato.dal}`}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

/* ---------- mappa ---------- */

/* La cella sotto un punto: quella fitta se c'e', altrimenti quella larga del mare. */
function cellaIn({ lng, lat }) {
  for (const g of [serie.griglia, serie.griglia_mare]) {
    const q = cellaDi(g, { lng, lat }),
      k = q && g.posto.get(q.r * g.nx + q.c);
    if (q && k !== undefined) return { ...q, k, lng, lat, larga: g === serie.griglia_mare };
  }
  return null;
}

/* Guardando la laguna i colori dicono lo scarto dalla laguna; guardando il mare, lo scarto dalle Egadi, il
   riferimento lontano. Rispetto alla laguna
   d'estate il mare sarebbe tutto dello stesso blu. */
const MARI = ['bassi', 'costiera', 'nord_fuori', 'lingua', 'egadi'];
const inMare = () => (eSettore(stato.dove) ? MARI.includes(stato.dove) : stato.dove.larga || serie.griglia.forza[stato.dove.k] !== 'L');

function immagine() {
  const { griglia, griglia_mare: larga } = serie,
    confronto = serie.valori[inMare() ? 'egadi' : 'laguna'],
    mesi = PERIODI[stato.mesi][1],
    scelti = serie.mese.flatMap((m, i) => (mesi.includes(m) ? [i] : [])),
    /* Verso il bordo ogni griglia si dissolve: quanto, lo dice una cifra per cella. */
    pixel = (g) => {
      const valori = mappaDeiMesi(g.cubo, g.celle.length, scelti, confronto, VUOTO);
      return (cella) => {
        const k = g.posto.get(cella),
          v = valori[k];
        if (!Number.isFinite(v)) return null;
        return [...sfuma(COLORI, (v / ESTREMO + 1) / 2), g.forza[k] === 'L' ? 255 : (g.forza[k] / 9) * 255];
      };
    },
    url = immagineDoppia(larga, pixel(larga), griglia, pixel(griglia), larga.fitta);
  return { url, quanti: scelti.filter((i) => confronto[i] !== null).length };
}

const LIVELLI = ['analisi-mappa', 'analisi-bordi', 'analisi-scelto', 'analisi-cella', 'analisi-mirino', 'analisi-nomi'];

/* I settori di mare escono dall'inquadratura della laguna: scegliendone uno la mappa si allarga quanto basta. */
const riquadri = {};
function vistaDi(id) {
  const [[o, s], [e, n]] = catalogo.vista,
    /* Una cella al largo sta fuori dall'inquadratura della laguna, come le zone di mare. */
    [a, b] = eSettore(id)
      ? (MARI.includes(id) && riquadri[id]) || catalogo.vista
      : [[id.lng - 0.02, id.lat - 0.015], [id.lng + 0.02, id.lat + 0.015]];
  return [
    [Math.min(o, a[0]), Math.min(s, a[1])],
    [Math.max(e, b[0]), Math.max(n, b[1])],
  ];
}
function allarga(id) {
  if (MARI.includes(id) && riquadri[id] && !siVede(riquadri[id])) inquadra(vistaDi(id));
}

/* Il pulsante del settore scelto si porta in vista: sono piu' di quanti ne stiano nella riga. */
function mostraScelto() {
  const riga = $('#a-dove'),
    b = $('[data-dove][aria-pressed=true]', riga);
  if (!b) return;
  const [r, s] = [riga, b].map((e) => e.getBoundingClientRect());
  riga.scrollLeft += s.left - r.left - (r.width - s.width) / 2;
}

let settoriBase = [];
const nomiSettori = () => ({
  type: 'FeatureCollection',
  features: settoriBase.map(({ properties: p }) => ({
    type: 'Feature',
    properties: { nome: traduciSettore(p.id, p.nome).nome },
    geometry: { type: 'Point', coordinates: [p.lon, p.lat] },
  })),
});

async function creaLivelli() {
  if (mappa.getSource('analisi-settori')) return;
  const settori = await leggi('dati/temperatura/settori.geojson'),
    sotto = primoNome();
  if (mappa.getSource('analisi-settori')) return;
  for (const { properties, geometry } of settori.features) {
    const punti = geometry.coordinates.flat(geometry.type === 'Polygon' ? 1 : 2),
      [x, y] = [0, 1].map((i) => punti.map((p) => p[i]));
    riquadri[properties.id] = [
      [Math.min(...x), Math.min(...y)],
      [Math.max(...x), Math.max(...y)],
    ];
  }
  settori.features = settori.features.filter((f) => f.properties.id !== 'laguna');
  settoriBase = settori.features;
  mappa.addSource('analisi-mappa', {
    type: 'image',
    url: NIENTE,
    coordinates: angoliDi(serie.griglia_mare),
  });
  mappa.addSource('analisi-settori', { type: 'geojson', data: settori, attribution: 'Landsat, USGS' });
  mappa.addSource('analisi-cella', { type: 'geojson', data: VUOTA });
  mappa.addSource('analisi-nomi', { type: 'geojson', data: nomiSettori() });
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
      paint: { 'line-color': sostituto('#ff7d98'), 'line-width': 3.5 },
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
        'circle-stroke-color': sostituto('#ff7d98'),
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
  mappa.getSource('analisi-cella').setData(eSettore(stato.dove) ? VUOTA : segnoDi(grigliaDi(stato.dove), stato.dove));
  mappa.setLayoutProperty('analisi-mappa', 'visibility', stato.colora ? 'visible' : 'none');
  if (!stato.colora) return altraLegenda('analisi', '');
  const en = inInglese(),
    titolo = `<h2>${en ? 'Temperature' : 'Temperatura'}, ${esc(nomePeriodo(stato.mesi).toLowerCase())}</h2>`,
    spiega = (testo) => altraLegenda('analisi', `<section>${titolo}${testo}</section>`),
    superata = () => mio !== giro || sezione !== 'analisi' || tema !== 'temperatura';
  if (!serie.pronta)
    spiega(`<p>${en ? 'Downloading the map…' : 'Sto scaricando la mappa…'}</p>`);
  try {
    await caricaCelle();
  } catch (errore) {
    console.error(errore);
    if (superata()) return;
    mappa.setLayoutProperty('analisi-mappa', 'visibility', 'none');
    return spiega(
      `<p>${
        en
          ? 'The map could not be loaded. Check your connection and try again.'
          : 'La mappa non è arrivata. Controlla la connessione e riprova.'
      }</p>`,
    );
  }
  if (superata()) return;
  const { url, quanti } = immagine();
  mappa.getSource('analisi-mappa').updateImage({ url });
  spiega(
    legenda({
      legenda: {
        colori: COLORI,
        intervallo: [-ESTREMO, ESTREMO],
        titolo: en
          ? `Difference from ${inMare() ? 'the Egadi Sea' : 'lagoon median'}, ${quanti} passes`
          : `Scarto ${inMare() ? 'dal Mare delle Egadi' : 'dal valore mediano della laguna'}, ${quanti} passaggi`,
        tacche: [
          [-2, '−2'],
          [-1, '−1'],
          [0, '0'],
          [1, '+1'],
          [2, '+2 °C'],
        ],
      },
    }),
  );
}

async function tocco(dove) {
  const cella = cellaIn(dove);
  if (!cella)
    return avviso(
      inInglese()
        ? 'No data here: close to shore the sensor mixes water and land.'
        : 'Qui non ci sono dati: vicino a riva il sensore mescola acqua e terra.',
    );
  await cambia({ dove: cella });
  $('#a-dove').scrollLeft = 0;
}

function popolaDove() {
  if (!serie) return;
  $('#a-dove').innerHTML = `<button id="a-punto" aria-pressed="true" hidden>${
    inInglese() ? 'Selected cell' : 'Cella scelta'
  }</button>${serie.settori
    .map(
      (s) =>
        `<button data-dove="${s.id}" aria-pressed="${s.id === stato.dove}">${esc(
          traduciSettore(s.id, s.nome).nome,
        )}</button>`,
    )
    .join('')}`;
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
  if (tema !== 'temperatura') {
    if (!ferma) inquadra(catalogo.vista);
    ferma = false;
    const [tocca, comincia] = {
      acqua: [toccoAcqua, entraAcqua],
      ricambio: [toccoRicambio, entraRicambio],
      profondita: [toccoProfili, entraProfili],
    }[tema];
    deviaClic(tocca);
    return comincia();
  }
  try {
    await carica();
  } catch (errore) {
    console.error(errore);
    return avviso(
      inInglese()
        ? 'The temperature series is not available.'
        : 'La serie di temperatura non è disponibile.',
    );
  }
  if (sezione !== 'analisi' || tema !== 'temperatura') return;
  deviaClic(tocco);
  presenta();
  popolaDove();
  if (Array.isArray(stato.dove)) {
    const [lat, lng] = [stato.dove[1], stato.dove[0]];
    stato.dove = cellaIn({ lng, lat }) || 'laguna';
  } else if (eSettore(stato.dove) && !settore(stato.dove)) stato.dove = 'laguna';
  /* I confini dei settori arrivano dopo: per il mare si aspettano, ma i grafici intanto si disegnano. */
  if (!ferma) {
    if (MARI.includes(stato.dove) || stato.dove.larga) creaLivelli().then(() => inquadra(vistaDi(stato.dove)));
    else inquadra(catalogo.vista);
  }
  ferma = false;
  await cambia({});
  mostraScelto();
}

function esci() {
  deviaClic(null);
  mappa.getContainer().classList.remove('mirino');
  vedi(false);
  esciAcqua();
  esciRicambio();
  esciProfili();
  esciRiva();
  if (prima) soltanto(prima);
  prima = null;
}

/* Cambiando i colori si ridisegna quello che si sta guardando, senza muovere la mappa. */
function ridisegna() {
  if (sezione !== 'analisi') return;
  vedi(false);
  esciAcqua();
  esciRicambio();
  esciProfili();
  esciRiva();
  giro++;
  ferma = true;
  entra();
}

/* Fra una linguetta e l'altra la vista sulla mappa resta dov'e'; la riva invece riguarda un posto solo. */
function passaA(nuovo) {
  if (nuovo === tema) return;
  vedi(false);
  esciAcqua();
  esciRicambio();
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
  if (INIZI[q.dal]) stato.dal = q.dal;
  if (q.anno) stato.anno = +q.anno;
}

function popolaControlliAnalisi() {
  const en = inInglese();
  $('#a-dal').innerHTML = [2013, 1984]
    .map(
      (dal) =>
        `<button data-dal="${dal}" aria-pressed="${String(dal) === stato.dal}">${en ? `Since ${dal}` : `Dal ${dal}`}</button>`,
    )
    .join('');
  $('#a-misura').innerHTML = Object.keys(MISURE)
    .map(
      (id) =>
        `<button data-misura="${id}" aria-pressed="${id === stato.misura}">${misura(id)[0]}</button>`,
    )
    .join('');
  $('#a-mesi').innerHTML = Object.keys(PERIODI)
    .map((id) => `<option value="${id}">${nomePeriodo(id)}</option>`)
    .join('');
  $('#a-mesi').value = stato.mesi;
}

export function avviaAnalisi(q, vistaDecisa) {
  ricorda(q);
  popolaControlliAnalisi();
  $('#a-dal').onclick = (e) => {
    const b = e.target.closest('button');
    if (b && b.dataset.dal !== stato.dal) daQuando(b.dataset.dal);
  };
  $('#a-dove').onclick = (e) => {
    const b = e.target.closest('[data-dove]');
    if (!b) return;
    cambia({ dove: b.dataset.dove });
    allarga(b.dataset.dove);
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
  avviaAcqua(q);
  avviaRicambio(q);
  avviaProfili(q?.profilo);
  avviaRiva(q);
  /* Chi manda qui puo' dire quale linguetta aprire e che cosa mostrare: "ricambio:aperture", "riva:costa", "temperatura:1984:lingua". */
  ascolta('tavolozza', ridisegna);
  ascolta('lingua', () => {
    popolaControlliAnalisi();
    if (mappa.getSource('analisi-nomi') && settoriBase.length) {
      mappa.getSource('analisi-nomi').setData(nomiSettori());
    }
    if (serie && sezione === 'analisi' && tema === 'temperatura') {
      popolaDove();
      presenta();
      disegna();
      sullaMappa();
    }
  });
  ascolta('tema', (t) => {
    const [quale, vista, dove] = t.split(':');
    if (!TEMI.includes(quale)) return;
    tema = quale;
    if (quale === 'temperatura') {
      if (INIZI[vista]) stato.dal = vista;
      if (dove) stato.dove = dove;
    } else if (quale === 'riva') mostraRiva(vista);
    else if (vista) mostraRicambio(vista);
  });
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
