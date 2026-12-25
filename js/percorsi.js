/* I percorsi guidati: ogni tappa muove la mappa, accende gli strati giusti e racconta una cosa sola. */

import { $, BOZZA, annuncia, calmo, esc, icona, leggi } from './comuni.js';
import { cambiaSfondo, inquadra, mappa, segnala, sfondo, vola } from './mappa.js';
import { accesi, catalogo, soltanto } from './strati.js';

let percorsi = [],
  attuale = null, // { percorso, tappa }
  prima = null; // strati, sfondo e vista di chi parte, da ritrovare alla fine

export async function leggiPercorsi() {
  percorsi = await leggi('dati/percorsi.json');
  if (BOZZA)
    try {
      percorsi = [...percorsi, ...(await leggi('dati/da_autorizzare/percorsi.json'))];
    } catch {
      /* nessun percorso in preparazione */
    }
}

const immagine = (p) => p.immagine || `grafica/percorsi/${p.id}.webp`;

export function creaElenco() {
  $('#percorsi').innerHTML = percorsi
    .map(
      (p) => `<li><button data-percorso="${p.id}">
        <img src="${immagine(p)}" width="72" height="72" alt="" />
        <span><b>${esc(p.titolo)}</b><small>${esc(p.breve)}</small><em>${p.tappe.length} tappe${p.riservato ? ', solo su questo computer' : ''}</em></span>
        ${icona('chevron-right')}
      </button></li>`,
    )
    .join('');
  $('#percorsi').onclick = (e) => {
    const b = e.target.closest('[data-percorso]');
    if (b) parti(b.dataset.percorso);
  };
}

export const inCorso = () => attuale && `${attuale.percorso.id}.${attuale.tappa + 1}`;

export function parti(id, tappa = 0) {
  const percorso = percorsi.find((p) => p.id === id);
  if (!percorso) return false;
  if (!attuale) prima = { strati: [...accesi], sfondo, center: mappa.getCenter(), zoom: mappa.getZoom() };
  annuncia('sezione', 'percorso');
  vai(percorso, Math.max(0, Math.min(percorso.tappe.length - 1, tappa)));
  return true;
}

export function esci(ripristina = true) {
  if (!attuale) return;
  attuale = null;
  segnala(null);
  if (ripristina) {
    const { strati, sfondo: base, center, zoom } = prima;
    soltanto(strati);
    if (sfondo !== base) cambiaSfondo(base);
    mappa.easeTo({ center, zoom, duration: calmo ? 0 : 1200 });
  }
  annuncia('percorso', null);
}

function vai(percorso, tappa) {
  attuale = { percorso, tappa };
  const t = percorso.tappe[tappa],
    quante = percorso.tappe.length,
    ultima = tappa === quante - 1;
  const s = $('#s-percorso');
  s.innerHTML = `<header class="capo-percorso">
      <button class="testuale" data-esci>${icona('arrow-left')}Tutti i percorsi</button>
      <p>${esc(percorso.titolo)}</p>
    </header>
    <ol class="passi" aria-label="Tappe">${percorso.tappe
      .map(
        (x, i) =>
          `<li><button data-tappa="${i}" aria-label="Tappa ${i + 1}: ${esc(x.titolo)}"${i === tappa ? ' aria-current="step"' : ''}></button></li>`,
      )
      .join('')}</ol>
    <div class="tappa">
      <h1 tabindex="-1">${esc(t.titolo)}</h1>
      <p>${esc(t.testo)}</p>
      ${t.figura ? `<figure class="prova"><img src="${esc(t.figura[0])}" alt="" /><figcaption>${esc(t.figura[1])}</figcaption></figure>` : ''}
      ${t.azione ? `<button class="pulsante" data-azione="${esc(t.azione[0])}">${esc(t.azione[1])}${icona('arrow-right')}</button>` : ''}
      ${t.fonte ? `<p class="nota">Fonte: ${t.fonte.map(([testo, url]) => (url ? `<a href="${esc(url)}">${esc(testo)}</a>` : esc(testo))).join('; ')}</p>` : ''}
    </div>
    <footer class="avanti">
      <button class="pulsante" data-tappa="${tappa - 1}"${tappa ? '' : ' disabled'}>${icona('arrow-left')}Indietro</button>
      ${ultima ? '<button class="pulsante pieno" data-esci>Fine</button>' : `<button class="pulsante pieno" data-tappa="${tappa + 1}">Avanti${icona('arrow-right')}</button>`}
    </footer>`;
  s.onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if ('esci' in b.dataset) {
      esci();
      annuncia('sezione', 'esplora');
    } else if (b.dataset.tappa) {
      vai(percorso, +b.dataset.tappa);
      $('h1', s).focus({ preventScroll: true });
    } else if (b.dataset.azione) {
      esci(false);
      annuncia('sezione', b.dataset.azione);
    }
  };
  if (sfondo !== (t.sfondo || 'satellite')) cambiaSfondo(t.sfondo || 'satellite');
  soltanto(t.strati || []);
  segnala(t.segno);
  /* Il pannello puo' cambiare altezza: la mappa si muove dopo, cosi' centra lo spazio che resta. */
  const muovi = () => (t.vista === 'laguna' ? inquadra(catalogo.vista) : vola(t.vista));
  requestAnimationFrame(() => requestAnimationFrame(muovi));
  annuncia('percorso', inCorso());
}

/* Con le frecce si passa da una tappa all'altra. */
addEventListener('keydown', (e) => {
  if (!attuale || !e.target.closest?.('#s-percorso, body') || e.target.closest?.('#mappa, input, select')) return;
  const passo = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  const n = attuale.tappa + (passo || 0);
  if (passo && attuale.percorso.tappe[n]) vai(attuale.percorso, n);
});
