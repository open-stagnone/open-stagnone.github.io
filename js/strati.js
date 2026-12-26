/* Gli strati: catalogo, disegno sulla mappa, lettura dei valori. */

import { BOZZA, annuncia, ascolta, esc, leggi, num } from './comuni.js';
import { correnti } from './correnti.js';
import { mappa, nascondiDoppi, sfondo } from './mappa.js';
import { coloriNomi } from './stile-mappa.js';

export let catalogo;
export const accesi = new Set(); // in ordine di accensione
const perId = new Map();
export const strato = (id) => perId.get(id);
export const cartella = (s) => (s.pubblico ? 'dati' : 'dati/da_autorizzare');

export async function leggiCatalogo() {
  catalogo = await leggi('dati/strati.json');
  if (BOZZA)
    try {
      const riservato = await leggi('dati/da_autorizzare/strati.json');
      const unisci = (a, b = []) => [...a, ...b].sort((x, y) => x.pos - y.pos);
      catalogo.strati = unisci(catalogo.strati, riservato.strati);
      catalogo.gruppi = unisci(catalogo.gruppi, riservato.gruppi);
      catalogo.correnti = riservato.correnti;
    } catch {
      /* nessuno strato in preparazione: resta la versione pubblica */
    }
  catalogo.strati.forEach((s) => perId.set(s.id, s));
  return catalogo;
}

/* ---------- disegno ---------- */

const TIPI = { fill: ['f', 'l'], line: ['l'], circle: ['c', 't'], punti: ['p'] };
const livelli = (s) =>
  s.tipo === 'geojson' ? TIPI[s.stile.tipo].map((x) => `${s.id}-${x}`) : [s.id, `${s.id}-credito`];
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
    const vuoto = { type: 'geojson', data: { type: 'FeatureCollection', features: [] }, attribution: esc(s.credito) };
    mappa.addSource(`${s.id}-credito`, vuoto);
    mappa.addLayer({ id: `${s.id}-credito`, type: 'circle', source: `${s.id}-credito` }, prima);
    return;
  }
  mappa.addSource(s.id, { type: 'geojson', data: s.file, attribution: esc(s.credito) });
  const q = s.stile;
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
      'circle-stroke-color': '#0a2c33',
      'circle-stroke-opacity': 0.45,
      'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 12, 0, 14, 0.8],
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
          'text-field': ['get', 'nome'],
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

export function trasparenza(s, valore) {
  s.opacita = valore;
  if (mappa.getLayer(s.id)) mappa.setPaintProperty(s.id, 'raster-opacity', valore);
}

function mostra(s, si) {
  if (si) crea(s);
  if (s.tipo === 'correnti') correnti.mostra(si);
  else
    for (const id of livelli(s))
      if (mappa.getLayer(id)) mappa.setLayoutProperty(id, 'visibility', si ? 'visible' : 'none');
  si ? accesi.add(s.id) : accesi.delete(s.id);
}

export function accendi(id, si = true) {
  const s = strato(id);
  if (!s || accesi.has(id) === si) return;
  const lascia = si && colorata(s) ? [...accesi].map(strato).filter(colorata) : [];
  lascia.forEach((x) => mostra(x, false));
  mostra(s, si);
  annuncia('strati', { alPosto: lascia.some((x) => !s.famiglia || x.famiglia !== s.famiglia) });
}

/* Per i percorsi e per gli indirizzi condivisi: accende esattamente questi strati e spegne gli altri. */
export function soltanto(ids) {
  const colorate = ids.filter((id) => strato(id) && colorata(strato(id))),
    voluti = ids.filter((id) => strato(id) && (!colorate.includes(id) || id === colorate[0]));
  for (const id of [...accesi]) if (!voluti.includes(id)) mostra(strato(id), false);
  for (const id of voluti) if (!accesi.has(id)) mostra(strato(id), true);
  annuncia('strati', {});
}

/* ---------- lettura dei valori ---------- */

const griglie = {};
export const polinomio = (c, a, b) => c[0] + c[1] * a + c[2] * b + c[3] * a * b + c[4] * a * a + c[5] * b * b;

export async function valore(s, { lng, lat }) {
  const g = s.griglia;
  if (!g) return null;
  griglie[s.id] ||= leggi(g.file, 'arrayBuffer').then((b) => new Int16Array(b));
  const numeri = await griglie[s.id],
    [lon0, lat0] = catalogo.centro,
    colonna = Math.floor(polinomio(g.col, lng - lon0, lat - lat0)),
    riga = Math.floor(polinomio(g.riga, lng - lon0, lat - lat0));
  if (colonna < 0 || riga < 0 || colonna >= g.nx || riga >= g.ny) return null;
  const v = numeri[riga * g.nx + colonna];
  return v === -32768 ? null : v * g.scala;
}

const sfumatura = (colori) => `linear-gradient(90deg, ${colori.join(', ')})`;

/* Il numero letto sulla mappa, con il segno della sua posizione sulla scala dei colori. */
function righello(s, v) {
  const { colori, intervallo, segno, unita } = s.legenda,
    [basso, alto] = intervallo || [s.minimo, s.massimo],
    dove = Math.max(0, Math.min(1, (v - basso) / (alto - basso))) * 100,
    scritto = `${v > 0 && segno ? '+' : ''}${num(v, s.griglia.decimali)} ${esc(unita)}`;
  return `<div class="voce"><p>${esc(s.titolo)}</p><b>${scritto}</b>${s.legenda.titolo ? `<small>${esc(s.legenda.titolo)}</small>` : ''}${
    Number.isFinite(dove)
      ? `<div class="riga-colori" style="background:${sfumatura(colori)}"><i style="left:${dove}%"></i></div>`
      : ''
  }</div>`;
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
        layers: livelli(s).filter((id) => mappa.getLayer(id) && (riga || !id.endsWith('-l'))),
      });
    if (!trovati.length || visti.has(s.id)) continue;
    if (punti) trovati.sort((a, b) => lontano(a) - lontano(b));
    visti.add(s.id);
    const p = trovati[0].properties,
      leggibile = (k) => (typeof p[k] === 'number' && k !== 'anno' ? num(p[k]) : esc(p[k] ?? '')),
      testo = s.popup.replace(/\{(\w+)\}/g, (_, k) => leggibile(k)).trim();
    if (testo) voci.push(`<div class="voce"><p><i style="background:${esc(coloreDi(s, p))}"></i>${testo}</p></div>`);
  }
  for (const id of accesi) {
    const s = strato(id);
    if (s.tipo !== 'raster') continue;
    const v = await valore(s, e.lngLat);
    if (v !== null) voci.unshift(righello(s, v));
  }
  if (voci.length)
    new maplibregl.Popup({ maxWidth: '290px', offset: 10, className: 'risposta' })
      .setLngLat(e.lngLat)
      .setHTML(voci.join(''))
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
  });
}
