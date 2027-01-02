/* Gestione bilingue IT/EN: stato della lingua, DOM statico con snapshot senza perdite, e traduzioni dei dati esterni. */

import { $, $$, annuncia } from './comuni.js';

const RICORDO = 'open-stagnone-lingua';

export const MESI =
  'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'.split(' ');
export const MESI_EN =
  'January February March April May June July August September October November December'.split(' ');
export const MESI_CORTI = ['Gen', 'Feb', 'Mar', 'Apr', 'Mag', 'Giu', 'Lug', 'Ago', 'Set', 'Ott', 'Nov', 'Dic'];
export const MESI_CORTI_EN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const INIZIALI_MESI = ['G', 'F', 'M', 'A', 'M', 'G', 'L', 'A', 'S', 'O', 'N', 'D'];
export const INIZIALI_MESI_EN = ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D'];

let attuale = 'it';

function inizializza() {
  const param = new URLSearchParams(location.search).get('lang');
  if (param === 'en' || param === 'it') {
    attuale = param;
    try {
      localStorage.setItem(RICORDO, param);
    } catch {
      /* senza memoria del browser vale solo per questa visita */
    }
    return;
  }
  try {
    const salvata = localStorage.getItem(RICORDO);
    if (salvata === 'en' || salvata === 'it') attuale = salvata;
  } catch {
    /* senza memoria del browser si parte in italiano */
  }
}

inizializza();

export const lingua = () => attuale;
export const inInglese = () => attuale === 'en';
export const campo = (ogg, prop) => (inInglese() && ogg?.[`${prop}_en`] !== undefined ? ogg[`${prop}_en`] : ogg?.[prop]);

/* ---------- traduzioni condivise di dati esterni ---------- */

const VENTI = {
  nord: 'north',
  'nord-est': 'northeast',
  est: 'east',
  'sud-est': 'southeast',
  sud: 'south',
  'sud-ovest': 'southwest',
  ovest: 'west',
  'nord-ovest': 'northwest',
};
export const traduciVento = (d) => (inInglese() ? VENTI[d] || d : d);

export function dataItToEn(testo) {
  if (!inInglese() || !testo) return testo;
  const m = String(testo).match(/^(\d{1,2})\s+([a-zàèéìòù]+)\s+(\d{4})$/i);
  if (!m) return testo;
  const idx = MESI.indexOf(m[2].toLowerCase());
  return idx >= 0 ? `${m[1]} ${MESI_EN[idx]} ${m[3]}` : testo;
}

const SETTORI_EN = {
  laguna: ['Whole lagoon', 'Both basins, excluding saltworks'],
  bocca_nord: ['Bocca Nord', 'Shallow waters behind Bocca Nord and San Teodoro'],
  nord: ['North', 'Around Santa Maria, south of the Bocca Nord flats'],
  centro: ['Centre', 'Around Mozia, from Santa Maria to the Posidonia barrier'],
  soglia: ['South sill', 'The shallower sill along Bocca Sud, off Punta dello Stagnone'],
  sud: ['South basin', 'The deeper basin, from the barrier to Marsala'],
  bassi: ['Coastal shallows', 'One to two metres of water along the seaward side of Isola Lunga'],
  costiera: ['Coastal strip', 'Shallow coastal water from Capo Lilibeo to Trapani'],
  nord_fuori: ['Northern sea', 'Offshore between Birgi and Trapani'],
  lingua: ['Cold tongue', 'Off Isola Lunga and Capo Lilibeo: the coolest water in summer'],
  egadi: ['Egadi Sea', 'Around Levanzo and north of Favignana, the offshore reference'],
};
export function traduciSettore(id, nome, dove) {
  const pair = SETTORI_EN[id];
  if (!inInglese() || !pair) return { nome, dove };
  return { nome: pair[0], dove: dove !== undefined ? pair[1] : undefined };
}

const ACQUA_PUNTI_EN = {
  SM01: ['North-west', 'South of Punta Tramontana, 1.5 km from Bocca Nord.'],
  SM02: ['North-east', 'Towards the mainland, 1 km from Santa Maria.'],
  SM05: ['Atolls', 'West of Mozia, among the Posidonia atolls.'],
  SM06: ['East shore', 'Between Mozia and the mainland shore.'],
  SM07: ['La Scuola', 'Next to La Scuola island, in the middle of the lagoon.'],
  SM08: ['Barrier', 'Just north of the Posidonia barrier.'],
};
const ACQUA_NOME_IT_EN = {
  'Nord-ovest': 'North-west',
  'Nord-est': 'North-east',
  Atolli: 'Atolls',
  'Riva est': 'East shore',
  'La Scuola': 'La Scuola',
  Barriera: 'Barrier',
};
export function traduciAcquaPunto(p) {
  if (!inInglese()) return { nome: p.nome, dove: p.dove };
  const t = ACQUA_PUNTI_EN[p.codice];
  return { nome: p.nome_en || t?.[0] || ACQUA_NOME_IT_EN[p.nome] || p.nome, dove: p.dove_en || t?.[1] || p.dove };
}

const CORRENTI_GIORNI_EN = {
  brezza: {
    nome: 'Summer breeze',
    quando: '27 July 2024',
    testo: 'The day with wind and tide closest to the July–August 2024 average.',
    breve: 'Back and forth with the tide, almost no turnover',
  },
  maestrale: {
    nome: 'Mistral',
    quando: '2 July 2024',
    testo: 'Steady northwesterly wind throughout the day.',
    breve: 'From north to south',
  },
  scirocco: {
    nome: 'Scirocco',
    quando: '6 July 2024',
    testo: 'Steady southeasterly wind throughout the day.',
    breve: 'From south to north',
  },
};
export function traduciGiornoCorrenti(g) {
  if (!inInglese()) return g;
  const e = CORRENTI_GIORNI_EN[g.id];
  return {
    ...g,
    nome: g.nome_en || e?.nome || g.nome,
    quando: g.quando_en || e?.quando || dataItToEn(g.quando),
    testo: g.testo_en || e?.testo || g.testo,
    breve: g.breve_en || e?.breve || g.breve,
    da: traduciVento(g.da_en || g.da),
  };
}

const OPERE_EN = {
  nord_150: {
    nome: 'Dredged Bocca Nord',
    breve: '150 m wide × 1.2 m deep',
    testo: 'A channel 150 metres wide and 1.2 metres deep across the shallow sill of Bocca Nord.',
  },
  centro_30: {
    nome: 'Central cut',
    breve: '30 m wide × 1 m deep',
    testo: 'A new channel across the middle of Isola Lunga, about 1 km long to the first sufficient depth. No passage exists there today.',
  },
  altavilla_30: {
    nome: 'Altavilla Channel',
    breve: '30 m wide × 1 m deep',
    testo: 'The channel across northern Isola Lunga, now blocked by sand, reopened from the sea to the first sufficient depth: about 1.3 km. Intake and outlet follow Regional Decree 1147 of 2026; width and depth are our test choices.',
  },
  nord_50: {
    nome: 'Dredged Bocca Nord',
    breve: '50 m wide × 1.2 m deep',
    testo: 'A channel 50 metres wide and 1.2 metres deep across the shallow sill of Bocca Nord.',
  },
  pompa_1: {
    nome: 'Altavilla pump',
    breve: '1 m³/s',
    testo: 'Seawater pumped into the lagoon day and night at the outlet of the Altavilla channel. Flow rate is our test choice.',
  },
  altavilla_10: {
    nome: 'Altavilla Channel',
    breve: '10 m wide × 1 m deep',
    testo: 'The same Altavilla channel, one third as wide.',
  },
};
export function traduciOpera(o) {
  if (!inInglese()) return o;
  const e = OPERE_EN[o.id];
  return {
    ...o,
    nome: o.nome_en || e?.nome || o.nome,
    breve: o.breve_en || e?.breve || o.breve,
    testo: o.testo_en || e?.testo || o.testo,
  };
}

export function traduciProfiloNome(nome) {
  if (!inInglese() || !nome) return nome;
  const [dataStr, doveStr = ''] = nome.split(', ');
  const doveMap = {
    'lungo la costa est': 'along the east coast',
    'lungo Isola Lunga': 'along Isola Lunga',
    'al centro': 'across the centre',
  };
  return `${dataItToEn(dataStr)}${doveStr ? `, ${doveMap[doveStr] || doveStr}` : ''}`;
}

const COSTA_LUOGHI_EN = {
  'A sud di Capo Lilibeo': 'South of Capo Lilibeo',
  Birgi: 'Birgi',
  'Capo Lilibeo': 'Capo Lilibeo',
  "Davanti all'aeroporto": 'Off the airport',
  'Isola Lunga, davanti alle saline': 'Isola Lunga, off the saltworks',
  'Isola Lunga, il cordone': 'Isola Lunga, the spit',
  'Isola Lunga, lato nord': 'Isola Lunga, north side',
  'Isola Lunga, punta sud': 'Isola Lunga, south tip',
  'Isola Lunga, sotto il cordone': 'Isola Lunga, south of the spit',
  'Isola Lunga, verso Bocca Sud': 'Isola Lunga, towards Bocca Sud',
  'San Teodoro': 'San Teodoro',
  "Vicino a Punta d'Alga": "Near Punta d'Alga",
};
export const traduciLuogoCosta = (l) => (inInglese() ? COSTA_LUOGHI_EN[l] || l : l);

const COSTA_SCELTI_EN = {
  Cordone: 'Spit',
  'Sotto il cordone': 'South of spit',
  'Verso Bocca Sud': 'Towards Bocca Sud',
  Aeroporto: 'Airport',
  Birgi: 'Birgi',
  'Capo Lilibeo': 'Capo Lilibeo',
};
export const traduciSceltoCosta = (k) => (inInglese() ? COSTA_SCELTI_EN[k] || k : k);

export function traduciDettoCosta(detto) {
  if (!inInglese() || !detto) return detto;
  if (detto === 'Ferma') return 'Stable';
  if (detto === 'Cordone rotto e riformato') return 'Spit breached and reformed';
  if (detto === 'Non si può dire') return 'Uncertain';
  let m = detto.match(/^Arretrata di (\d+) m$/);
  if (m) return `Retreating by ${m[1]} m`;
  m = detto.match(/^Avanzata di (\d+) m$/);
  if (m) return `Advancing by ${m[1]} m`;
  return detto;
}

const HABITAT_NOME_EN = {
  'Laguna costiera': 'Coastal lagoon',
  'Praterie di Posidonia': 'Posidonia meadows',
  'Steppe salate': 'Salt steppes',
  'Salicornie e giunchi': 'Glassworts and rushes',
  'Macchia, prati aridi e stagni': 'Scrub, dry grasslands and ponds',
  'Spiagge, dune e scogliere': 'Beaches, dunes and rocky shores',
};
const HABITAT_VOCE_EN = {
  'Lagune costiere': 'Coastal lagoons',
  'Arbusteti termomediterranei e pre-desertici': 'Thermo-Mediterranean and pre-desert scrub',
  'Percorsi substeppici di graminacee e piante annue dei Thero-Brachypodietea':
    'Pseudo-steppe with grasses and annuals of the Thero-Brachypodietea',
  'Stagni temporanei mediterranei': 'Mediterranean temporary ponds',
  'Praterie di Posidonie ( Posidonion oceanicae)': 'Posidonia beds (Posidonion oceanicae)',
  'Praterie di Posidonie (Posidonion oceanicae)': 'Posidonia beds (Posidonion oceanicae)',
  'Pascoli inondati mediterranei (Juncetalia maritimi)': 'Mediterranean salt meadows (Juncetalia maritimi)',
  'Praterie e fruticeti mediterranee e termo-atlantici (Sarcocornetea fruticosi)':
    'Mediterranean and thermo-Atlantic halophilous scrubs (Sarcocornetea fruticosi)',
  'Vegetazione annua pioniera a Salicornia e altre specie delle zone fangose e sabbiose':
    'Salicornia and other annuals colonizing mud and sand',
  'Dune mobili embrionali': 'Embryonic shifting dunes',
  'Scogliere con vegetazione delle coste mediterranee con Limonium spp. endemici':
    'Vegetated sea cliffs of the Mediterranean coasts with endemic Limonium spp.',
  'Vegetazione annua delle linee di deposito marine': 'Annual vegetation of drift lines',
  'Steppe salate mediterranee (Limonietalia)': 'Mediterranean salt steppes (Limonietalia)',
};
export const traduciHabitatNome = (n) => (inInglese() ? HABITAT_NOME_EN[n] || n : n);

const PRATERIE_EN = {
  'Matte morte di Posidonia oceanica': 'Dead Posidonia oceanica matte',
  'Mosaico di praterie vive e morte': 'Mosaic of living and dead meadows',
  'Prateria molto degradata con fasci fogliari sparsi su matte morte':
    'Heavily degraded meadow with sparse shoots on dead matte',
  'Prateria su matte (strati di vecchie radici)': 'Meadow on matte (layers of old roots)',
  'Prateria su roccia': 'Meadow on rock',
  'Prateria su sabbia': 'Meadow on sand',
};

const RISERVA_EN = {
  'Zona A, riserva': 'Zone A, core reserve',
  'Zona B, preriserva': 'Zone B, buffer zone',
};

const NATURA2000_TIPO_EN = {
  'Protezione speciale per gli uccelli': 'Special Protection Area (Birds Directive)',
  'Conservazione speciale degli habitat': 'Special Area of Conservation (Habitats Directive)',
};

const SPECIE_GRUPPI_EN = {
  'Uccelli acquatici': 'Waterbirds',
  Pesci: 'Fish',
  Crostacei: 'Crustaceans',
  Molluschi: 'Molluscs',
  'Meduse e spugne': 'Jellyfish and sponges',
  'Piante sommerse': 'Seagrasses',
  Alghe: 'Algae',
  Microrganismi: 'Microorganisms',
};
export const traduciSpecieGruppo = (g) => (inInglese() ? SPECIE_GRUPPI_EN[g] || g : g);
export const traduciSpecieLicenza = (l) => (inInglese() && l === 'Pubblico dominio' ? 'Public domain' : l);
export const traduciSpecieAutore = (a) => (inInglese() && a === 'Autore non indicato' ? 'Author not stated' : a);

export function traduciGeojsonProp(stratoId, k, val) {
  if (!inInglese() || val == null) return val;
  if (stratoId === 'profondita') {
    if (k === 'data') return dataItToEn(val);
    if (k === 'metri') return String(val).replace(',', '.');
  }
  if (stratoId === 'settori' && k === 'nome') {
    const found = Object.values(SETTORI_EN).find((_, idx) => Object.keys(SETTORI_EN)[idx]);
    const match = Object.entries({
      'Tutta la laguna': 'Whole lagoon',
      'Bocca Nord': 'Bocca Nord',
      Nord: 'North',
      Centro: 'Centre',
      'Soglia sud': 'South sill',
      'Bacino sud': 'South basin',
      'Bassi fondali': 'Coastal shallows',
      'Fascia costiera': 'Coastal strip',
      'Mare a nord': 'Northern sea',
      'Lingua fredda': 'Cold tongue',
      'Mare delle Egadi': 'Egadi Sea',
    }).find(([it]) => it === val);
    return match ? match[1] : found ? val : val;
  }
  if (stratoId === 'acqua_misurata') {
    if (k === 'nome') return ACQUA_NOME_IT_EN[val] || val;
    if (k === 'misura')
      return String(val)
        .replace(/^Sale da /, 'Salinity from ')
        .replace(' a ', ' to ')
        .replace(/(\d),(\d)/g, '$1.$2');
    if (k === 'altro')
      return String(val)
        .replace(/^Temperatura da /, 'Temperature from ')
        .replace(', ossigeno da ', ', oxygen from ')
        .replace(/ a /g, ' to ')
        .replace(/(\d),(\d)/g, '$1.$2');
  }
  if (stratoId === 'habitat') {
    if (k === 'nome') return HABITAT_NOME_EN[val] || val;
    if (k === 'voce') return HABITAT_VOCE_EN[val] || val;
  }
  if (stratoId === 'praterie' && k === 'nome') return PRATERIE_EN[val] || val;
  if (stratoId === 'riserva' && k === 'nome') return RISERVA_EN[val] || val;
  if (stratoId === 'natura2000' && k === 'tipo') return NATURA2000_TIPO_EN[val] || val;
  if (stratoId === 'punta' && k === 'satelliti') return String(val).replace(' e ', ' and ');
  if (stratoId === 'costa') {
    if (k === 'luogo') return traduciLuogoCosta(val);
    if (k === 'detto') return traduciDettoCosta(val);
  }
  return val;
}

/* ---------- DOM statico ---------- */

let snapshot = null;

function catturaSnapshot() {
  const rec = {
    title: document.title,
    metaDesc: $('meta[name="description"]')?.getAttribute('content') || '',
    ogDesc: $('meta[property="og:description"]')?.getAttribute('content') || '',
    ogLocale: $('meta[property="og:locale"]')?.getAttribute('content') || 'it_IT',
    entries: [],
  };
  const registra = (el, tipo, en, attr) => {
    if (!el) return;
    let it, target = el;
    if (tipo === 'text') it = el.textContent;
    else if (tipo === 'html') it = el.innerHTML;
    else if (tipo === 'attr') it = el.getAttribute(attr);
    else if (tipo === 'firstText' || tipo === 'lastText') {
      const nodi = [...el.childNodes].filter((c) => c.nodeType === 3 && c.textContent.trim());
      target = tipo === 'firstText' ? nodi[0] : nodi.at(-1);
      if (!target) return;
      tipo = 'text';
      it = target.textContent;
    }
    rec.entries.push({ el: target, tipo, attr, it, en });
  };

  /* Global & Nav */
  registra($('.salta'), 'text', 'Skip to content');
  registra($('#guida'), 'attr', 'Sections', 'aria-label');
  registra($('#guida [data-sezione="esplora"] span'), 'text', 'Explore');
  registra($('#guida [data-sezione="strati"] span'), 'text', 'Layers');
  registra($('#guida [data-sezione="analisi"] span'), 'text', 'Analysis');
  registra($('#guida [data-sezione="specie"] span'), 'text', 'Species');
  registra($('#guida [data-sezione="dati"] span'), 'text', 'Data');
  registra($('#guida [data-sezione="partecipa"] span'), 'text', 'Contribute');
  registra($('#maniglia'), 'attr', 'Expand or collapse panel', 'aria-label');

  /* Esplora */
  registra($('#s-esplora .apertura img'), 'attr', 'Bright rings of Posidonia on the dark lagoon floor, seen from above', 'alt');
  registra(
    $('#s-esplora .intro'),
    'text',
    'Open-source platform for analysing and monitoring the Stagnone of Marsala, to protect its ecosystems and showcase its biodiversity.',
  );
  registra($('#s-esplora [data-vai="analisi"]'), 'lastText', 'Analyse temperature since 1984');
  const esploraH2 = $$('#s-esplora h2');
  registra(esploraH2[0], 'text', 'The lagoon in numbers');
  registra(esploraH2[1], 'text', 'What is known');
  const numDivs = $$('#s-esplora .numeri > div');
  const numEn = [
    ['20 km²', 'surface area, 14 in the northern basin and 6 in the southern'],
    ['1–2 metres', 'average depth of the two basins'],
    ['+5 / −2.5 °C', 'the lagoon compared to the sea, in June and December'],
    ['38–51', 'measured salinity, compared to 38 in the open sea'],
  ];
  numDivs.forEach((d, i) => {
    registra($('dd', d), 'text', numEn[i][0]);
    registra($('dt', d), 'text', numEn[i][1]);
  });
  registra(
    $('#s-esplora .testo > p.nota'),
    'html',
    'Area and depth: <a href="https://iris.unipa.it/retrieve/e3ad8916-f25c-da0e-e053-3705fe0a2b96/245-264%20Bellissimo%20etc..pdf">Bellissimo &amp; Orestano, 2014</a>. Salinity: <a href="https://doi.org/10.1016/j.envexpbot.2023.105320">Mancuso et al., 2023</a>. Temperature: Landsat, Open Stagnone processing. Above, Posidonia atolls north-west of Mozia, 21 October 2013: aerial photo by Regione Siciliana, colour-adjusted.',
  );
  const piedeP = $$('#s-esplora .piede p');
  registra(
    piedeP[0],
    'text',
    'Independent, free project, with no ads and no tracking. Code under the MIT licence; each dataset retains its source’s licence.',
  );
  registra($('a:first-child', piedeP[1]), 'text', 'Code on GitHub');
  registra($('a:last-child', piedeP[1]), 'text', 'Licences');

  /* Strati */
  registra($('#h-strati'), 'text', 'Layers');
  registra($('#spegni'), 'text', 'Turn all off');
  registra(
    $('#s-strati .intro'),
    'text',
    'Turn on what you want to see, then tap the map to read value, uncertainty, and coordinates.',
  );

  /* Analisi */
  registra($('#h-analisi'), 'text', 'Analysis');
  registra($('#a-che'), 'attr', 'What to analyse', 'aria-label');
  registra($('#a-che [data-che="temperatura"]'), 'text', 'Temperature');
  registra($('#a-che [data-che="acqua"]'), 'text', 'In water');
  registra($('#a-che [data-che="ricambio"]'), 'text', 'Turnover');
  registra($('#a-che [data-che="profondita"]'), 'text', 'Depth');
  registra($('#a-che [data-che="riva"]'), 'text', 'Shore');

  /* Analisi -> Temperatura */
  registra($('#a-temperatura .intro'), 'firstText', 'Sea surface temperature ');
  registra($('#a-temperatura .intro'), 'lastText', ' Choose a sector or tap the water on the map.');
  registra($('#a-dal'), 'attr', 'Since when', 'aria-label');
  registra(
    $('#a-corretti'),
    'text',
    'Landsat 5 and 7 read too cold, by up to two degrees: here they are already corrected. Method and limits explains how.',
  );
  registra($('#a-dove'), 'attr', 'Where', 'aria-label');
  registra($('#a-misura'), 'attr', 'What to display', 'aria-label');
  const tempTesta = $$('#a-temperatura .testa-grafico');
  registra($('h2', tempTesta[0]), 'text', 'Over the year');
  registra($('label.ordina', tempTesta[0]), 'firstText', 'Year ');
  const tempChiave = $$('#a-temperatura .chiave li');
  registra($('span', tempChiave[0]), 'firstText', 'Passes in ');
  registra(tempChiave[1], 'lastText', 'Median of other years');
  registra(tempChiave[2], 'lastText', '10th–90th percentile');
  registra($('h2', tempTesta[1]), 'text', 'Year by year');
  registra($('label.ordina', tempTesta[1]), 'firstText', 'Months ');
  const anniNota = tempTesta[1].nextElementSibling;
  registra(anniNota, 'firstText', 'Degrees above or below the typical value for those days. The bar is the annual median.');
  registra($('#a-chiave-retta'), 'text', ' The line is the trend.');
  registra($('#a-colora'), 'firstText', 'Colour the map with these months');
  registra($('#a-csv'), 'lastText', 'This series, CSV');
  registra($('#a-temperatura a[href*="temperatura_celle"]'), 'lastText', 'Cells since 2013, NetCDF');
  registra($('#a-storiche'), 'lastText', 'Cells 1984–2021, NetCDF');
  const tempDet = $$('#a-temperatura details');
  registra($('summary', tempDet[0]), 'firstText', 'Values table');
  registra($('summary', tempDet[1]), 'firstText', 'Method and limits');
  const tempH3 = $$('h3', tempDet[1]);
  ['The data', 'How much to trust it', 'The trend', 'Satellites before 2013', 'The sea'].forEach((t, i) =>
    registra(tempH3[i], 'text', t),
  );
  const tempLiEn = [
    'Landsat 8 and 9, Collection 2 Level 2, path/row 190/034, around 09:50 UTC. Clouds, cloud shadows, and cirrus are masked out; a pass is included if at least 70% of the lagoon is visible.',
    'In the lagoon and up to 3 km offshore, cells are 90 m wide, close to the thermal sensor’s native resolution; farther offshore to the Egadi Islands, 270 m. The first 100 m from shore are excluded. A sector value is the median of cells at least 200 m from shore. Lagoon sectors are data-driven: zones with similar depth and water age.',
    'A script checks for new passes every Monday and adds them automatically. Cloud thresholds are fixed on 2013–2026: adding a pass does not alter already published values.',
    'It measures the skin of the water, not the seabed. Stated per-pixel uncertainty is about 3 °C: differences within the same pass are more reliable than absolute temperatures. Against probes lowered by ARPA in 2024 at six stations, the satellite reads half a degree cooler on average; month by month the typical difference is 1.5 °C. Details are in the "In water" tab.',
    'A thin cloud veil can slip past automated checks and lower the reading by a couple of degrees. Confirmed cases are removed manually and documented in the <a href="dati/temperatura/passaggi.csv" download>pass log</a>, along with the reason for each exclusion.',
    'The reference sea box lies off Isola Lunga and can cool for days at a time: on 18 July 2024 it measured 22.2 °C, matching Sentinel-3.',
    'The typical value for each day of the year is a two-harmonic seasonal curve. The trend is a straight line fitted to anomalies from that curve; the confidence interval comes from block-bootstrapping whole years.',
    'Between 1984 and 2026, across all months, the lagoon warmed by 0.3 °C per decade. An independent model using only air temperature, sunshine, wind, and humidity gives the same rate. Changing one choice at a time keeps it between 0.2 and 0.3, though recent years carry weight: stopping in 2019 lowers it below 0.2.',
    'The strictest test allows each satellite its own offset between lagoon and sea: the trend becomes +0.24 °C per decade (+0.07 to +0.40) relative to the Egadi Sea, and +0.14 (−0.03 to +0.31) relative to the box off Isola Lunga. In both cases the lagoon-to-sea difference disappears: whether the sea warms less cannot be told from these data.',
    'Since 1984 there are also 390 passes from Landsat 5 and 7, using the same grid and thresholds. Merging them uncorrected would create a false warming nearly three times the real rate because older sensors read too cold, as seen across five seas against a <a href="https://doi.org/10.1038/s41597-024-03147-w">European SST dataset</a> that does not use Landsat.',
    'Compared with Landsat 8 and 9, Landsat 5 reads 2.2 °C lower in 1988–1999 and 0.4–1.0 °C lower in other years; Landsat 7 reads 0.3 °C lower. These biases are removed seasonally. For 1999–2002 the same bias was measured at the <a href="https://doi.org/10.1109/TGRS.2004.839092">Lake Tahoe buoys</a>; for earlier years the physical cause is unknown.',
    'Older satellites passed up to an hour earlier: using the morning warming curve from the hydrodynamic model, their readings are adjusted to 09:50 UTC, adding zero to five tenths of a degree.',
    'The five sea zones are data-driven and extend to the Egadi Islands: each comprises water that warms and cools similarly over the year. Selecting a sea sector changes the map reference: colours then show the anomaly relative to the Egadi Sea rather than the lagoon.',
    'Offshore there are no in-situ water measurements to validate the satellite. However, the Egadi Sea closely tracks a non-Landsat NOAA series with a typical difference of half a degree.',
    'Between May and September the cold tongue off Isola Lunga is cooler when a mistral wind blew over the preceding three days: 1.6 °C below the Egadi Islands after strong winds versus 0.6 °C in calm conditions (correlation −0.4 over 127 passes since 2016). That points to upwelling of deeper water: a clue, not proof.',
  ];
  $$('.punti li', tempDet[1]).forEach((li, i) => registra(li, 'html', tempLiEn[i]));
  registra(
    $('p.nota', tempDet[1]),
    'html',
    'Code: <a href="https://github.com/open-stagnone/open-stagnone.github.io/blob/main/strumenti/prepara_temperatura.py">prepara_temperatura.py</a>; for older satellites, with all checks, <a href="https://github.com/open-stagnone/open-stagnone.github.io/blob/main/strumenti/storica/LEGGIMI.md">strumenti/storica</a>. Data: Landsat, U.S. Geological Survey.',
  );

  /* Analisi -> In acqua */
  registra(
    $('#a-acqua .intro'),
    'text',
    'What the satellite cannot see: salinity, temperature, and oxygen measured with probes. ARPA Sicilia sampled every month of 2024 at six stations. Pick one here or on the map.',
  );
  registra($('#q-che'), 'attr', 'What to display', 'aria-label');
  registra($('#q-punti'), 'attr', 'Sampling station', 'aria-label');
  const acquaTesta = $('#a-acqua .testa-grafico');
  registra($('h2', acquaTesta), 'text', 'Month by month');
  registra($('label.ordina', acquaTesta), 'firstText', 'On the map ');
  const acquaH2 = $$('#a-acqua > h2');
  registra(acquaH2[0], 'text', 'ARPA 2024 assessment');
  const giudizi = $$('#a-acqua .giudizi > div');
  registra($('dt', giudizi[0]), 'text', 'Ecological status');
  registra($('dd.medio', giudizi[0]), 'text', 'Moderate');
  registra(
    $('dd:last-child', giudizi[0]),
    'text',
    'Nutrients and benthic fauna are in good status. The score is lowered by arsenic above the threshold in the sediment at one station.',
  );
  registra($('dt', giudizi[1]), 'text', 'Chemical status');
  registra($('dd.cauto', giudizi[1]), 'text', 'Failing to achieve good');
  registra(
    $('dd:last-child', giudizi[1]),
    'text',
    'Due to mercury in water, above the threshold at two stations in April. In 2023 exceedances were two pesticides, DDT, and one hydrocarbon.',
  );
  registra(
    $('#a-acqua .giudizi + p.nota'),
    'text',
    'These are the classes of the EU Water Framework Directive. The assessment is provisional: the final one covers the 2023–2025 three-year period.',
  );
  const acquaDet = $$('#a-acqua details');
  registra($('summary', acquaDet[0]), 'firstText', 'Values table');
  registra($('summary', acquaDet[1]), 'firstText', 'Method and limits');
  const acquaH3 = $$('h3', acquaDet[1]);
  ['The data', 'How much to trust it', 'Comparison with satellite'].forEach((t, i) => registra(acquaH3[i], 'text', t));
  const acquaLiEn = [
    '2024 values are transcribed from the tables below the charts in the <a href="https://www.arpa.sicilia.it/disponibile-il-report-di-monitoraggio-della-acque-di-transizione-dati-2024/">ARPA transitional waters report</a>, figure 10.4.1. Mean salinity matches ARPA’s reported value: 41.54.',
    'The 2005–2006 measurements come from the <a href="https://www.regione.sicilia.it/system/files/2021-07/allegato%20ii_transizioni.pdf">Regione Siciliana characterisation</a>, three stations with date and depth. Two fall close to today’s stations. The third, in the south, has wrong coordinates in the report: it is in the CSV file, not on the map. Oxygen there is in mg/L and cannot be compared with 2024.',
    'Monthly values for 2023 were published only as charts without numbers, so they are not included.',
    'There is one measurement per month per station. The report does not list the day, time, or depth: each value describes that instant, not the whole month.',
    'The 18.6% oxygen reading in April at Barriera appears as printed in the report. It is the only low value out of 72 and is likely an error: it remains in the file, flagged, and is excluded from maxima, minima, and ranges.',
    'For satellite comparison we take the median of Landsat cells within 160 m of the station and average all passes in each month (24 passes in 2024).',
  ];
  $$('.punti li', acquaDet[1]).forEach((li, i) => registra(li, 'html', acquaLiEn[i]));
  registra(
    $('p.nota', acquaDet[1]),
    'html',
    'Code: <a href="https://github.com/open-stagnone/open-stagnone.github.io/blob/main/strumenti/prepara_acqua.py">prepara_acqua.py</a>. Data: ARPA Sicilia, Regione Siciliana; Landsat, U.S. Geological Survey.',
  );

  /* Analisi -> Ricambio */
  registra(
    $('#a-ricambio .intro'),
    'text',
    'How long water stays in the lagoon and how it moves. No instrument measures it directly: it is computed for all of 2024 and checked against real water levels, salinity, and drifters.',
  );
  registra($('#w-che'), 'attr', 'What to display', 'aria-label');
  registra($('#w-dove'), 'attr', 'Which', 'aria-label');
  registra($('#w-quale'), 'firstText', 'On the map ');
  registra($('#a-ricambio > h2'), 'text', 'How much to trust it');
  registra($('#a-ricambio a[href*="giorni_in_laguna"]'), 'lastText', 'Days, 12 months');
  registra($('#a-ricambio a[href*="sale_calcolato"]'), 'lastText', 'Salinity, 12 months');
  const ricDet = $('#a-ricambio details');
  registra($('summary', ricDet), 'firstText', 'Method and limits');
  const ricH3 = $$('h3', ricDet);
  ['The model', 'What drives it', 'Limitations'].forEach((t, i) => registra(ricH3[i], 'text', t));
  const ricLiEn = [
    'The lagoon is divided into 50-metre cells. Minute by minute the model computes water level and currents from tides, wind, and bottom friction, and transports salinity, heat, and water age.',
    'Water age is counted from the last contact with the open sea. Water exiting an inlet and immediately returning keeps its age; if it reaches the open sea, the clock resets to zero.',
    'Friction is calibrated against water levels measured by the University of Palermo in July 2025. ARPA salinity measurements were only used to discard unrealistic parameter sets.',
    'Bathymetry is our depth map. Outside the lagoon it uses the dataset published by the <a href="https://doi.org/10.5281/zenodo.25524111">University of Palermo</a>, vertically aligned with ICESat-2 laser data.',
    'Sea level comes from the Marettimo tide gauge every ten minutes. Wind blends Birgi airport measurements and ECMWF data, weighted to best reproduce wind measured in the lagoon in July 2025. Rain comes from Birgi. Offshore salinity is the mean of Argo floats.',
    'There is a single depth-averaged velocity per water column. Waves, wind-driven vertical circulation, and discharges are omitted. For salinity, spatial differences matter more than exact numbers.',
    'The opening scenarios are test cases we chose with round dimensions. They are not engineering designs and say nothing about costs, permits, seagrass removal, or turbidity.',
  ];
  $$('.punti li', ricDet).forEach((li, i) => registra(li, 'html', ricLiEn[i]));
  registra(
    $('p.nota', ricDet),
    'html',
    'Code: <a href="https://github.com/open-stagnone/open-stagnone.github.io/tree/main/strumenti/modello">strumenti/modello</a>. Data: University of Palermo, CC BY 4.0; NOAA; ECMWF via Open-Meteo, CC BY 4.0; IOC Sea Level Monitoring; Argo; ARPA Sicilia.',
  );

  /* Analisi -> Profondità */
  registra(
    $('#a-profondita .intro'),
    'html',
    'How much water lies at each point in the lagoon and nearshore sea, estimated from Sentinel-2 colours and calibrated on <span class="intero">ICESat-2</span> satellite laser data. Tap the map to read the depth.',
  );
  const profH2 = $$('#a-profondita > h2');
  registra(profH2[0], 'text', 'Sector by sector');
  registra(profH2[1], 'text', 'Outside the lagoon');
  registra(profH2[2], 'text', 'Along the laser');
  registra(
    profH2[1].nextElementSibling,
    'text',
    'Up to Trapani, Favignana, and Levanzo. Off Isola Lunga a shelf 1–2 metres deep extends nearly a kilometre offshore; beyond it the seabed slopes gently, staying mostly shallower than 25 metres all the way to Favignana.',
  );
  const laserNota = profH2[2].nextElementSibling;
  const laserTextNodes = [...laserNota.childNodes].filter((c) => c.nodeType === 3 && c.textContent.trim());
  if (laserTextNodes[0]) registra(laserTextNodes[0], 'text', ' 10-metre measurements across ');
  if (laserTextNodes[1]) registra(laserTextNodes[1], 'text', ' dates. Choose a pass or tap a dot on the map.');
  registra($('#a-profondita .scegli-profilo'), 'firstText', 'Pass ');
  registra(
    $('#a-profondita .scegli-profilo').nextElementSibling,
    'text',
    'Depth in metres, from south to north. Zero is the Posidonia barrier.',
  );
  const profChiave = $$('#a-profondita .chiave li');
  registra(profChiave[0], 'lastText', 'Laser, this pass');
  registra(profChiave[1], 'lastText', 'Laser, other dates within 100 m');
  registra(profChiave[2], 'lastText', 'Satellite estimate');
  registra($('#a-profondita a[href*="profondita_laguna"]'), 'lastText', 'Lagoon, GeoTIFF');
  registra($('#a-profondita a[href*="profondita_mare"]'), 'lastText', 'Sea, GeoTIFF');
  registra($('#a-profondita a[href*="bacini"]'), 'lastText', 'Sectors, CSV');
  registra($('#a-profondita a[href*="profondita_laser"]'), 'lastText', 'Laser, CSV');
  const profDet = $('#a-profondita details');
  registra($('summary', profDet), 'firstText', 'Method and limits');
  const profH3 = $$('h3', profDet);
  ['The map', 'The nearshore sea', 'The laser', 'Limitations'].forEach((t, i) => registra(profH3[i], 'text', t));
  const profLi = $$('.punti li', profDet);
  const li0Nodes = [...profLi[0].childNodes].filter((c) => c.nodeType === 3 && c.textContent.trim());
  if (li0Nodes[0]) registra(li0Nodes[0], 'text', 'The map is built from ');
  if (li0Nodes[1])
    registra(
      li0Nodes[1],
      'text',
      ' clear Sentinel-2 days between May and October since 2019. After removing surface glint, five bands (B02, B03, B04, B05, and B08) indicate water depth above the seabed. B05—red edge at 705 nanometres, between red and near-infrared—carries the most weight: each metre of water attenuates more than half of it.',
    );
  const li1Nodes = [...profLi[1].childNodes].filter((c) => c.nodeType === 3 && c.textContent.trim());
  if (li1Nodes[0])
    registra(
      li1Nodes[0],
      'text',
      'The laser converts colours into metres. Error is measured by holding out 2-kilometre blocks in turn and comparing estimates against unseen laser measurements. Mean error: ',
    );
  if (li1Nodes[1]) registra(li1Nodes[1], 'text', '.');
  registra(
    profLi[2],
    'text',
    'Outside the lagoon a different Sentinel-2 orbit is needed, covering the whole sea but with stronger sun glint. Glint is removed with B11 (SWIR, 1,610 nm) and haze with offshore water colour. A seabed-colour correction accounts for sand and seagrass alternating over a few metres.',
  );
  registra(
    profLi[3],
    'text',
    'The map stops where red light no longer returns from the bottom. Beyond that, twenty metres of water and three metres of seagrass share the same colour: an estimate could be produced, but it would be fabricated.',
  );
  registra(
    profLi[4],
    'text',
    'Offshore the laser picks up more false bottoms: returns spread over more than a metre (from turbid water) and outliers inconsistent with neighbours along the track are discarded.',
  );
  registra(
    profLi[5],
    'text',
    'ICESat-2 fires green laser pulses and times returns from the surface and the seabed. We use NASA’s ATL24 product, version 3, already corrected for water refraction.',
  );
  registra(
    profLi[6],
    'text',
    'Each laser point is the median of at least three seabed returns within a 10-metre segment, at least 20 metres from shore. Over mirror-calm water the sensor produces two false-bottom artefacts at 0.70 and 1.10 metres; those returns have been removed.',
  );
  const li7Nodes = [...profLi[7].childNodes].filter((c) => c.nodeType === 3 && c.textContent.trim());
  if (li7Nodes[0]) registra(li7Nodes[0], 'text', 'Depths are referenced to the median water level across all dates, ');
  if (li7Nodes[1])
    registra(
      li7Nodes[1],
      'text',
      ' metres below the EGM2008 geoid. The CSV file also includes seabed elevation and each day’s water level.',
    );
  registra(
    profLi[8],
    'text',
    'Inside seagrass meadows the laser may measure the top of the canopy rather than the seabed, and the map follows suit. Shallower than half a metre the laser struggles to separate seabed from surface, so estimates there have no validation.',
  );
  registra(
    profLi[9],
    'text',
    'Between tracks, depth is an estimate rather than a measurement, and an in-situ acoustic survey comparison is still missing. Do not use for navigation.',
  );
  registra(
    $('p.nota', profDet),
    'html',
    'Code: <a href="https://github.com/open-stagnone/open-stagnone.github.io/blob/main/strumenti/prepara_batimetria.py">prepara_batimetria.py</a> for the lagoon, <a href="https://github.com/open-stagnone/open-stagnone.github.io/blob/main/strumenti/prepara_batimetria_mare.py">prepara_batimetria_mare.py</a> for the sea, <a href="https://github.com/open-stagnone/open-stagnone.github.io/blob/main/strumenti/prepara_profondita.py">prepara_profondita.py</a> for the laser. Data: <a href="https://doi.org/10.5067/ATLAS/ATL24.003">ICESat-2 ATL24, NASA NSIDC DAAC</a>; contains modified Copernicus Sentinel data.',
  );

  /* Analisi -> Riva */
  registra($('#r-dove'), 'attr', 'Which shore', 'aria-label');
  registra($('#r-dove [data-riva="costa"]'), 'text', 'Outer coast');
  registra(
    $('#a-riva p.intro[data-posto="punta"]'),
    'text',
    'Punta d’Alga, the sand spit closing the southern lagoon, is on the move. Scrub through the summers since 1984.',
  );
  registra(
    $('#a-riva p.intro[data-posto="costa"]'),
    'text',
    'The seaward shore, from Birgi to Capo Lilibeo. Scrub through the summers on Isola Lunga, or tap the coloured shoreline to read the history of that point.',
  );
  registra($('#r-anno'), 'attr', 'Summer', 'aria-label');
  registra($('#c-dove'), 'attr', 'Coast points', 'aria-label');
  const costaBox = $('#a-riva div[data-posto="costa"]');
  registra($('h2', costaBox), 'text', 'How much it has shifted');
  registra($('h2 + p.nota', costaBox), 'text', 'Metres relative to summers 1984–1988. Median over 300 metres of coast.');
  const costaChiave = $$('.chiave li', costaBox);
  registra(costaChiave[0], 'lastText', 'Landsat');
  registra(costaChiave[1], 'lastText', 'Sentinel-2');
  registra(costaChiave[2], 'lastText', 'Aerial photos');
  registra($('a[href*="costa_esterna.geojson"]', costaBox), 'lastText', 'Shore, GeoJSON');
  registra($('a[href*="costa_esterna.csv"]', costaBox), 'lastText', 'Measurements, CSV');
  const costaDet = $('details', costaBox);
  registra($('summary', costaDet), 'firstText', 'Method and limits');
  const costaH3 = $$('h3', costaDet);
  ['How it is measured', 'When movement is confirmed', 'Limitations'].forEach((t, i) => registra(costaH3[i], 'text', t));
  const costaLiEn = [
    'One shore-normal transect every 50 metres. At each point we take the median of the seven surrounding transects. Net shift is the difference between the last five summers and the first five.',
    'Each summer uses the median of clear days between June and September. The series is entirely Landsat so the sensor never changes mid-way; Sentinel-2, from 2016, serves as a check.',
    'The shoreline is placed where near-infrared sits halfway between water and local beach reflectance. A single fixed threshold left dark or narrow beaches 10–13 metres too far landward.',
    'The summer-wide offset caused by satellite differences or sea level is measured on rocky coast, which cannot move, and subtracted.',
    'A point is labelled advancing or retreating only if three conditions hold together: at least 10 metres of shift, a trend distinguishable from zero, and the same direction on aerial photos.',
    'New beach area can include thick deposits of dead Posidonia leaves, which the satellite sees as land. Sand arriving from the north driven by mistral waves is likely, but not measured here.',
  ];
  $$('.punti li', costaDet).forEach((li, i) => registra(li, 'html', costaLiEn[i]));
  registra(
    $('p.nota', costaDet),
    'html',
    'Code: <a href="https://github.com/open-stagnone/open-stagnone.github.io/blob/main/strumenti/prepara_costa.py">prepara_costa.py</a>. Data: Landsat, U.S. Geological Survey; contains modified Copernicus Sentinel data. Shorelines on 1999, 2005, and 2019 aerial photos: <a href="https://sinacloud.isprambiente.it/arcgisadv/rest/services/coste">ISPRA, Assetto costiero</a>; c. 1950 maps: <a href="https://sinacloud.isprambiente.it/arcgisina/rest/services/coste/coste/MapServer/30">ISPRA, IGM shoreline</a>, CC BY 4.0.',
  );

  const puntaBox = $('#a-riva div[data-posto="punta"]');
  registra($('h2', puntaBox), 'text', 'How much it has shifted');
  registra($('h2 + p.nota', puntaBox), 'text', 'Metres relative to 1984. Open sea at the top, lagoon at the bottom.');
  const puntaChiave = $$('.chiave li', puntaBox);
  registra(puntaChiave[0], 'lastText', 'Seaward shore');
  registra(puntaChiave[1], 'lastText', 'Dry sand');
  registra(puntaChiave[2], 'lastText', 'Aerial photos');
  registra(puntaChiave[3], 'lastText', '2-metre imagery');
  registra($('a[href*="punta_alga.geojson"]', puntaBox), 'lastText', 'Shores, GeoJSON');
  registra($('a[href*="punta_alga.csv"]', puntaBox), 'lastText', 'Measurements, CSV');
  const puntaDet = $('details', puntaBox);
  registra($('summary', puntaDet), 'firstText', 'Method and limits');
  const puntaH3 = $$('h3', puntaDet);
  ['How it is measured', 'Limitations'].forEach((t, i) => registra(puntaH3[i], 'text', t));
  const puntaLiEn = [
    'Each image is the median of clear days between June and September: Landsat up to 2015 at 30-metre pixels, then Sentinel-2 at 10 metres.',
    'The shoreline is where near-infrared crosses a threshold: water absorbs it, sand reflects it. Sentinel-2’s threshold recovers the shoreline on the 3 July 2019 aerial photo; Landsat’s matches Sentinel-2 across overlapping summers.',
    'Shift is measured on the seaward shore across seven west-to-east transects spaced every 50 metres, taking the median relative to 1984. Where dry sand emerges on fewer than four transects the spit is classed as breached.',
    'Width counts dry sand only. On the lagoon side the edge is less sharp because of wet sand and dead seagrass wrack; the 2019 aerial photo places 40 metres more land there.',
    'If the spit breaches again it could alter lagoon water exchange, though this has not yet been modelled. Past years cannot tell when that might happen.',
  ];
  $$('.punti li', puntaDet).forEach((li, i) => registra(li, 'html', puntaLiEn[i]));
  registra(
    $('p.nota', puntaDet),
    'html',
    'Code: <a href="https://github.com/open-stagnone/open-stagnone.github.io/blob/main/strumenti/prepara_riva.py">prepara_riva.py</a>. Data: Landsat, U.S. Geological Survey; contains modified Copernicus Sentinel data. Aerial photos: <a href="https://sinacloud.isprambiente.it/arcgisadv/rest/services/coste">ISPRA, Assetto costiero</a>, and <a href="https://map.sitr.regione.sicilia.it/gis/rest/services/tematismi/linea_di_costa_sicilia_2008/MapServer">Regione Siciliana, 2008 shoreline</a>.',
  );

  /* Specie */
  registra($('#h-specie'), 'text', 'Species');
  registra(
    $('#s-specie .intro'),
    'text',
    'Fish, invertebrates, algae, seagrasses, and waterbirds documented in the Stagnone, from open-licence GBIF occurrences and scientific checklists.',
  );
  registra($('#cerca'), 'attr', 'Search sea bass, Salaria…', 'placeholder');
  registra($('#cerca'), 'attr', 'Search for a species', 'aria-label');
  registra($('#gruppi'), 'attr', 'Groups', 'aria-label');
  registra($('#s-specie label.ordina'), 'firstText', 'Sort ');
  registra($('#ordine option[value="n"]'), 'text', 'Most observed');
  registra($('#ordine option[value="nome"]'), 'text', 'Alphabetical');
  registra($('#ordine option[value="rischio"]'), 'text', 'At risk');
  registra($('#altre'), 'text', 'Show more species');
  registra(
    $('#specie-elenco > p.nota'),
    'html',
    'Marine or brackish species according to WoRMS, plus waterbird families according to Wetlands International, cross-checked against local checklists. <i>Posidonia oceanica</i> is not in this list because its few GBIF records do not carry an open licence: you will find it among the map layers.',
  );

  /* Dati */
  registra($('#h-dati'), 'text', 'Open data');
  registra(
    $('#s-dati .intro'),
    'text',
    'Everything you see can be downloaded, reused, and cited. Before the files, the question that matters: how reliable are they.',
  );
  const datiH2 = $$('#s-dati h2');
  ['Validation checks', 'Files to download', 'Open in QGIS', 'How to cite', 'Species photos'].forEach((t, i) =>
    registra(datiH2[i], 'text', t),
  );
  registra(
    datiH2[0].nextElementSibling,
    'text',
    'Site numbers compared against independent measurements. Mean bias shows whether estimates err consistently in one direction; typical error shows how far a single value can be off.',
  );
  registra($('#s-dati a[href="dati/catalogo.csv"]'), 'lastText', 'Full catalogue, CSV');
  registra(
    datiH2[2].nextElementSibling,
    'html',
    'Copy a layer’s address and paste it into <b>Layer, Add Layer, Add Vector Layer</b>, choosing the HTTP protocol. GeoTIFF and NetCDF files open the same way as raster layers. Rasters are in UTM 33N (EPSG:32633), vectors in WGS 84.',
  );
  registra($('#citazione'), 'firstText', 'Open Stagnone, open platform on the Stagnone of Marsala, version ');
  registra($('#copia-citazione'), 'lastText', 'Copy citation');
  registra(
    $('#copia-citazione').nextElementSibling,
    'text',
    'Always cite each layer’s source as well: it is listed beside every file.',
  );
  registra(
    datiH2[4].nextElementSibling,
    'html',
    'From Wikimedia Commons and iNaturalist. Author and licence appear below each photo and in the <a href="dati/foto/crediti.json">full list</a>.',
  );

  /* Partecipa */
  registra($('#h-partecipa'), 'text', 'Contribute');
  registra(
    $('#s-partecipa .intro'),
    'text',
    'Open Stagnone grows with those who study the lagoon. Even a short series of measurements, or a map from decades ago, may be the piece that was missing.',
  );
  const partH2 = $$('#s-partecipa h2');
  ['What is needed most', 'Three ways to help', 'What happens to your data'].forEach((t, i) =>
    registra(partH2[i], 'text', t),
  );
  const modi = $$('#s-partecipa .modi article');
  registra($('h3', modi[0]), 'text', 'I have data');
  registra(
    $('p', modi[0]),
    'html',
    'Describe it in the form: what it is, when it was collected, and with which method. Any format is fine; for measurements there is a <a href="contributi/modello_misure.csv" download>ready-made template</a>.',
  );
  registra($('a.pulsante', modi[0]), 'text', 'Submit data');
  registra($('h3', modi[1]), 'text', 'I have species records');
  registra(
    $('p', modi[1]),
    'text',
    'Publish them on GBIF or iNaturalist under a CC0 or CC BY licence: we import them here during platform updates (unlike temperature, there is no automated weekly update). Underwater sampling is especially needed.',
  );
  registra($('a.pulsante', modi[1]), 'text', 'How to publish on GBIF');
  registra($('h3', modi[2]), 'text', 'I spotted an error');
  registra(
    $('p', modi[2]),
    'text',
    'A misplaced boundary, a number that does not add up, a method to review: flag it in two lines.',
  );
  registra($('a.pulsante', modi[2]), 'text', 'Report an error');
  const garanzie = [
    'Your data remains yours, and your name is always shown beside the layer.',
    'You choose the licence.',
    'The form is public, attachments included. If data must wait or can only be shared aggregated, describe it without attaching the file: you can add it when ready.',
    'Locations of nests and sensitive species are never published.',
  ];
  $$('#s-partecipa .garanzie li').forEach((li, i) => registra(li, 'text', garanzie[i]));
  registra(
    $('#s-partecipa > p.nota'),
    'html',
    'The forms require a free GitHub account. Details on what to include are in the <a href="https://github.com/open-stagnone/open-stagnone.github.io/blob/main/contributi/scheda_dati.md">data sheet guide</a>.',
  );

  /* Scena & comandi mappa */
  registra($('#comandi'), 'attr', 'Map controls', 'aria-label');
  const cmdLabels = [
    ['[data-fai="piu"]', 'Zoom in'],
    ['[data-fai="meno"]', 'Zoom out'],
    ['[data-fai="casa"]', 'Whole lagoon'],
    ['[data-fai="io"]', 'Where I am'],
    ['[data-fai="condividi"]', 'Share this view'],
  ];
  cmdLabels.forEach(([sel, label]) => {
    const b = $(`#comandi ${sel}`);
    registra(b, 'attr', label, 'aria-label');
    registra(b, 'attr', label, 'title');
  });
  registra($('#legenda'), 'attr', 'What you see', 'aria-label');
  registra($('#sfondi'), 'attr', 'Map basemap', 'aria-label');
  registra($('#sfondi [data-base="satellite"]'), 'lastText', 'Satellite');
  registra($('#sfondi [data-base="fondale"]'), 'lastText', 'Seabed');
  registra($('#sfondi [data-base="mappa"]'), 'lastText', 'Map');
  registra($('#legenda details summary'), 'firstText', 'How the image is made');
  registra($('#quando'), 'attr', 'Day to view', 'aria-label');
  registra($('#ora'), 'attr', 'Time of day', 'aria-label');
  registra($('noscript p.senza'), 'text', 'JavaScript is required for the map. Data can also be downloaded from GitHub.');

  snapshot = rec;
}

export function applicaLingua(l = attuale) {
  attuale = l === 'en' ? 'en' : 'it';
  if (!snapshot) catturaSnapshot();
  const en = attuale === 'en';
  document.documentElement.lang = attuale;
  $('meta[name="description"]')?.setAttribute(
    'content',
    en
      ? 'Open-source platform for analysing and monitoring the Stagnone of Marsala: temperature since 1984, habitats, aquatic species, and open data.'
      : snapshot.metaDesc,
  );
  $('meta[property="og:description"]')?.setAttribute(
    'content',
    en
      ? 'Temperature since 1984, habitats, aquatic species, and open data on the Stagnone of Marsala. For analysis and monitoring.'
      : snapshot.ogDesc,
  );
  $('meta[property="og:locale"]')?.setAttribute('content', en ? 'en_GB' : snapshot.ogLocale);

  for (const { el, tipo, attr, it, en: testoEn } of snapshot.entries) {
    const valore = en ? testoEn : it;
    if (tipo === 'text') el.textContent = valore;
    else if (tipo === 'html') el.innerHTML = valore;
    else if (tipo === 'attr') el.setAttribute(attr, valore);
  }

  const btn = $('#lingua');
  if (btn) {
    const sp = $('span', btn);
    if (sp) sp.textContent = en ? 'IT' : 'EN';
    else btn.textContent = en ? 'IT' : 'EN';
    btn.setAttribute('aria-label', en ? 'Passa all’italiano' : 'Switch to English');
  }
}

export function aggiornaTitolo() {
  const titolo = $$('#contenuto h1').find((h) => h.offsetParent)?.textContent;
  const base = inInglese()
    ? 'Open Stagnone: open maps and data on the Stagnone of Marsala'
    : 'Open Stagnone: mappe e dati aperti sullo Stagnone di Marsala';
  document.title = titolo && titolo !== 'Open Stagnone' ? `${titolo} · Open Stagnone` : base;
}

export function cambiaLingua(nuova) {
  const scelta = nuova === 'en' || nuova === 'it' ? nuova : inInglese() ? 'it' : 'en';
  if (scelta === attuale) return;
  attuale = scelta;
  try {
    localStorage.setItem(RICORDO, scelta);
  } catch {
    /* vale solo per questa visita */
  }
  applicaLingua(scelta);
  annuncia('lingua', scelta);
  aggiornaTitolo();
}

export function avviaLingua() {
  applicaLingua(attuale);
  aggiornaTitolo();
  $('#lingua')?.addEventListener('click', () => cambiaLingua());
}
