/* La galleria delle specie e la scheda di ognuna. */

import { $, $$, annuncia, esc, icona, leggi, num } from './comuni.js';

const IUCN = {
  CR: 'In pericolo critico',
  EN: 'In pericolo',
  VU: 'Vulnerabile',
  NT: 'Quasi minacciata',
  LC: 'Non a rischio',
  DD: 'Dati insufficienti',
};
const RISCHIO = ['CR', 'EN', 'VU', 'NT'];
const ICONE = {
  'Uccelli acquatici': 'bird',
  Pesci: 'fish',
  Crostacei: 'shrimp',
  Molluschi: 'shell',
  'Meduse e spugne': 'waves',
  'Piante sommerse': 'sprout',
  Alghe: 'leaf',
  Microrganismi: 'microscope',
};
const UCCELLI = 'Uccelli acquatici',
  SOTTO = 'Sott’acqua'; // tutti i gruppi tranne gli uccelli
const MESI = ['Gen', 'Feb', 'Mar', 'Apr', 'Mag', 'Giu', 'Lug', 'Ago', 'Set', 'Ott', 'Nov', 'Dic'];
const PAGINA = 36;

let specie = [],
  filtro = SOTTO,
  quante = PAGINA,
  aperta = null,
  pronte;

const simbolo = (s) => ICONE[s.gruppo] || 'shell';
const nome = (s) => s.nome || s.latino;
const foto = (s, pigra = true) =>
  s.foto
    ? `<img src="dati/foto/${encodeURIComponent(s.foto[0])}" width="480" height="360" alt=""${pigra ? ' loading="lazy"' : ''} />`
    : `<span class="senza-foto">${icona(simbolo(s))}</span>`;
const rischio = (s) => (RISCHIO.includes(s.iucn) ? `<span class="iucn ${s.iucn}">${IUCN[s.iucn]}</span>` : '');

const ORDINI = {
  n: (a, b) => b.n - a.n,
  nome: (a, b) => nome(a).localeCompare(nome(b), 'it'),
  rischio: (a, b) => (RISCHIO.indexOf(a.iucn) + 1 || 9) - (RISCHIO.indexOf(b.iucn) + 1 || 9) || b.n - a.n,
};

function mostra() {
  const cerca = $('#cerca').value.trim().toLowerCase(),
    trovate = specie
      .filter(
        (s) =>
          (!filtro || s.gruppo === filtro || (filtro === SOTTO && s.gruppo !== UCCELLI)) &&
          (!cerca || `${s.nome} ${s.latino}`.toLowerCase().includes(cerca)),
      )
      .sort(ORDINI[$('#ordine').value]);
  $('#esito').textContent =
    trovate.length === 1
      ? '1 specie'
      : trovate.length
        ? `${num(trovate.length)} specie`
        : 'Nessuna specie con questo nome.';
  $('#elenco').innerHTML = trovate
    .slice(0, quante)
    .map(
      (s) => `<li><button data-specie="${esc(s.latino)}">
        <span class="foto">${foto(s)}${rischio(s)}</span>
        <b>${esc(nome(s))}</b>${s.nome ? `<i>${esc(s.latino)}</i>` : ''}
      </button></li>`,
    )
    .join('');
  $('#altre').hidden = trovate.length <= quante;
}

/* Dodici barre, una per mese. Il numero si legge al passaggio e nella tabella per chi usa un lettore di schermo. */
function mesi(s) {
  if (!s.mesi) return '';
  const alto = Math.max(...s.mesi);
  return `<h2>Mesi di osservazione</h2>
    <div class="mesi" role="img" aria-label="${s.mesi.map((n, i) => `${MESI[i]} ${n}`).join(', ')}">${s.mesi
      .map(
        (n, i) =>
          `<div title="${MESI[i]}: ${n}"><span class="colonna"><i style="height:${(n / alto) * 100}%"></i></span><small>${MESI[i][0]}</small></div>`,
      )
      .join('')}</div>
    <p class="nota">Dipende anche da quando si va a guardare: un mese vuoto non vuol dire che la specie non ci sia.</p>`;
}

export function apri(latino) {
  const s = specie.find((x) => x.latino === latino);
  if (!s) return chiudi();
  aperta = s.latino;
  const [, autore, licenza, pagina] = s.foto || [];
  const e = $('#specie-scheda');
  e.innerHTML = `<button class="testuale" data-chiudi>${icona('arrow-left')}Tutte le specie</button>
    <figure class="grande">${foto(s, false)}${
      s.foto
        ? `<figcaption>Foto: <a href="${esc(pagina)}">${esc(autore)}</a>, ${esc(licenza)}, ridotta</figcaption>`
        : ''
    }</figure>
    <h1 tabindex="-1">${esc(nome(s))}</h1>
    ${s.nome ? `<p class="latino"><i>${esc(s.latino)}</i></p>` : ''}
    <dl class="fatti">
      <div><dt>Gruppo</dt><dd>${esc(s.gruppo)}</dd></div>
      <div><dt>Osservazioni libere</dt><dd>${num(s.n)}${s.ultimo ? `, l'ultima nel ${s.ultimo}` : ''}</dd></div>
      ${IUCN[s.iucn] ? `<div><dt>Lista rossa mondiale</dt><dd>${rischio(s) || IUCN[s.iucn]}</dd></div>` : ''}
    </dl>
    ${mesi(s)}
    <div class="azioni">
      <a class="pulsante piccolo" href="https://www.gbif.org/species/${s.gbif}">GBIF${icona('external-link')}</a>
      ${s.worms ? `<a class="pulsante piccolo" href="https://www.marinespecies.org/aphia.php?p=taxdetails&id=${s.worms}">WoRMS${icona('external-link')}</a>` : ''}
    </div>`;
  $('#specie-elenco').hidden = true;
  e.hidden = false;
  $('#contenuto').scrollTop = 0;
  annuncia('specie', aperta);
}

let ritorno = 0;
export function chiudi() {
  aperta = null;
  $('#specie-scheda').hidden = true;
  $('#specie-elenco').hidden = false;
  $('#contenuto').scrollTop = ritorno;
  annuncia('specie', null);
}
export const specieAperta = () => aperta;
export const seSpecie = () => pronte;

export function avviaSpecie() {
  pronte = leggi('dati/specie.json')
    .then((elenco) => {
      specie = elenco;
      const conto = {};
      specie.forEach((s) => (conto[s.gruppo] = (conto[s.gruppo] || 0) + 1));
      const gruppi = Object.entries(conto).sort((a, b) => b[1] - a[1]),
        sotto = gruppi.filter(([g]) => g !== UCCELLI);
      $('#gruppi').innerHTML = [
        [SOTTO, specie.length - conto[UCCELLI]],
        [UCCELLI, conto[UCCELLI]],
        ...sotto,
        ['', specie.length],
      ]
        .map(
          ([g, n]) =>
            `<button data-gruppo="${esc(g)}" aria-pressed="${g === filtro}">${ICONE[g] ? icona(ICONE[g]) : ''}${esc(g || 'Tutte')}<small>${n}</small></button>`,
        )
        .join('');
      mostra();
    })
    .catch(() => ($('#esito').textContent = 'Elenco non disponibile.'));
  const daCapo = () => {
    quante = PAGINA;
    mostra();
  };
  $('#cerca').oninput = daCapo;
  $('#ordine').onchange = daCapo;
  $('#gruppi').onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    filtro = b.dataset.gruppo;
    $$('#gruppi button').forEach((x) => x.setAttribute('aria-pressed', x === b));
    daCapo();
  };
  $('#altre').onclick = () => {
    const primo = quante;
    quante += PAGINA;
    mostra();
    $$('#elenco button')[primo]?.focus({ preventScroll: true });
  };
  $('#elenco').onclick = (e) => {
    const b = e.target.closest('[data-specie]');
    if (!b) return;
    ritorno = $('#contenuto').scrollTop;
    apri(b.dataset.specie);
    $('#specie-scheda h1').focus({ preventScroll: true });
  };
  $('#specie-scheda').onclick = (e) => {
    if (e.target.closest('[data-chiudi]')) {
      const da = aperta;
      chiudi();
      $(`[data-specie="${CSS.escape(da)}"]`)?.focus({ preventScroll: true });
    }
  };
}
