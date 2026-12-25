/* Lo stile della mappa: satellite dell'estate 2026, foto aerea da vicino, mappa chiara, nomi dei luoghi. */

const RADICE = new URL('.', document.baseURI).href;
const FOTO = 'https://map.sitr.regione.sicilia.it/gis/rest/services/ortofoto/ortofoto_2013_25cm_sicilia/MapServer/tile';
/* Maschera: trasparenza dove la foto finisce, chiaro dove c'e' acqua. Colore medio dell'acqua attorno a ogni punto. */
const VELI = { zoom: 15, colonna: 17513, riga: 12647, maschera: 128, acqua: 64 };
const CC = '<a href="https://creativecommons.org/licenses/by/4.0/deed.it">CC BY 4.0</a>';

let veli;
const immagine = async (risposta) => createImageBitmap(await (await risposta).blob());
const leggiVeli = () =>
  (veli ||= Promise.all([immagine(fetch('dati/sfondo/maschera.png')), immagine(fetch('dati/sfondo/acqua.webp'))]));

const tela = () => {
  const t = document.createElement('canvas');
  t.width = t.height = 256;
  return t.getContext('2d', { willReadFrequently: true });
};
const tele = [tela(), tela(), tela()];

/* La foto aerea arriva a tessere dal servizio della Regione. Qui si toglie il bianco dove il volo finisce, sfumando il
   bordo sul satellite. Per lo sfondo "fondale" si sottrae anche il colore medio dell'acqua e si amplifica quel che resta:
   compaiono praterie, cordoni e atolli. */
export async function tesseraFoto({ url }, { signal }) {
  const [modo, z, x, y] = url.slice(7).split('/'),
    [foto, [maschera, acqua]] = await Promise.all([
      fetch(`${FOTO}/${z}/${y}/${x}`, { signal }).then((r) => {
        if (!r.ok) throw new Error('Foto aerea non disponibile');
        return immagine(r);
      }),
      leggiVeli(),
    ]),
    k = 2 ** (z - VELI.zoom);
  const pixel = (disegno, c, passo) => {
    c.clearRect(0, 0, 256, 256);
    c.imageSmoothingQuality = 'high';
    if (passo) {
      const da = [(x / k - VELI.colonna) * passo, (y / k - VELI.riga) * passo];
      c.drawImage(disegno, ...da, passo / k, passo / k, 0, 0, 256, 256);
    } else c.drawImage(disegno, 0, 0, 256, 256);
    return c.getImageData(0, 0, 256, 256);
  };
  const esito = pixel(foto, tele[0]),
    a = esito.data,
    m = pixel(maschera, tele[1], VELI.maschera).data;
  if (modo === 'fondale') {
    const b = pixel(acqua, tele[2], VELI.acqua).data,
      forza = [2.4, 2.8, 2.3],
      base = [24, 64, 88];
    for (let i = 0; i < a.length; i += 4) {
      const w = m[i] / 255;
      if (w) for (let j = 0; j < 3; j++) a[i + j] += (base[j] + forza[j] * (a[i + j] - b[i + j]) - a[i + j]) * w;
    }
  }
  /* Vicino al bordo del volo il bianco pieno e' assenza di foto, non sale. */
  for (let i = 0; i < a.length; i += 4) {
    const alfa = m[i + 3];
    a[i + 3] = alfa < 255 && Math.min(a[i], a[i + 1], a[i + 2]) > 244 ? 0 : alfa;
  }
  return { data: await createImageBitmap(esito) };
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
      'raster-opacity': dalla(13.8, 0, 14.2, 1),
      'raster-saturation': -0.08,
      'raster-contrast': 0.1,
      'raster-fade-duration': 200,
    },
  },
];

const fondale = {
  id: 'fondale',
  type: 'raster',
  source: 'fondale',
  minzoom: 11.5,
  paint: { 'raster-opacity': dalla(11.5, 0, 12, 1), 'raster-fade-duration': 200 },
};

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
              'text-field': ['get', 'nome'],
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

export const SFONDI = {
  satellite: aerea.map((s) => s.id),
  fondale: [...aerea.map((s) => s.id).filter((id) => id !== 'foto'), 'fondale'],
  mappa: chiara.map((s) => s.id),
};

const foto = (modo, minzoom) => ({
  type: 'raster',
  tiles: [`foto://${modo}/{z}/{x}/{y}`],
  tileSize: 256,
  minzoom,
  maxzoom: 19,
  bounds: [12.405, 37.786, 12.522, 37.927],
  attribution: `Foto aerea 2012-2013 <a href="https://www.sitr.regione.sicilia.it/licenza-duso/">Regione Siciliana</a>, ${CC}`,
});

export function creaStile(toponimi) {
  const visibile = (si) => (s) => ({ ...s, layout: { ...s.layout, visibility: si ? 'visible' : 'none' } });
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
        attribution: `<a href="https://cloudless.eox.at">EOxCloudless</a> di EOX (dati Copernicus Sentinel 2016), ${CC}`,
      },
      satellite: {
        type: 'raster',
        tiles: [`${RADICE}dati/sfondo/{z}/{x}/{y}.webp`],
        tileSize: devicePixelRatio > 1.4 ? 256 : 512, // schermi fitti: una tessera in piu' per restare nitidi
        minzoom: 9,
        maxzoom: 13,
        bounds: [12.28, 37.69, 12.65, 38.03],
        attribution: 'Contiene dati Copernicus Sentinel modificati, estate 2026',
      },
      foto: foto('foto', 15),
      fondale: foto('fondale', 12),
      toponimi: { type: 'geojson', data: toponimi },
    },
    layers: [
      ...chiara.map(visibile(false)),
      ...aerea.map(visibile(true)),
      visibile(false)(fondale),
      ...livelliNomi(toponimi),
    ],
  };
}
