/* I percorsi guidati: ogni tappa muove la mappa, accende gli strati giusti e racconta una cosa sola. */

import { $, BOZZA, annuncia, ascolta, calmo, esc, icona, leggi } from './comuni.js';
import { disegna } from './figure.js';
import { aggiornaTitolo, campo, inInglese } from './lingua.js';
import { cambiaSfondo, cosaSiVede, inquadra, mappa, segnala, sfondo, vola, zoomGiusto } from './mappa.js';
import { apri } from './specie.js';
import { accesi, catalogo, soltanto, strato } from './strati.js';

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

function aggiornaElenco() {
  const en = inInglese();
  $('#percorsi').innerHTML = percorsi
    .map(
      (p) => `<li><button data-percorso="${p.id}">
        <img src="${immagine(p)}" width="480" height="540" alt="" />
        <span><b>${esc(campo(p, 'titolo'))}</b><small>${p.riservato ? (en ? 'Local only' : 'Solo su questo computer') : `${p.tappe.length} ${en ? 'steps' : 'tappe'}`}</small></span>
      </button></li>`,
    )
    .join('');
}

export function creaElenco() {
  aggiornaElenco();
  $('#percorsi').onclick = (e) => {
    const b = e.target.closest('[data-percorso]');
    if (b) parti(b.dataset.percorso);
  };
  ascolta('lingua', () => {
    aggiornaElenco();
    if (attuale) vai(attuale.percorso, attuale.tappa, true);
  });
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

/* Due fonti diverse, sempre distinte: da dove viene l'immagine sotto e da dove vengono i fatti del testo. */
function fonti(t) {
  const en = inInglese(),
    { titolo, credito } = cosaSiVede(t.vista.length === 3 ? zoomGiusto(t.vista[2]) : 12),
    strati = (t.strati || []).map(strato).filter(Boolean),
    voci = [
      `${titolo} (${credito})`,
      ...strati.map((s) => `${esc(campo(s, 'titolo'))} (${esc(campo(s, 'credito') || campo(s, 'fonte'))})`),
    ],
    testo = (campo(t, 'fonte') || []).map(([nome, url]) =>
      url ? `<a href="${esc(url)}">${esc(nome)}</a>` : esc(nome),
    );
  return `<dl class="fonti"><div><dt>${en ? 'On the map' : 'Nella mappa'}</dt><dd>${voci.join('<br />')}</dd></div>${
    testo.length ? `<div><dt>${en ? 'For the text' : 'Per il testo'}</dt><dd>${testo.join('<br />')}</dd></div>` : ''
  }</dl>`;
}

function vai(percorso, tappa, resta = false) {
  attuale = { percorso, tappa };
  const en = inInglese(),
    t = percorso.tappe[tappa],
    quante = percorso.tappe.length,
    ultima = tappa === quante - 1,
    s = $('#s-percorso'),
    azione = campo(t, 'azione');
  if (sfondo !== (t.sfondo || 'satellite')) cambiaSfondo(t.sfondo || 'satellite');
  s.innerHTML = `<header class="copertina">
      <img src="${immagine(percorso)}" alt="" />
      <button data-esci aria-label="${en ? 'All paths' : 'Tutti i percorsi'}">${icona('arrow-left')}</button>
      <p>${esc(campo(percorso, 'titolo'))}</p>
    </header>
    <ol class="passi" aria-label="${en ? 'Steps' : 'Tappe'}">${percorso.tappe
      .map(
        (x, i) =>
          `<li><button data-tappa="${i}" aria-label="${en ? 'Step' : 'Tappa'} ${i + 1}: ${esc(campo(x, 'titolo'))}"${i === tappa ? ' aria-current="step"' : i < tappa ? ' class="fatta"' : ''}></button></li>`,
      )
      .join('')}</ol>
    <div class="tappa">
      <h1 tabindex="-1">${esc(campo(t, 'titolo'))}</h1>
      <p>${esc(campo(t, 'testo'))}</p>
      <figure class="figura" hidden></figure>
      ${azione ? `<button class="pulsante" data-azione="${esc(azione[0])}" data-tema="${esc(azione[2])}">${esc(azione[1])}${icona('arrow-right')}</button>` : ''}
      ${fonti(t)}
    </div>
    <footer class="avanti">
      <button class="pulsante" data-tappa="${tappa - 1}"${tappa ? '' : ' disabled'}>${icona('arrow-left')}${en ? 'Back' : 'Indietro'}</button>
      ${ultima ? `<button class="pulsante pieno" data-esci>${en ? 'Done' : 'Fine'}</button>` : `<button class="pulsante pieno" data-tappa="${tappa + 1}">${en ? 'Next' : 'Avanti'}${icona('arrow-right')}</button>`}
    </footer>`;
  const figura = $('.figura', s);
  disegna(t.figura).then((disegno) => {
    figura.innerHTML = disegno;
    figura.hidden = !disegno;
  });
  s.onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    if ('esci' in b.dataset) {
      esci();
      annuncia('sezione', 'esplora');
    } else if (b.dataset.tappa) {
      vai(percorso, +b.dataset.tappa);
      $('h1', s).focus({ preventScroll: true });
    } else if (b.dataset.azione || b.dataset.specieAperta) {
      esci(false);
      if (b.dataset.tema) annuncia('tema', b.dataset.tema);
      annuncia('sezione', b.dataset.azione || 'specie');
      if (b.dataset.specieAperta) apri(b.dataset.specieAperta);
    }
  };
  /* Il confine fra le due immagini della figura "confronto": si trascina da qualsiasi punto, con le dita o con il mouse. Il
     cursore nascosto serve alla tastiera e ai lettori di schermo. */
  s.oninput = (e) => e.target.closest('.confronto')?.style.setProperty('--taglio', `${e.target.value}%`);
  s.onpointerdown = s.onpointermove = (e) => {
    const c = e.target.closest('.confronto');
    if (!c || !e.buttons) return;
    const { left, width } = c.getBoundingClientRect();
    $('input', c).value = Math.max(0, Math.min(100, ((e.clientX - left) / width) * 100));
    c.style.setProperty('--taglio', `${$('input', c).value}%`);
  };
  if (!resta) soltanto(t.strati || []);
  segnala(campo(t, 'segno'));
  aggiornaTitolo();
  /* Il pannello puo' cambiare altezza: la mappa si muove dopo, cosi' centra lo spazio che resta. */
  if (!resta) {
    const muovi = () =>
      t.vista.length === 3 ? vola(t.vista) : inquadra(t.vista === 'laguna' ? catalogo.vista : t.vista);
    requestAnimationFrame(() => requestAnimationFrame(muovi));
  }
  annuncia('percorso', inCorso());
}

/* Con le frecce si passa da una tappa all'altra. */
addEventListener('keydown', (e) => {
  if (!attuale || !e.target.closest?.('#s-percorso, body') || e.target.closest?.('#mappa, input, select')) return;
  const passo = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  const n = attuale.tappa + (passo || 0);
  if (passo && attuale.percorso.tappe[n]) vai(attuale.percorso, n);
});
