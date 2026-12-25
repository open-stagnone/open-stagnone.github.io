/* Open Stagnone. Nessun server e nessuna chiave: legge i file della cartella dati/. Licenza MIT. */

export const $ = (selettore, dentro = document) => dentro.querySelector(selettore);
export const $$ = (selettore, dentro = document) => [...dentro.querySelectorAll(selettore)];
export const esc = (testo) => String(testo ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export const icona = (nome) => `<svg class="icona" aria-hidden="true"><use href="grafica/icone.svg#${nome}"/></svg>`;

export const num = (valore, decimali = 0) =>
  Number(valore)
    .toLocaleString('it-IT', {
      minimumFractionDigits: decimali,
      maximumFractionDigits: decimali,
      useGrouping: 'always',
    })
    .replace('-', '−');

export const peso = (byte) =>
  byte > 1e6 ? `${num(byte / 1e6, 1)} MB` : byte > 1e3 ? `${num(byte / 1e3)} kB` : 'meno di 1 kB';

/* In locale si vedono anche gli strati in preparazione. Con ?pubblico si vede il sito come appare in rete. */
export const BOZZA =
  ['localhost', '127.0.0.1'].includes(location.hostname) && !new URLSearchParams(location.search).has('pubblico');

export const calmo = matchMedia('(prefers-reduced-motion: reduce)').matches;
export const telefono = matchMedia('(max-width: 899px)');

export async function leggi(indirizzo, tipo = 'json', opzioni) {
  const risposta = await fetch(indirizzo, opzioni);
  if (!risposta.ok) throw new Error(`${indirizzo}: ${risposta.status}`);
  return risposta[tipo]();
}

/* Aspetto scuro o chiaro: quello scelto resta per la prossima visita. */
const RICORDO = 'open-stagnone-aspetto';
export function aspetto(nuovo) {
  const e = document.documentElement;
  if (nuovo) {
    e.dataset.aspetto = nuovo;
    try {
      localStorage.setItem(RICORDO, nuovo);
    } catch {
      /* senza memoria del browser vale solo per questa visita */
    }
  }
  return e.dataset.aspetto;
}

let spento;
export function avviso(testo) {
  const a = $('#avviso');
  a.textContent = testo;
  a.hidden = !testo;
  clearTimeout(spento);
  if (testo) spento = setTimeout(() => (a.hidden = true), 5000);
}

export async function copia(testo, conferma) {
  try {
    await navigator.clipboard.writeText(testo);
    avviso(conferma);
  } catch {
    prompt('Copia da qui:', testo);
  }
}

/* I moduli si parlano con pochi messaggi: strati (cambiano gli strati accesi), sezione, sfondo. */
const centralino = new EventTarget();
export const annuncia = (nome, dettaglio) => centralino.dispatchEvent(new CustomEvent(nome, { detail: dettaglio }));
export const ascolta = (nome, fai) => centralino.addEventListener(nome, (e) => fai(e.detail));
