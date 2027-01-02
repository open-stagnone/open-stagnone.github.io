/* Gli strati: catalogo, disegno sulla mappa, lettura dei valori. */

import { posto, utm } from './calcoli.js';
import { BOZZA, annuncia, ascolta, esc, leggi, leggiCompresso, num } from './comuni.js';
import { correnti } from './correnti.js';
import { campo, inInglese, traduciGeojsonProp } from './lingua.js';
import { aggiornaFonte, mappa, nascondiDoppi, sfondo } from './mappa.js';
import { coloriNomi } from './stile-mappa.js';

export let catalogo;
export const accesi = new Set(); // in ordine di accensione
const perId = new Map();
/* Il mare aveva strati suoi, la temperatura fino alla 0.15 e la profondita' fino alla 0.17: chi ha salvato quegli indirizzi
   trova la mappa che li ha uniti alla laguna. */
const DI_PRIMA = {
  mare_estate: 'calore_mattina',
  mare_inverno: 'calore_inverno',
  batimetria_mare: 'batimetria_completa',
  batimetria_largo: 'batimetria_completa',
};
export const strato = (id) => perId.get(DI_PRIMA[id] || id);
export const cartella = (s) => (s.pubblico ? 'dati' : 'dati/da_autorizzare');

export async function leggiCatalogo() {
  catalogo = await leggi('dati/strati.json');
  if (BOZZA)
    try {
      const riservato = await leggi('dati/da_autorizzare/strati.json');
      const unisci = (a, b = []) => [...a, ...b].sort((x, y) => x.pos - y.pos);
      catalogo.strati = unisci(catalogo.strati, riservato.strati);
      catalogo.gruppi = unisci(catalogo.gruppi, riservato.gruppi);
    } catch {
      /* nessuno strato in preparazione: resta la versione pubblica */
    }
  catalogo.strati.forEach((s) => perId.set(s.id, s));
  return catalogo;
}

/* ---------- disegno ---------- */

const TIPI = { fill: ['f', 'l'], line: ['l'], circle: ['c', 't'], punti: ['p'] };
const livelli = (s) =>
  s.tipo === 'geojson'
    ? [...(s.linee ? [`${s.id}-linee`] : []), ...TIPI[s.stile.tipo].map((x) => `${s.id}-${x}`)]
    : [s.id, `${s.id}-credito`, ...(s.linee ? [`${s.id}-linee`, `${s.id}-numeri`] : [])];
/* Le mappe a colori coprono tutta l'acqua: se ne vede una per volta. */
export const colorata = (s) => s.tipo === 'raster' || s.colorata;

function tinta(q, chiave = 'classi') {
  if (q.gradi && chiave === 'classi') return ['interpolate', ['linear'], ['get', q.campo], ...q.gradi.flat()];
  if (q[chiave]) return ['match', ['get', q.campo], ...Object.entries(q[chiave]).flat(), '#888888'];
  return chiave === 'contorni' ? q.contorno || q.colore : q.colore;
}

/* L'opacita' puo' cambiare con lo zoom e con la classe: da vicino le aree si fanno leggere e si vede la foto. */
function opacita(q) {
  const v = q.riempi ?? 0.5,
    perClasse = (x) => (typeof x === 'object' ? ['match', ['get', q.campo], ...Object.entries(x).flat(), 0.5] : x);
  return Array.isArray(v) ? ['interpolate', ['linear'], ['zoom'], ...v.flatMap(([z, x]) => [z, perClasse(x)])] : v;
}

export const primoNome = () => mappa.getStyle().layers.find((l) => /^(punti|nomi)-/.test(l.id))?.id;

function sopra(s) {
  const vicino = catalogo.strati
    .filter((x) => x.creato && x.ordine > s.ordine && x.tipo !== 'correnti')
    .sort((a, b) => a.ordine - b.ordine)
    .flatMap(livelli)
    .find((id) => mappa.getLayer(id));
  return vicino || primoNome();
}

const fonda = ['>=', ['get', 'p'], 5];
const coloreLinee = (quale) => (quale === 'mappa' ? '#0a2c33' : '#ffffff');
const nomePunto = (s) =>
  inInglese() && s.id === 'acqua_misurata'
    ? [
        'match',
        ['get', 'nome'],
        'Nord-ovest',
        'North-west',
        'Nord-est',
        'North-east',
        'Atolli',
        'Atolls',
        'Riva est',
        'East shore',
        'Barriera',
        'Barrier',
        ['get', 'nome'],
      ]
    : ['get', 'nome'];

function crea(s) {
  if (s.creato || s.tipo === 'correnti') return;
  s.creato = true;
  const prima = sopra(s),
    aggiungi = (sigla, type, paint, altro = {}) =>
      mappa.addLayer({ id: `${s.id}-${sigla}`, type, source: s.id, paint, ...altro }, prima);
  if (s.tipo === 'raster') {
    mappa.addSource(s.id, { type: 'image', url: s.file, coordinates: s.angoli });
    mappa.addLayer(
      {
        id: s.id,
        type: 'raster',
        source: s.id,
        paint: { 'raster-opacity': s.opacita ?? 0.86, 'raster-resampling': 'linear', 'raster-fade-duration': 0 },
      },
      prima,
    );
    /* Un'immagine non puo' portare la sua fonte: la porta un livello vuoto che si accende e si spegne con lei. */
    const vuoto = {
      type: 'geojson',
      data: { type: 'FeatureCollection', features: [] },
      attribution: esc(campo(s, 'credito')),
    };
    mappa.addSource(`${s.id}-credito`, vuoto);
    mappa.addLayer({ id: `${s.id}-credito`, type: 'circle', source: `${s.id}-credito` }, prima);
    /* Le isobate stanno sopra la mappa, ognuna con il suo numero. */
    if (s.linee) {
      mappa.addSource(`${s.id}-linee`, { type: 'geojson', data: s.linee });
      aggiungi('linee', 'line', {
        'line-color': '#e8f1ff',
        'line-opacity': 0.55,
        'line-width': ['interpolate', ['linear'], ['zoom'], 10, 0.7, 14, 1.4],
      }, { source: `${s.id}-linee` });
      aggiungi(
        'numeri',
        'symbol',
        { 'text-color': '#ffffff', 'text-halo-color': 'rgba(12, 22, 56, 0.85)', 'text-halo-width': 1.6 },
        {
          source: `${s.id}-linee`,
          layout: {
            'symbol-placement': 'line',
            'symbol-spacing': 260,
            'text-field': ['concat', ['get', 'metri'], ' m'],
            'text-font': ['Stagnone Bold'],
            'text-size': 11.5,
          },
        },
      );
    }
    return;
  }
  mappa.addSource(s.id, { type: 'geojson', data: s.file, attribution: esc(campo(s, 'credito')) });
  const q = s.stile;
  /* Sotto le misure del laser, le linee di dove e' passato. */
  if (s.linee) {
    mappa.addSource(`${s.id}-linee`, { type: 'geojson', data: s.linee });
    aggiungi(
      'linee',
      'line',
      {
        'line-color': coloreLinee(sfondo),
        'line-opacity': 0.32,
        'line-width': ['interpolate', ['linear'], ['zoom'], 10, 0.6, 14, 1.4],
      },
      { source: `${s.id}-linee` },
    );
  }
  if (q.tipo === 'fill') {
    aggiungi('f', 'fill', { 'fill-color': tinta(q), 'fill-opacity': opacita(q), 'fill-antialias': !q.contorni });
    const largo = q.spessore ?? 1;
    aggiungi('l', 'line', {
      'line-color': tinta(q, 'contorni'),
      'line-width': ['interpolate', ['linear'], ['zoom'], 11, largo * 0.6, 14, largo, 18, largo * 1.6],
      ...(q.tratto && { 'line-dasharray': q.tratto }),
    });
  }
  if (q.tipo === 'line') aggiungi('l', 'line', { 'line-color': tinta(q), 'line-width': q.spessore ?? 2 });
  /* Tante misure una accanto all'altra: puntini senza nome, che crescono avvicinandosi. */
  if (q.tipo === 'punti')
    aggiungi('p', 'circle', {
      'circle-color': tinta(q),
      'circle-radius': ['interpolate', ['exponential', 1.6], ['zoom'], 11, 2, 14, 4.2, 17, 9],
      /* I colori del profondo si perderebbero sul mare scuro: hanno un bordo chiaro. */
      'circle-stroke-color': ['case', fonda, '#ffffff', '#0a2c33'],
      'circle-stroke-opacity': ['case', fonda, 0.85, 0.45],
      'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 12, ['case', fonda, 0.8, 0], 14, 0.8],
    });
  if (q.tipo === 'circle') {
    aggiungi('c', 'circle', {
      'circle-color': q.colore,
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 11, 5.5, 15, 8],
      'circle-stroke-color': '#ffffff',
      'circle-stroke-width': 2.4,
    });
    aggiungi(
      't',
      'symbol',
      {
        'text-color': coloriNomi(sfondo, 'luogo')[0],
        'text-halo-color': coloriNomi(sfondo, 'luogo')[1],
        'text-halo-width': 1.6,
      },
      {
        minzoom: q.etichette ?? 13,
        layout: {
          'text-field': nomePunto(s),
          'text-font': ['Stagnone Bold'],
          'text-size': 13,
          'text-variable-anchor': q.lato || ['top', 'bottom'],
          'text-radial-offset': 0.95,
          'text-justify': 'auto',
          'text-max-width': 11,
        },
      },
    );
  }
  for (const id of livelli(s)) {
    if (q.tipo === 'fill' && id.endsWith('-l')) continue;
    mappa.on('mouseenter', id, () => (mappa.getCanvas().style.cursor = 'pointer'));
    mappa.on('mouseleave', id, () => (mappa.getCanvas().style.cursor = ''));
  }
}

/* Una mappa puo' essere ridisegnata con altri colori (contrasto.js): la tela prende il posto dell'immagine. */
const sullaTela = (s) => `${s.id}-tela`;
const siVede = (s, id) => id !== s.id || !s.dipinta;

export function dipingi(s, tela) {
  const id = sullaTela(s);
  s.dipinta = !!tela;
  if (tela && !mappa.getSource(id)) {
    mappa.addSource(id, { type: 'canvas', canvas: tela, coordinates: s.angoli, animate: false });
    const paint = { 'raster-opacity': s.opacita ?? 0.86, 'raster-resampling': 'linear', 'raster-fade-duration': 0 };
    mappa.addLayer({ id, type: 'raster', source: id, paint }, `${s.id}-credito`);
  } else if (tela) {
    /* Una passata sola: la tela si rilegge adesso, poi resta ferma. */
    mappa.getSource(id).play();
    mappa.getSource(id).pause();
  }
  if (accesi.has(s.id)) mostra(s, true);
}

export function trasparenza(s, valore) {
  s.opacita = valore;
  for (const id of [s.id, sullaTela(s)]) if (mappa.getLayer(id)) mappa.setPaintProperty(id, 'raster-opacity', valore);
}

function mostra(s, si) {
  if (s.tipo === 'correnti') correnti.mostra(si);
  else {
    if (si) crea(s);
    const vedi = (id, ok) => mappa.getLayer(id) && mappa.setLayoutProperty(id, 'visibility', ok ? 'visible' : 'none');
    for (const id of livelli(s)) vedi(id, si && siVede(s, id));
    vedi(sullaTela(s), si && s.dipinta);
  }
  si ? accesi.add(s.id) : accesi.delete(s.id);
}

export function accendi(id, si = true) {
  const s = strato(id);
  if (!s || accesi.has(s.id) === si) return;
  /* Una mappa a colori prende il posto dell'altra, e di una famiglia si vede una scelta per volta. */
  const lascia = si
    ? [...accesi].map(strato).filter((x) => (colorata(s) && colorata(x)) || (s.famiglia && x.famiglia === s.famiglia))
    : [];
  lascia.forEach((x) => mostra(x, false));
  mostra(s, si);
  annuncia('strati', { alPosto: lascia.some((x) => !s.famiglia || x.famiglia !== s.famiglia) });
}

/* Per i percorsi e per gli indirizzi condivisi: accende esattamente questi strati e spegne gli altri. */
export function soltanto(chiesti) {
  const ids = [...new Set(chiesti.map((id) => strato(id)?.id).filter(Boolean))],
    colorate = ids.filter((id) => strato(id) && colorata(strato(id))),
    voluti = ids.filter((id) => strato(id) && (!colorate.includes(id) || id === colorate[0]));
  for (const id of [...accesi]) if (!voluti.includes(id)) mostra(strato(id), false);
  for (const id of voluti) if (!accesi.has(id)) mostra(strato(id), true);
  annuncia('strati', {});
}

/* ---------- lettura dei valori ---------- */

const griglie = {},
  incertezze = {};
export const polinomio = (c, a, b) => c[0] + c[1] * a + c[2] * b + c[3] * a * b + c[4] * a * a + c[5] * b * b;

/* Tutti i valori di una mappa, cella per cella; quelli che mancano valgono -32768. */
export const numeriDi = (s) => (griglie[s.id] ||= leggiCompresso(s.griglia.file).then((b) => new Int16Array(b)));
const dubbiDi = (s) =>
  s.griglia.incertezza && (incertezze[s.id] ||= leggiCompresso(s.griglia.incertezza[0]).then((b) => new Uint8Array(b)));

/* Il valore della mappa in un punto e la sua incertezza, se c'e'. I due file si scaricano al primo tocco. */
export async function valore(s, { lng, lat }) {
  const g = s.griglia;
  if (!g) return null;
  const [numeri, dubbi] = await Promise.all([numeriDi(s), dubbiDi(s)]),
    [lon0, lat0] = catalogo.centro,
    colonna = Math.floor(polinomio(g.col, lng - lon0, lat - lat0)),
    riga = Math.floor(polinomio(g.riga, lng - lon0, lat - lat0));
  if (colonna < 0 || riga < 0 || colonna >= g.nx || riga >= g.ny) return null;
  const dove = riga * g.nx + colonna,
    v = numeri[dove];
  if (v === -32768) return null;
  return { valore: v * g.scala, dubbio: dubbi && dubbi[dove] !== 255 ? dubbi[dove] * g.incertezza[1] : null };
}

const sfumatura = (colori) => `linear-gradient(90deg, ${colori.join(', ')})`;

/* Il numero letto sulla mappa, con l'incertezza e con il segno della sua posizione sulla scala dei colori. Le temperature si
   leggono in gradi, ma quello che si sa bene e' la differenza dalla laguna: l'incertezza sta accanto a lei. */
function righello(s, { valore: v, dubbio }) {
  const scala = s.adattata || s.legenda,
    { colori, riferimento } = scala,
    unita = campo(scala, 'unita'),
    titolo = campo(scala, 'titolo'),
    dove = posto(v, scala) * 100,
    cifre = s.griglia.decimali,
    quanto = dubbio === null ? 0 : Math.max(dubbio, 10 ** -cifre);
  let piu = dubbio === null ? '' : ` <span>± ${num(quanto, cifre)}</span>`,
    nota = [titolo, dubbio !== null && (inInglese() ? '± is the 95% interval' : '± è l’intervallo al 95%')].filter(Boolean).join('; ');
  if (riferimento) {
    const d = v - riferimento;
    piu = '';
    nota = inInglese()
      ? `${d > 0 ? '+' : ''}${num(d, cifre)} ± ${num(quanto, cifre)} °C from lagoon median${Math.abs(d) <= dubbio ? ': indistinguishable' : ''}`
      : `${d > 0 ? '+' : ''}${num(d, cifre)} ± ${num(quanto, cifre)} °C dalla mediana della laguna${Math.abs(d) <= dubbio ? ': non si distingue' : ''}`;
  }
  return `<div class="voce"><p>${esc(campo(s, 'titolo'))}</p><b>${num(v, cifre)}${piu} ${esc(unita)}</b><small>${esc(nota)}</small>${
    Number.isFinite(dove)
      ? `<div class="riga-colori" style="background:${sfumatura(colori)}"><i style="left:${dove}%"></i></div>`
      : ''
  }</div>`;
}

/* Dove si e' toccato, nei due sistemi che servono a chi riporta il punto altrove. */
function posizione({ lng, lat }) {
  const [est, nord] = utm(lng, lat);
  return `<p class="posizione">${num(lat, 5)}° N, ${num(lng, 5)}° E<br />UTM 33N ${num(est)} E, ${num(nord)} N</p>`;
}

function coloreDi(s, proprieta) {
  const q = s.stile;
  if (q.classi) return q.classi[proprieta[q.campo]];
  if (q.gradi) return q.gradi.findLast(([soglia]) => proprieta[q.campo] >= soglia)?.[1] || q.gradi[0][1];
  return q.colore;
}

/* Nella sezione Analisi il tocco sceglie una cella invece di aprire un riquadro. */
let altrove = null;
export const deviaClic = (fai) => (altrove = fai);

async function interroga(e) {
  if (altrove) return altrove(e.lngLat);
  const voci = [],
    visti = new Set();
  const riquadro = [
    [e.point.x - 6, e.point.y - 6],
    [e.point.x + 6, e.point.y + 6],
  ];
  const lontano = (f) => {
    const { x, y } = mappa.project(f.geometry.coordinates);
    return Math.hypot(x - e.point.x, y - e.point.y);
  };
  const attivi = catalogo.strati.filter((s) => s.tipo === 'geojson' && s.popup && accesi.has(s.id));
  for (const s of attivi) {
    const punti = ['circle', 'punti'].includes(s.stile.tipo),
      riga = s.stile.tipo === 'line',
      trovati = mappa.queryRenderedFeatures(punti || riga ? riquadro : e.point, {
        layers: livelli(s).filter((id) => mappa.getLayer(id) && (riga || !/-(l|linee)$/.test(id))),
      });
    /* Lontano dalle misure si puo' toccare la linea del passaggio. */
    if (!trovati.length && s.popup_linee) {
      const [passo] = mappa.queryRenderedFeatures(riquadro, { layers: [`${s.id}-linee`] });
      if (passo)
        voci.push(
          `<div class="voce"><p>${campo(s, 'popup_linee').replace('{data}', esc(traduciGeojsonProp(s.id, 'data', passo.properties.data)))}</p></div>`,
        );
    }
    if (!trovati.length || visti.has(s.id)) continue;
    if (punti) trovati.sort((a, b) => lontano(a) - lontano(b));
    visti.add(s.id);
    const p = trovati[0].properties,
      leggibile = (k) =>
        typeof p[k] === 'number' && k !== 'anno' ? num(p[k]) : esc(traduciGeojsonProp(s.id, k, p[k]) ?? ''),
      testo = campo(s, 'popup')
        .replace(/\{(\w+)\}/g, (_, k) => leggibile(k))
        .trim();
    if (testo) voci.push(`<div class="voce"><p><i style="background:${esc(coloreDi(s, p))}"></i>${testo}</p></div>`);
  }
  for (const s of [...accesi].map(strato).filter((x) => x.tipo === 'raster')) {
    const v = await valore(s, e.lngLat);
    if (v !== null) voci.unshift(righello(s, v));
  }
  if (voci.length)
    new maplibregl.Popup({ maxWidth: '290px', offset: 10, className: 'risposta' })
      .setLngLat(e.lngLat)
      .setHTML(voci.join('') + posizione(e.lngLat))
      .addTo(mappa);
}

export function avviaStrati() {
  mappa.on('click', interroga);
  ascolta('strati', () => nascondiDoppi([...accesi].flatMap((id) => [id, strato(id).famiglia || id])));
  /* I nomi accanto ai punti si leggono su entrambi gli sfondi. */
  ascolta('sfondo', (nuovo) => {
    const [colore, alone] = coloriNomi(nuovo, 'luogo');
    for (const s of catalogo.strati.filter((x) => x.creato && x.stile?.tipo === 'circle')) {
      mappa.setPaintProperty(`${s.id}-t`, 'text-color', colore);
      mappa.setPaintProperty(`${s.id}-t`, 'text-halo-color', alone);
    }
    for (const s of catalogo.strati.filter((x) => x.creato && x.popup_linee))
      mappa.setPaintProperty(`${s.id}-linee`, 'line-color', coloreLinee(nuovo));
  });
  ascolta('lingua', () => {
    for (const s of catalogo.strati.filter((x) => x.creato && x.tipo !== 'correnti')) {
      aggiornaFonte(s.tipo === 'raster' ? `${s.id}-credito` : s.id, esc(campo(s, 'credito')));
      if (s.stile?.tipo === 'circle') mappa.setLayoutProperty(`${s.id}-t`, 'text-field', nomePunto(s));
    }
  });
}
