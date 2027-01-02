/* La mappa: sfondi, comandi, inquadrature e segni. */

import { $, $$, annuncia, ascolta, avviso, calmo, copia, leggi, num, telefono } from './comuni.js';
import { inInglese } from './lingua.js';
import {
  SFONDI,
  VICINO,
  coloriNomi,
  creaStile,
  descrivi,
  fontiStile,
  tesseraFondale,
  tesseraFoto,
  testoNomeToponimo,
  testoSenzaFoto,
} from './stile-mappa.js';

export let mappa;
export let sfondo = 'satellite';
let aggiornaAttrib = () => {};

export function aggiornaFonte(id, testo) {
  const src = mappa?.getSource(id);
  if (!src) return;
  src.attribution = testo;
  aggiornaAttrib();
}

/* Spazio della mappa coperto da pannello e legenda: le inquadrature centrano quello che si vede davvero. */
export function margini() {
  const p = $('#pannello');
  if (!telefono.matches) {
    const chiuso = document.body.classList.contains('chiuso'),
      left = $('#guida').getBoundingClientRect().right + (chiuso ? 0 : p.offsetWidth),
      right = $('#righe').hidden ? 0 : $('#legenda').offsetWidth + 14;
    return { top: 0, left, right: innerWidth - left - right > 400 ? right : 0, bottom: 0 };
  }
  /* Con il pannello aperto del tutto la mappa non si vede: si inquadra come se fosse a meta', cosi' quando si abbassa e' a posto. */
  const barra = $('#guida').offsetHeight,
    foglio = parseFloat(document.body.style.getPropertyValue('--foglio')) || innerHeight / 2,
    coperto = Math.min(foglio, (innerHeight - barra) * 0.58);
  return { top: 0, left: 0, right: 0, bottom: coperto + barra + 40 }; // 40: il titolo della legenda
}

export function inquadra(riquadro, animata = true) {
  const m = margini(),
    aria = telefono.matches ? 14 : 34;
  mappa.fitBounds(riquadro, {
    padding: { top: m.top + aria, left: m.left + aria, right: m.right + aria, bottom: m.bottom + aria },
    animate: animata && !calmo,
    duration: 1400,
    pitch: 0,
    bearing: 0,
  });
}

/* Un riquadro si vede se sta tutto nella parte di mappa che i pannelli lasciano libera. */
export function siVede(riquadro) {
  const m = margini(),
    { clientWidth, clientHeight } = mappa.getContainer();
  return riquadro.every((angolo) => {
    const { x, y } = mappa.project(angolo);
    return x >= m.left && x <= clientWidth - m.right && y >= m.top && y <= clientHeight - m.bottom;
  });
}

/* Sul telefono si guarda da un poco piu' lontano, per far entrare le stesse cose. */
export const zoomGiusto = (zoom) => (telefono.matches ? zoom - 0.7 : zoom);

export function vola([lon, lat, zoom]) {
  const m = margini();
  mappa.easeTo({
    center: [lon, lat],
    zoom: zoomGiusto(zoom),
    offset: [(m.left - m.right) / 2, (m.top - m.bottom) / 2],
    pitch: 0,
    bearing: 0,
    duration: calmo ? 0 : 1900,
    essential: false,
  });
}

/* Un anello che pulsa attorno al punto raccontato dalla tappa, o ai punti se sono piu' d'uno. */
let segni = [];
export function segnala(dove) {
  segni.forEach((s) => s.remove());
  const luoghi = !dove ? [] : Array.isArray(dove[0]) ? dove : [dove],
    nomi = luoghi.map((l) => l[2]).filter(Boolean),
    /* Il nome sul segno sostituisce quello della mappa, se e' lo stesso. */
    visibile = nomi.length
      ? [
          'case',
          [
            'any',
            ['in', ['get', 'nome'], ['literal', nomi]],
            ['in', ['coalesce', ['get', 'nome_en'], ['get', 'nome']], ['literal', nomi]],
          ],
          0,
          1,
        ]
      : 1;
  for (const { id, type } of mappa.getStyle().layers)
    if (/^(nomi-|punti-luogo)/.test(id))
      for (const p of type === 'symbol' ? ['text-opacity'] : ['circle-opacity', 'circle-stroke-opacity'])
        mappa.setPaintProperty(id, p, visibile);
  segni = luoghi.map(([lon, lat, nome]) => {
    const e = document.createElement('div');
    e.className = 'anello';
    e.innerHTML = '<i></i><span></span>';
    $('span', e).textContent = nome;
    return new maplibregl.Marker({ element: e, anchor: 'center' }).setLngLat([lon, lat]).addTo(mappa);
  });
}

/* Quando uno strato scrive gia' un nome, quello della mappa si toglie per non leggerlo due volte. */
export function nascondiDoppi(accesi) {
  for (const { id, metadata } of mappa.getStyle().layers)
    if (metadata?.nomi && metadata.nomi !== 'luogo')
      mappa.setPaintProperty(id, 'text-opacity', ['case', ['in', ['get', 'strato'], ['literal', accesi]], 0, 1]);
}

export function cambiaSfondo(nuovo) {
  sfondo = nuovo;
  for (const id of new Set(Object.values(SFONDI).flat()))
    mappa.setLayoutProperty(id, 'visibility', SFONDI[nuovo].includes(id) ? 'visible' : 'none');
  for (const { id, metadata } of mappa.getStyle().layers)
    if (metadata?.nomi) {
      const [colore, alone] = coloriNomi(nuovo, metadata.nomi);
      mappa.setPaintProperty(id, 'text-color', colore);
      mappa.setPaintProperty(id, 'text-halo-color', alone);
    }
  $$('#sfondi button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.base === nuovo));
  annuncia('sfondo', nuovo);
}

/* Chi disegna la legenda deve sapere quando, avvicinandosi, l'immagine sotto cambia. */
export const cosaSiVede = (zoom = mappa.getZoom()) => descrivi(sfondo, zoom);
let vicino = null;
function guarda() {
  const ora = mappa.getZoom() >= VICINO;
  if (ora === vicino) return;
  vicino = ora;
  annuncia('sfondo', sfondo);
}

function comandi(vista) {
  const schermo = $('[data-fai=schermo]');
  if (!document.fullscreenEnabled) schermo.hidden = true;
  const fai = {
    piu: () => mappa.zoomIn({ animate: !calmo }),
    meno: () => mappa.zoomOut({ animate: !calmo }),
    casa: () => inquadra(vista),
    condividi: () => condividi(),
    schermo: () =>
      document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen(),
    io: () => trovami(),
  };
  $('#comandi').onclick = (e) => fai[e.target.closest('button')?.dataset.fai]?.();
  const schermoLabel = () => {
    const pieno = !!document.fullscreenElement;
    return inInglese()
      ? pieno
        ? 'Exit full screen'
        : 'Full screen'
      : pieno
        ? 'Esci da schermo intero'
        : 'Schermo intero';
  };
  document.addEventListener('fullscreenchange', () => {
    const pieno = !!document.fullscreenElement,
      testo = schermoLabel();
    $('use', schermo).setAttribute('href', `grafica/icone.svg#${pieno ? 'minimize' : 'maximize'}`);
    schermo.ariaLabel = schermo.title = testo;
  });
  ascolta('lingua', () => {
    schermo.ariaLabel = schermo.title = schermoLabel();
  });
  $('#sfondi').onclick = (e) => {
    const b = e.target.closest('button');
    if (b) cambiaSfondo(b.dataset.base);
  };
}

async function condividi() {
  const dati = { title: 'Open Stagnone', url: location.href };
  if (telefono.matches && navigator.share) {
    try {
      await navigator.share(dati);
    } catch {
      /* chi chiude il pannello di condivisione non ha sbagliato niente */
    }
  } else
    copia(
      location.href,
      inInglese() ? 'Link copied: opens the map just as you see it.' : 'Indirizzo copiato: apre la mappa così come la vedi.',
    );
}

let io;
function trovami() {
  if (!navigator.geolocation)
    return avviso(inInglese() ? 'Your browser cannot report your location.' : 'Il browser non può dire dove sei.');
  avviso(inInglese() ? 'Looking up your location…' : 'Cerco la tua posizione…');
  navigator.geolocation.getCurrentPosition(
    ({ coords: c }) => {
      avviso('');
      const qui = [c.longitude, c.latitude];
      if (!io) {
        const e = document.createElement('div');
        e.className = 'io';
        io = new maplibregl.Marker({ element: e });
      }
      io.setLngLat(qui).addTo(mappa);
      const vicino = Math.abs(qui[0] - 12.46) < 0.35 && Math.abs(qui[1] - 37.86) < 0.3;
      if (vicino) vola([...qui, 15]);
      else
        avviso(
          inInglese()
            ? 'You are far from the Stagnone: the map stays put.'
            : 'Sei lontano dallo Stagnone: la mappa resta dov’è.',
        );
    },
    () =>
      avviso(
        inInglese()
          ? 'Location unavailable. Check browser permissions.'
          : 'Posizione non disponibile. Controlla il permesso nel browser.',
      ),
    { enableHighAccuracy: true, timeout: 10000 },
  );
}

/* Latitudine e longitudine sotto il puntatore, accanto alla scala: solo dove c'e' un mouse. */
function coordinate() {
  if (matchMedia('(hover: none)').matches) return;
  const e = document.createElement('div');
  e.className = 'maplibregl-ctrl coordinate';
  e.hidden = true;
  mappa.on('mousemove', ({ lngLat: { lng, lat } }) => {
    e.hidden = false;
    e.textContent = `${num(lat, 4)}° N  ${num(lng, 4)}° E`;
  });
  mappa.on('mouseout', () => (e.hidden = true));
  mappa.addControl({ onAdd: () => e, onRemove: () => e.remove() }, 'bottom-right');
}

const localeMappa = () =>
  inInglese()
    ? {
        'Map.Title': 'Map of the Stagnone of Marsala',
        'AttributionControl.ToggleAttribution': 'Toggle map attributions',
        'Popup.Close': 'Close',
        'CooperativeGesturesHandler.WindowsHelpText': '',
      }
    : {
        'Map.Title': 'Mappa dello Stagnone di Marsala',
        'AttributionControl.ToggleAttribution': 'Mostra le fonti della mappa',
        'Popup.Close': 'Chiudi',
        'CooperativeGesturesHandler.WindowsHelpText': '',
      };

export async function creaMappa(catalogo, vista) {
  const toponimi = await leggi('dati/toponimi.geojson').catch(() => ({ type: 'FeatureCollection', features: [] }));
  maplibregl.addProtocol('foto', tesseraFoto);
  maplibregl.addProtocol('fondale', tesseraFondale);
  mappa = new maplibregl.Map({
    container: 'mappa',
    style: creaStile(toponimi),
    center: catalogo.centro,
    zoom: 12,
    minZoom: 9.5,
    maxZoom: 18,
    maxPitch: 0,
    dragRotate: false,
    pitchWithRotate: false,
    attributionControl: false,
    locale: localeMappa(),
  });
  mappa.touchZoomRotate.disableRotation();
  mappa.keyboard.disableRotation();
  const attrib = new maplibregl.AttributionControl({ compact: true, customAttribution: 'Open Stagnone' });
  mappa.addControl(attrib, 'bottom-right');
  aggiornaAttrib = () => attrib._updateAttributions?.();
  ascolta('lingua', () => {
    const loc = localeMappa();
    Object.assign(mappa._locale, loc);
    $('.maplibregl-ctrl-attrib-button')?.setAttribute('aria-label', loc['AttributionControl.ToggleAttribution']);
    $$('.maplibregl-popup').forEach((p) => {
      const b = $('.maplibregl-popup-close-button', p);
      if (b) b.click();
      else p.remove();
    });
    if (mappa.getLayer('senza-foto')) mappa.setLayoutProperty('senza-foto', 'text-field', testoSenzaFoto());
    const campoNome = testoNomeToponimo();
    for (const { id } of mappa.getStyle().layers)
      if (/^nomi-/.test(id)) mappa.setLayoutProperty(id, 'text-field', campoNome);
    const fonti = fontiStile();
    for (const [id, testo] of Object.entries(fonti)) {
      const src = mappa.getSource(id);
      if (src) src.attribution = testo;
    }
    aggiornaAttrib();
    queueMicrotask(aggiornaAttrib);
    annuncia('sfondo', sfondo);
  });
  coordinate();
  mappa.addControl(new maplibregl.ScaleControl({ maxWidth: 110 }), 'bottom-right');
  /* Le fonti aperte spingono su la legenda, che altrimenti ne coprirebbe un pezzo. */
  const fonti = $('.maplibregl-ctrl-attrib');
  new ResizeObserver(() => {
    const aperte = fonti.classList.contains('maplibregl-compact-show');
    $('#scena').style[aperte ? 'setProperty' : 'removeProperty']('--fonti', `${fonti.offsetHeight}px`);
  }).observe(fonti);
  if (vista) mappa.jumpTo({ center: vista.slice(0, 2), zoom: vista[2] });
  else inquadra(catalogo.vista, false);
  comandi(catalogo.vista);
  mappa.on('zoom', guarda);
  /* Un servizio esterno che non risponde non deve disturbare: sotto resta sempre lo sfondo del sito. */
  mappa.on('error', (e) => console.debug('Mappa:', e.error?.message));
  await new Promise((ok) => mappa.once('style.load', ok));
  return mappa;
}
