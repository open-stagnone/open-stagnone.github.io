/* Navigazione fra le sezioni e pannello: colonna sul computer, foglio trascinabile sul telefono. */

import { $, $$, annuncia, ascolta, aspetto, calmo, telefono } from './comuni.js';
import { inInglese } from './lingua.js';
import { esci } from './percorsi.js';

const SEZIONI = ['esplora', 'percorso', 'strati', 'analisi', 'specie', 'dati', 'partecipa'];
export let sezione = 'esplora';
const posizioni = {}; // dove si era arrivati a leggere, sezione per sezione

/* ---------- foglio del telefono ---------- */

const barra = () => $('#guida').offsetHeight;
const altezze = () => {
  const spazio = innerHeight - barra();
  const meta = sezione === 'percorso' && innerHeight < 720 ? 0.58 : 0.52; // sugli schermi bassi il racconto non ci sta
  return { basso: 30, mezzo: Math.round(spazio * meta), alto: spazio - 58 };
};
let foglio = 'mezzo';

export function alza(dove) {
  foglio = dove;
  document.body.dataset.foglio = dove;
  if (telefono.matches) document.body.style.setProperty('--foglio', `${altezze()[dove]}px`);
  const m = $('#maniglia');
  m.setAttribute('aria-expanded', dove !== 'basso');
  annuncia('foglio', dove);
}

function trascina() {
  const m = $('#maniglia'),
    p = $('#pannello');
  let inizio = null;
  m.onpointerdown = (e) => {
    inizio = { y: e.clientY, h: p.offsetHeight, mosso: 0, quando: performance.now() };
    m.setPointerCapture(e.pointerId);
    document.body.classList.add('in-mano');
  };
  m.onpointermove = (e) => {
    if (!inizio) return;
    inizio.mosso = inizio.y - e.clientY;
    const { basso, alto } = altezze();
    document.body.style.setProperty('--foglio', `${Math.max(basso, Math.min(alto, inizio.h + inizio.mosso))}px`);
  };
  const lascia = () => {
    if (!inizio) return;
    document.body.classList.remove('in-mano');
    const { mosso, h, quando } = inizio,
      spinta = mosso / Math.max(1, performance.now() - quando), // pixel al millisecondo
      tappe = Object.entries(altezze());
    inizio = null;
    if (Math.abs(mosso) < 6) return alza(foglio === 'mezzo' ? 'alto' : 'mezzo');
    const meta = h + mosso + spinta * 160;
    alza(tappe.sort((a, b) => Math.abs(a[1] - meta) - Math.abs(b[1] - meta))[0][0]);
  };
  m.onpointerup = m.onpointercancel = lascia;
  m.onkeydown = (e) => {
    const ordine = ['basso', 'mezzo', 'alto'],
      passo = { ArrowUp: 1, ArrowDown: -1 }[e.key];
    if (passo) {
      e.preventDefault();
      alza(ordine[Math.max(0, Math.min(2, ordine.indexOf(foglio) + passo))]);
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      alza(foglio === 'mezzo' ? 'alto' : 'mezzo');
    }
  };
}

/* ---------- colonna del computer ---------- */

export function piega(chiuso) {
  document.body.classList.toggle('chiuso', chiuso);
  const b = $('#piega');
  b.ariaLabel = inInglese()
    ? chiuso
      ? 'Open panel'
      : 'Close panel'
    : chiuso
      ? 'Apri il pannello'
      : 'Chiudi il pannello';
  b.setAttribute('aria-expanded', !chiuso);
  $('#pannello').inert = chiuso && !telefono.matches;
  annuncia('foglio', chiuso ? 'basso' : 'alto');
}

/* ---------- sezioni ---------- */

export function vai(nuova, fuoco = false) {
  if (!SEZIONI.includes(nuova)) nuova = 'esplora';
  posizioni[sezione] = $('#contenuto').scrollTop;
  if (sezione === 'percorso' && nuova !== 'percorso') esci();
  const da = sezione;
  sezione = nuova;
  document.body.classList.toggle('in-percorso', nuova === 'percorso');
  document.body.dataset.sezione = nuova;
  for (const s of SEZIONI) $(`#s-${s}`).hidden = s !== nuova;
  const voce = nuova === 'percorso' ? 'esplora' : nuova;
  $$('#guida [data-sezione]').forEach((b) =>
    b.dataset.sezione === voce ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current'),
  );
  $('#contenuto').scrollTop = nuova === 'percorso' ? 0 : posizioni[nuova] || 0;
  if (fuoco) $('#pannello').focus({ preventScroll: true });
  annuncia('cambio', { da, a: nuova });
  annuncia('stato');
}

function luce(nuovo) {
  const ora = aspetto(nuovo),
    b = $('#aspetto');
  b.ariaLabel = b.title = inInglese()
    ? ora === 'scuro'
      ? 'Switch to light theme'
      : 'Switch to dark theme'
    : ora === 'scuro'
      ? "Passa all'aspetto chiaro"
      : "Passa all'aspetto scuro";
  $('use', b).setAttribute('href', `grafica/icone.svg#${ora === 'scuro' ? 'sun' : 'moon'}`);
}

export function avviaPannello() {
  luce();
  ascolta('lingua', () => {
    luce();
    const b = $('#piega');
    const chiuso = document.body.classList.contains('chiuso');
    b.ariaLabel = inInglese()
      ? chiuso
        ? 'Open panel'
        : 'Close panel'
      : chiuso
        ? 'Apri il pannello'
        : 'Chiudi il pannello';
  });
  $('#guida').onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.id === 'aspetto') return luce(aspetto() === 'scuro' ? 'chiaro' : 'scuro');
    if (!b.dataset.sezione) return;
    const stessa = b.dataset.sezione === sezione;
    piega(false);
    if (telefono.matches) alza(stessa && foglio === 'mezzo' ? 'alto' : stessa && foglio === 'alto' ? 'mezzo' : 'mezzo');
    if (stessa) $('#contenuto').scrollTo({ top: 0, behavior: calmo ? 'auto' : 'smooth' });
    else vai(b.dataset.sezione);
  };
  $('#s-esplora').addEventListener('click', (e) => {
    const b = e.target.closest('[data-vai]');
    if (!b) return;
    if (b.dataset.tema) annuncia('tema', b.dataset.tema);
    annuncia('sezione', b.dataset.vai);
  });
  $('#piega').onclick = () => piega(!document.body.classList.contains('chiuso'));
  $('.salta').onclick = (e) => {
    e.preventDefault(); // l'indirizzo dopo il # serve allo stato della mappa
    piega(false);
    $('#pannello').focus();
  };
  trascina();
  ascolta('sezione', (s) => {
    piega(false);
    vai(s);
    if (telefono.matches) alza('mezzo');
  });
  const adatta = () => {
    if (telefono.matches) {
      piega(false);
      alza(foglio);
    } else document.body.style.removeProperty('--foglio');
  };
  telefono.addEventListener('change', adatta);
  addEventListener('resize', () => telefono.matches && alza(foglio));
  adatta();
}
