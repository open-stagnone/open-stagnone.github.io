/* Lo stile della mappa: satellite dell'estate 2026, foto aerea da vicino, mappa chiara, nomi dei luoghi. */

import { inInglese } from './lingua.js';

const RADICE = new URL('.', document.baseURI).href;
const FOTO = 'https://map.sitr.regione.sicilia.it/gis/rest/services/ortofoto/ortofoto_2013_25cm_sicilia/MapServer/tile';
/* La maschera dice dove la foto finisce: li' diventa trasparente e sotto resta il satellite. */
const MASCHERA = { file: 'dati/sfondo/maschera.png', zoom: 15, colonna: 17513, riga: 12647, passo: 128 };
/* Punti d'acqua che la foto pubblicata lascia vuoti: li' la mappa lo scrive. */
const SENZA_FOTO = [
  [12.4479, 37.8312],
  [12.4522, 37.8376],
  [12.43, 37.864],
  [12.418, 37.885],
  [12.43, 37.913],
  [12.43, 37.84],
];
const CC = '<a href="https://creativecommons.org/licenses/by/4.0/deed.it">CC BY 4.0</a>';
const CC_EN = '<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>';
const ORTOFOTO =
  '<a href="https://www.sitr.regione.sicilia.it/geoportale/it/metadata/details/608">ortofoto ATA 2012-2013</a>';
const ORTOFOTO_EN =
  '<a href="https://www.sitr.regione.sicilia.it/geoportale/it/metadata/details/608">ATA 2012–2013 orthophoto</a>';

export const testoNomeToponimo = () =>
  inInglese() ? ['coalesce', ['get', 'nome_en'], ['get', 'nome']] : ['get', 'nome'];

export const testoSenzaFoto = () =>
  inInglese()
    ? 'Regional aerial photo missing here: this is the satellite'
    : 'Qui manca la foto della Regione: questo è il satellite';

export function fontiStile() {
  return inInglese()
    ? {
        lontano: `<a href="https://cloudless.eox.at">EOxCloudless</a> by EOX (Copernicus Sentinel data 2016), ${CC_EN}`,
        satellite: 'Contains modified Copernicus Sentinel data, summer 2026',
        foto: `Aerial photo: ${ORTOFOTO_EN}, <a href="https://www.sitr.regione.sicilia.it/licenza-duso/">Regione Siciliana</a>, ${CC_EN}`,
        fondale: `Seabed: Open Stagnone, from ${ORTOFOTO_EN}, <a href="https://www.sitr.regione.sicilia.it/licenza-duso/">Regione Siciliana</a>, ${CC_EN}. At Bocca Sud contains modified Copernicus Sentinel data, summer 2026`,
      }
    : {
        lontano: `<a href="https://cloudless.eox.at">EOxCloudless</a> di EOX (dati Copernicus Sentinel 2016), ${CC}`,
        satellite: 'Contiene dati Copernicus Sentinel modificati, estate 2026',
        foto: `Foto aerea: ${ORTOFOTO}, <a href="https://www.sitr.regione.sicilia.it/licenza-duso/">Regione Siciliana</a>, ${CC}`,
        fondale: `Fondale: Open Stagnone, da ${ORTOFOTO}, <a href="https://www.sitr.regione.sicilia.it/licenza-duso/">Regione Siciliana</a>, ${CC}. A Bocca Sud contiene dati Copernicus Sentinel modificati, estate 2026`,
      };
}

const immagine = async (indirizzo, opzioni) => {
  const risposta = await fetch(indirizzo, opzioni);
  if (!risposta.ok) throw new Error(`${indirizzo}: ${risposta.status}`);
  return createImageBitmap(await risposta.blob());
};

const tela = () => {
  const t = document.createElement('canvas');
  t.width = t.height = 256;
  return t.getContext('2d', { willReadFrequently: true });
};
const tele = [tela(), tela()];
let velo;

/* La foto aerea arriva a tessere dal servizio della Regione: qui si toglie il bianco dove la foto finisce, e un
   poco di blu, perche' tira al viola. */
export async function tesseraFoto({ url }, { signal }) {
  const [z, x, y] = url.slice(7).split('/'),
    [foto, maschera] = await Promise.all([
      immagine(`${FOTO}/${z}/${y}/${x}`, { signal }),
      (velo ||= immagine(MASCHERA.file)),
    ]),
    k = 2 ** (z - MASCHERA.zoom),
    { passo } = MASCHERA,
    da = [(x / k - MASCHERA.colonna) * passo, (y / k - MASCHERA.riga) * passo];
  for (const c of tele) c.clearRect(0, 0, 256, 256);
  tele[0].drawImage(foto, 0, 0, 256, 256);
  tele[1].drawImage(maschera, ...da, passo / k, passo / k, 0, 0, 256, 256);
  const esito = tele[0].getImageData(0, 0, 256, 256),
    a = esito.data,
    m = tele[1].getImageData(0, 0, 256, 256).data;
  /* Vicino al bordo della foto il bianco pieno e' assenza di dati, non sale. */
  for (let i = 0; i < a.length; i += 4) {
    const alfa = m[i + 3];
    a[i + 3] = alfa < 255 && Math.min(a[i], a[i + 1], a[i + 2]) > 244 ? 0 : alfa;
    a[i + 2] *= 0.91;
  }
  return { data: await createImageBitmap(esito) };
}

/* Il fondale e' gia' pronto nel sito, ma solo dove c'e' acqua: l'elenco evita di chiedere tessere che non esistono. */
let elenco;
export async function tesseraFondale({ url }, { signal }) {
  const [z, x, y] = url.slice(10).split('/').map(Number);
  elenco ||= fetch('dati/fondale/elenco.json').then((r) => r.json());
  const tratti = (await elenco)[z]?.[y] || [];
  if (!tratti.some(([da, a]) => x >= da && x <= a)) return { data: await createImageBitmap(new ImageData(1, 1)) };
  return { data: await immagine(`dati/fondale/${z}/${x}/${y}.webp`, { signal }) };
}

const dalla = (z0, v0, z1, v1) => ['interpolate', ['linear'], ['zoom'], z0, v0, z1, v1];
const nome = ['coalesce', ['get', 'name:it'], ['get', 'name:latin'], ['get', 'name']];
const strada = (id, classi, colore, larghezze, minzoom) => ({
  id,
  type: 'line',
  source: 'osm',
  'source-layer': 'transportation',
  minzoom,
  filter: ['match', ['get', 'class'], classi, true, false],
  layout: { 'line-cap': 'round', 'line-join': 'round' },
  paint: {
    'line-color': colore,
    'line-width': ['interpolate', ['exponential', 1.5], ['zoom'], ...larghezze.flat()],
  },
});

const chiara = [
  { id: 'terra', type: 'background', paint: { 'background-color': '#eef0e9' } },
  {
    id: 'verde',
    type: 'fill',
    source: 'osm',
    'source-layer': 'landcover',
    filter: ['match', ['get', 'class'], ['wood', 'grass', 'wetland'], true, false],
    paint: { 'fill-color': '#dde7d6', 'fill-opacity': 0.7 },
  },
  {
    id: 'sabbia',
    type: 'fill',
    source: 'osm',
    'source-layer': 'landcover',
    filter: ['==', ['get', 'class'], 'sand'],
    paint: { 'fill-color': '#f4ead0' },
  },
  {
    id: 'abitato',
    type: 'fill',
    source: 'osm',
    'source-layer': 'landuse',
    filter: [
      'match',
      ['get', 'class'],
      ['residential', 'suburb', 'neighbourhood', 'commercial', 'industrial'],
      true,
      false,
    ],
    paint: { 'fill-color': '#e5e5dd' },
  },
  { id: 'acqua', type: 'fill', source: 'osm', 'source-layer': 'water', paint: { 'fill-color': '#bfe0e4' } },
  {
    id: 'corsi',
    type: 'line',
    source: 'osm',
    'source-layer': 'waterway',
    minzoom: 11,
    paint: { 'line-color': '#a4d0d6', 'line-width': dalla(11, 0.6, 16, 3) },
  },
  {
    id: 'pista',
    type: 'line',
    source: 'osm',
    'source-layer': 'aeroway',
    minzoom: 11,
    filter: ['match', ['get', 'class'], ['runway', 'taxiway'], true, false],
    paint: { 'line-color': '#dadbd3', 'line-width': dalla(11, 2, 16, 26) },
  },
  {
    id: 'edifici',
    type: 'fill',
    source: 'osm',
    'source-layer': 'building',
    minzoom: 14,
    paint: { 'fill-color': '#d9d8ce', 'fill-opacity': dalla(14, 0, 15, 1) },
  },
  strada(
    'vie-bordo',
    ['minor', 'service', 'track', 'path'],
    '#dfe0d8',
    [
      [12, 0.3],
      [15, 3],
      [18, 14],
    ],
    12.5,
  ),
  strada(
    'vie',
    ['minor', 'service', 'track', 'path'],
    '#ffffff',
    [
      [13, 0.4],
      [15, 1.8],
      [18, 11],
    ],
    13,
  ),
  strada(
    'strade-bordo',
    ['tertiary', 'secondary', 'primary', 'trunk', 'motorway'],
    '#d5d5ca',
    [
      [9, 0.8],
      [13, 3.4],
      [18, 24],
    ],
    9,
  ),
  strada(
    'strade',
    ['tertiary', 'secondary', 'primary', 'trunk', 'motorway'],
    '#ffffff',
    [
      [9, 0.3],
      [13, 2],
      [18, 20],
    ],
    10,
  ),
  {
    id: 'vie-nomi',
    type: 'symbol',
    source: 'osm',
    'source-layer': 'transportation_name',
    minzoom: 14.5,
    layout: {
      'symbol-placement': 'line',
      'text-field': nome,
      'text-font': ['Stagnone Regular'],
      'text-size': 12,
    },
    paint: { 'text-color': '#7b817c', 'text-halo-color': '#ffffff', 'text-halo-width': 1.4 },
  },
];

const aerea = [
  { id: 'fondo', type: 'background', paint: { 'background-color': '#0a2a3f' } },
  {
    id: 'lontano',
    type: 'raster',
    source: 'lontano',
    maxzoom: 12,
    paint: { 'raster-saturation': -0.1, 'raster-fade-duration': 0 },
  },
  { id: 'satellite', type: 'raster', source: 'satellite', paint: { 'raster-fade-duration': 150 } },
  {
    id: 'foto',
    type: 'raster',
    source: 'foto',
    minzoom: 13.8,
    paint: {
      'raster-opacity': dalla(13.8, 0, 14, 1),
      'raster-saturation': 0.1,
      'raster-contrast': 0.08,
      'raster-fade-duration': 200,
    },
  },
];

/* Nella foto naturale l'acqua mostra le giunture fra uno scatto e l'altro: al suo posto si mette il fondale ricucito,
   con un contrasto piu' vicino a quello vero. */
const calma = {
  id: 'acqua-calma',
  type: 'raster',
  source: 'fondale',
  minzoom: 13.8,
  paint: {
    'raster-opacity': dalla(13.8, 0, 14, 1),
    'raster-contrast': -0.24,
    'raster-saturation': 0.12,
    'raster-fade-duration': 200,
  },
};

/* L'ombra che lascia in luce la riserva; da vicino si alza. */
const ombra = { id: 'ombra', type: 'raster', source: 'ombra', paint: { 'raster-opacity': dalla(13.5, 1, 16, 0) } };
const fondale = { id: 'fondale', type: 'raster', source: 'fondale', paint: { 'raster-fade-duration': 200 } };

/* I nomi: corsivo per l'acqua come nelle carte nautiche, piu' grande quello che conta di piu'. In ordine di precedenza. */
const TIPI = {
  luogo: { carattere: 'Stagnone Regular', misura: [12, 14] },
  punta: { carattere: 'Stagnone Italic', misura: [11.5, 14] },
  paese: { carattere: 'Stagnone Regular', misura: [12, 15] },
  acqua: { carattere: 'Stagnone Italic', misura: [14, 19] },
  isola: { carattere: 'Stagnone Bold', misura: [13, 17] },
  citta: { carattere: 'Stagnone Bold', misura: [15, 20] },
};
const TINTE = {
  satellite: (tipo) => [tipo === 'acqua' ? '#c9f2ee' : '#ffffff', 'rgba(6, 30, 38, 0.72)'],
  mappa: (tipo) => [tipo === 'acqua' ? '#1d7480' : '#0a2c33', 'rgba(255, 255, 255, 0.92)'],
};
export const coloriNomi = (sfondo, tipo) => TINTE[sfondo === 'mappa' ? 'mappa' : 'satellite'](tipo);

/* Ogni nome ha il suo intervallo di zoom: un livello per ogni combinazione di tipo e intervallo. */
function livelliNomi(toponimi) {
  const chiavi = [...new Set(toponimi.features.map(({ properties: p }) => `${p.tipo}|${p.da}|${p.a}`))];
  return Object.keys(TIPI).flatMap((tipo) =>
    chiavi
      .filter((k) => k.startsWith(`${tipo}|`))
      .flatMap((k) => {
        const [, da, a] = k.split('|').map(Number),
          { carattere, misura } = TIPI[tipo],
          [colore, alone] = TINTE.satellite(tipo),
          comune = {
            source: 'toponimi',
            minzoom: da,
            maxzoom: a,
            metadata: { nomi: tipo },
            filter: ['all', ['==', ['get', 'tipo'], tipo], ['==', ['get', 'da'], da], ['==', ['get', 'a'], a]],
          },
          scritta = {
            ...comune,
            id: `nomi-${k}`,
            type: 'symbol',
            layout: {
              'text-field': testoNomeToponimo(),
              'text-font': [carattere],
              'text-size': dalla(11, misura[0], 16, misura[1]),
              'text-letter-spacing': tipo === 'acqua' ? 0.06 : 0,
              'text-max-width': 8,
              'text-line-height': 1.15,
              ...(tipo === 'luogo' && {
                'text-variable-anchor': ['top', 'bottom', 'left', 'right'],
                'text-radial-offset': 0.7,
                'text-justify': 'auto',
              }),
            },
            paint: { 'text-color': colore, 'text-halo-color': alone, 'text-halo-width': 1.5, 'text-halo-blur': 0.6 },
          },
          punto = {
            ...comune,
            id: `punti-${k}`,
            type: 'circle',
            metadata: {},
            paint: {
              'circle-radius': 2.8,
              'circle-color': '#ffffff',
              'circle-stroke-width': 1.4,
              'circle-stroke-color': '#0a2c33',
            },
          };
        return tipo === 'luogo' ? [punto, scritta] : [scritta];
      }),
  );
}

/* A Bocca Sud l'aereo e' passato, ma la foto pubblicata ha un vuoto: meglio dirlo che lasciare un riquadro sfocato. */
const buco = () => ({
  id: 'senza-foto',
  type: 'symbol',
  source: 'senza-foto',
  minzoom: 14,
  layout: {
    'text-field': testoSenzaFoto(),
    'text-font': ['Stagnone Italic'],
    'text-size': 13,
    'text-max-width': 11,
    'text-line-height': 1.25,
  },
  paint: { 'text-color': '#d7ebea', 'text-halo-color': 'rgba(6, 30, 38, 0.72)', 'text-halo-width': 1.2 },
});

const sottoTutto = [...aerea.map((s) => s.id), ombra.id, 'senza-foto'];
export const SFONDI = {
  satellite: [...sottoTutto, 'acqua-calma'],
  fondale: [...sottoTutto, 'fondale'],
  mappa: chiara.map((s) => s.id),
};

/* Che cosa si sta guardando, detto a parole. Il satellite, da vicino, lascia il posto alla foto aerea. */
const PAROLE = {
  it: {
    satellite: {
      titolo: 'Satellite, estate 2026',
      credito: 'Copernicus Sentinel-2',
      testo:
        'Ogni punto è largo dieci metri. È il valore tipico di quindici passaggi limpidi fra agosto e settembre. Attorno alla laguna abbiamo schiarito l’acqua, per far vedere canali e bassifondi.',
    },
    foto: {
      titolo: 'Foto aerea, autunno 2013',
      credito: 'Regione Siciliana',
      testo:
        'Ogni punto è largo venticinque centimetri. Gli scatti sono del 13 ottobre (a nord), del 21 ottobre (al centro) e del 5 dicembre 2013 (a sud). Da vicino prendono il posto del satellite, che qui sarebbe sfocato. Case, campi e saline sono quelli di allora. Abbiamo scaldato un poco i colori e, nell’acqua, tolto le giunture fra uno scatto e l’altro.',
    },
    fondale: {
      titolo: 'Fondale, autunno 2013',
      credito: 'Foto della Regione, ritoccata',
      testo:
        'È la foto aerea della Regione Siciliana: una trentina di scatti del 13 ottobre (a nord), del 21 ottobre (al centro, con Mozia e gli atolli) e del 5 dicembre 2013 (a sud). Li abbiamo ricuciti, abbiamo pareggiato la luce e aumentato il contrasto. Il chiaro è di solito sabbia, o prateria che arriva quasi in superficie. A Bocca Sud la foto pubblicata ha un vuoto: lì ci sono i colori del satellite, meno nitidi. Serve a guardare, non a misurare.',
    },
    mappa: {
      titolo: 'Mappa',
      credito: 'OpenStreetMap',
      testo: 'Strade, case e acqua disegnate dai volontari di OpenStreetMap.',
    },
  },
  en: {
    satellite: {
      titolo: 'Satellite, summer 2026',
      credito: 'Copernicus Sentinel-2',
      testo:
        'Each pixel is ten metres across. It is the median of fifteen clear passes between August and September. Around the lagoon we brightened the water to reveal channels and shallows.',
    },
    foto: {
      titolo: 'Aerial photo, autumn 2013',
      credito: 'Regione Siciliana',
      testo:
        'Each pixel is twenty-five centimetres across. The frames were taken on 13 October (north), 21 October (centre), and 5 December 2013 (south). Up close they replace the satellite, which would be blurred here. Houses, fields, and saltworks are as they were then. We warmed the colours slightly and blended out the seams between frames in the water.',
    },
    fondale: {
      titolo: 'Seabed, autumn 2013',
      credito: 'Regional photo, enhanced',
      testo:
        'Aerial survey by Regione Siciliana: about thirty frames from 13 October (north), 21 October (centre, with Mozia and the atolls), and 5 December 2013 (south). We stitched them together, balanced exposure, and increased contrast. Bright patches are usually sand or seagrass reaching near the surface. At Bocca Sud the published survey has a gap filled with less sharp satellite colours. For viewing, not measuring.',
    },
    mappa: {
      titolo: 'Map',
      credito: 'OpenStreetMap',
      testo: 'Roads, buildings, and water mapped by OpenStreetMap contributors.',
    },
  },
};
export const VICINO = 13.9;
export function descrivi(sfondo, zoom) {
  const id = sfondo === 'satellite' && zoom >= VICINO ? 'foto' : sfondo;
  return { id, ...PAROLE[inInglese() ? 'en' : 'it'][id] };
}

export function creaStile(toponimi) {
  const visibile = (si) => (s) => ({ ...s, layout: { ...s.layout, visibility: si ? 'visible' : 'none' } });
  const fonti = fontiStile();
  return {
    version: 8,
    glyphs: `${RADICE}grafica/glifi/{fontstack}/{range}.pbf`,
    sources: {
      osm: {
        type: 'vector',
        url: 'https://tiles.openfreemap.org/planet',
      },
      lontano: {
        type: 'raster',
        tiles: ['https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg'],
        tileSize: 256,
        maxzoom: 13,
        attribution: fonti.lontano,
      },
      satellite: {
        type: 'raster',
        tiles: [`${RADICE}dati/sfondo/{z}/{x}/{y}.webp`],
        tileSize: devicePixelRatio > 1.4 ? 256 : 512, // schermi fitti: una tessera in piu' per restare nitidi
        minzoom: 9,
        maxzoom: 13,
        bounds: [12.28, 37.69, 12.65, 38.03],
        attribution: fonti.satellite,
      },
      foto: {
        type: 'raster',
        tiles: ['foto://{z}/{x}/{y}'],
        tileSize: 256,
        minzoom: 15,
        maxzoom: 19,
        bounds: [12.405, 37.786, 12.522, 37.927],
        attribution: fonti.foto,
      },
      fondale: {
        type: 'raster',
        tiles: ['fondale://{z}/{x}/{y}'],
        tileSize: 256,
        minzoom: 12,
        maxzoom: 18,
        bounds: [12.4406, 37.8109, 12.4873, 37.9117],
        attribution: fonti.fondale,
      },
      ombra: {
        type: 'image',
        url: `${RADICE}dati/sfondo/velo.webp`,
        coordinates: [
          [11.7, 38.45],
          [13.25, 38.45],
          [13.25, 37.3],
          [11.7, 37.3],
        ],
      },
      toponimi: { type: 'geojson', data: toponimi },
      'senza-foto': {
        type: 'geojson',
        data: { type: 'MultiPoint', coordinates: SENZA_FOTO },
      },
    },
    layers: [
      ...chiara.map(visibile(false)),
      ...aerea.map(visibile(true)),
      visibile(true)(calma),
      visibile(true)(ombra),
      visibile(false)(fondale),
      visibile(true)(buco()),
      ...livelliNomi(toponimi),
    ],
  };
}
