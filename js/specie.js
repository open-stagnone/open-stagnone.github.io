/* La galleria delle specie e la scheda di ognuna. */

import { $, $$, annuncia, ascolta, esc, icona, leggi, num } from './comuni.js';
import {
  MESI_CORTI,
  MESI_CORTI_EN,
  campo,
  inInglese,
  lingua,
  traduciSpecieAutore,
  traduciSpecieGruppo,
  traduciSpecieLicenza,
} from './lingua.js';

const IUCN = {
  CR: 'In pericolo critico',
  EN: 'In pericolo',
  VU: 'Vulnerabile',
  NT: 'Quasi minacciata',
  LC: 'Non a rischio',
  DD: 'Dati insufficienti',
};
const IUCN_EN = {
  CR: 'Critically Endangered',
  EN: 'Endangered',
  VU: 'Vulnerable',
  NT: 'Near Threatened',
  LC: 'Least Concern',
  DD: 'Data Deficient',
};
const iucnNome = (c) => (inInglese() ? IUCN_EN[c] : IUCN[c]);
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
  SOTTO = '__sotto__'; // tutti i gruppi tranne gli uccelli (id canonico)
const mesiNomi = () => (inInglese() ? MESI_CORTI_EN : MESI_CORTI);
const PAGINA = 36;

let specie = [],
  filtro = SOTTO,
  quante = PAGINA,
  aperta = null,
  pronte,
  erroreCarico = false;

const simbolo = (s) => ICONE[s.gruppo] || 'shell';
const nome = (s) => (inInglese() ? s.nome_en || s.latino : s.nome || s.latino);
const foto = (s, pigra = true) =>
  s.foto
    ? `<img src="dati/foto/${encodeURIComponent(s.foto[0])}" width="480" height="360" alt=""${pigra ? ' loading="lazy"' : ''} />`
    : `<span class="senza-foto">${icona(simbolo(s))}</span>`;
const rischio = (s) =>
  RISCHIO.includes(s.iucn) ? `<span class="iucn ${s.iucn}">${iucnNome(s.iucn)}</span>` : '';

const ORDINI = {
  n: (a, b) => b.n - a.n,
  nome: (a, b) => nome(a).localeCompare(nome(b), lingua()),
  rischio: (a, b) => (RISCHIO.indexOf(a.iucn) + 1 || 9) - (RISCHIO.indexOf(b.iucn) + 1 || 9) || b.n - a.n,
};

function mostra() {
  const en = inInglese(),
    cerca = $('#cerca').value.trim().toLowerCase(),
    trovate = specie
      .filter(
        (s) =>
          (!filtro || s.gruppo === filtro || (filtro === SOTTO && s.gruppo !== UCCELLI)) &&
          (!cerca || `${s.nome || ''} ${s.nome_en || ''} ${s.latino}`.toLowerCase().includes(cerca)),
      )
      .sort(ORDINI[$('#ordine').value]);
  $('#esito').textContent =
    trovate.length === 1
      ? en
        ? '1 species'
        : '1 specie'
      : trovate.length
        ? `${num(trovate.length)} ${en ? 'species' : 'specie'}`
        : en
          ? 'No species match this name.'
          : 'Nessuna specie con questo nome.';
  $('#elenco').innerHTML = trovate
    .slice(0, quante)
    .map(
      (s) => `<li><button data-specie="${esc(s.latino)}">
        <span class="foto">${foto(s)}${rischio(s)}</span>
        <b>${esc(nome(s))}</b>${nome(s) !== s.latino ? `<i>${esc(s.latino)}</i>` : ''}
      </button></li>`,
    )
    .join('');
  $('#altre').hidden = trovate.length <= quante;
}

/* Dodici barre, una per mese. Il numero si legge al passaggio e nella tabella per chi usa un lettore di schermo. */
function mesi(s) {
  if (!s.mesi) return '';
  const en = inInglese(),
    m = mesiNomi(),
    alto = Math.max(...s.mesi);
  return `<h2>${en ? 'Observation months' : 'Mesi di osservazione'}</h2>
    <div class="mesi" role="img" aria-label="${s.mesi.map((n, i) => `${m[i]} ${n}`).join(', ')}">${s.mesi
      .map(
        (n, i) =>
          `<div title="${m[i]}: ${n}"><span class="colonna"><i style="height:${(n / alto) * 100}%"></i></span><small>${m[i][0]}</small></div>`,
      )
      .join('')}</div>
    <p class="nota">${
      en
        ? 'It also depends on when observers go out: an empty month does not mean the species is absent.'
        : 'Dipende anche da quando si va a guardare: un mese vuoto non vuol dire che la specie non ci sia.'
    }</p>`;
}

export function apri(latino) {
  const s = specie.find((x) => x.latino === latino);
  if (!s) return chiudi();
  const en = inInglese();
  aperta = s.latino;
  const [, autore, licenza, pagina] = s.foto || [],
    e = $('#specie-scheda'),
    titolo = nome(s),
    fonti =
      s.fonti && s.fonti.length
        ? `<h2>${en ? 'Sources for Stagnone' : 'Fonti per lo Stagnone'}</h2><ul class="punti">${s.fonti
            .map((f) => {
              const label = esc(campo(f, 'titolo') || f.titolo || '');
              return `<li>${f.url ? `<a href="${esc(f.url)}">${label}</a>` : label}</li>`;
            })
            .join('')}</ul>`
        : '';
  e.innerHTML = `<button class="testuale" data-chiudi>${icona('arrow-left')}${
    en ? 'All species' : 'Tutte le specie'
  }</button>
    <figure class="grande">${foto(s, false)}${
      s.foto
        ? `<figcaption>${en ? 'Photo' : 'Foto'}: <a href="${esc(pagina)}">${esc(traduciSpecieAutore(autore))}</a>, ${esc(
            traduciSpecieLicenza(licenza),
          )}, ${en ? 'cropped' : 'ridotta'}</figcaption>`
        : ''
    }</figure>
    <h1 tabindex="-1">${esc(titolo)}</h1>
    ${titolo !== s.latino ? `<p class="latino"><i>${esc(s.latino)}</i></p>` : ''}
    <dl class="fatti">
      <div><dt>${en ? 'Group' : 'Gruppo'}</dt><dd>${esc(traduciSpecieGruppo(s.gruppo))}</dd></div>
      <div><dt>${en ? 'Open observations' : 'Osservazioni libere'}</dt><dd>${num(s.n)}${
        s.ultimo ? (en ? `, latest in ${s.ultimo}` : `, l'ultima nel ${s.ultimo}`) : ''
      }</dd></div>
      ${
        iucnNome(s.iucn)
          ? `<div><dt>${en ? 'Global Red List' : 'Lista rossa mondiale'}</dt><dd>${rischio(s) || iucnNome(s.iucn)}</dd></div>`
          : ''
      }
    </dl>
    ${mesi(s)}
    ${fonti}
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

function popolaGruppi() {
  if (!specie.length) return;
  const en = inInglese(),
    conto = {};
  specie.forEach((s) => (conto[s.gruppo] = (conto[s.gruppo] || 0) + 1));
  const gruppi = Object.entries(conto).sort((a, b) => b[1] - a[1]),
    sotto = gruppi.filter(([g]) => g !== UCCELLI);
  $('#gruppi').innerHTML = [
    [SOTTO, specie.length - (conto[UCCELLI] || 0), en ? 'Underwater' : 'Sott’acqua'],
    [UCCELLI, conto[UCCELLI] || 0, traduciSpecieGruppo(UCCELLI)],
    ...sotto.map(([g, n]) => [g, n, traduciSpecieGruppo(g)]),
    ['', specie.length, en ? 'All' : 'Tutte'],
  ]
    .map(
      ([g, n, etichetta]) =>
        `<button data-gruppo="${esc(g)}" aria-pressed="${g === filtro}">${ICONE[g] ? icona(ICONE[g]) : ''}${esc(
          etichetta,
        )}<small>${n}</small></button>`,
    )
    .join('');
}

export function avviaSpecie() {
  pronte = leggi('dati/specie.json')
    .then((elenco) => {
      specie = elenco;
      popolaGruppi();
      mostra();
    })
    .catch(() => {
      erroreCarico = true;
      $('#esito').textContent = inInglese() ? 'List not available.' : 'Elenco non disponibile.';
    });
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
  ascolta('lingua', () => {
    if (erroreCarico) {
      $('#esito').textContent = inInglese() ? 'List not available.' : 'Elenco non disponibile.';
      return;
    }
    if (!specie.length) return;
    popolaGruppi();
    mostra();
    if (aperta) apri(aperta);
  });
}
