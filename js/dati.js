/* La pagina dei dati aperti e l'elenco di quello che manca. */

import { $, copia, esc, icona, peso } from './comuni.js';
import { STATI, provenienza } from './schede.js';
import { catalogo } from './strati.js';

const indirizzo = (file) => new URL(file, document.baseURI).href;

function voce(s) {
  const [simbolo, stato] = STATI[s.stato];
  return `<details class="dato">
    <summary>
      <span class="nome"><b>${esc(s.titolo)}</b><small>${s.scarica ? `${esc(s.formato)}, ${peso(s.peso)}` : 'Non ancora scaricabile'}, ${esc(s.licenza)}</small></span>
      <span class="stato ${s.stato}">${icona(simbolo)}${stato}</span>${icona('chevron-down')}
    </summary>
    <p>${esc(s.testo)}</p>
    ${provenienza(s)}
    ${
      s.scarica
        ? `<div class="azioni"><a class="pulsante piccolo" href="${esc(s.scarica)}" download>${icona('download')}Scarica</a>
      <button class="pulsante piccolo" data-indirizzo="${esc(s.scarica)}">${icona('link')}Copia indirizzo</button></div>`
        : ''
    }
  </details>`;
}

export function creaDati() {
  $('#catalogo').innerHTML = catalogo.gruppi
    .map((g) => {
      const strati = [...catalogo.strati, ...(catalogo.tabelle || [])].filter((s) => s.gruppo === g.id);
      return strati.length ? `<h2>${esc(g.titolo)}</h2>${strati.map(voce).join('')}` : '';
    })
    .join('');
  $('#catalogo').onclick = (e) => {
    const b = e.target.closest('[data-indirizzo]');
    if (b) copia(indirizzo(b.dataset.indirizzo), 'Indirizzo copiato: incollalo in QGIS.');
  };
  /* I dati si aggiornano ogni settimana: nella citazione serve il giorno in cui si sono presi. */
  $('#versione').textContent = catalogo.versione;
  const oggi = new Date().toLocaleDateString('it-IT', { day: 'numeric', month: 'long', year: 'numeric' });
  $('#citazione').append(` Consultato il ${oggi}.`);
  $('#copia-citazione').onclick = () =>
    copia($('#citazione').textContent.replace(/\s+/g, ' ').trim(), 'Citazione copiata.');
  $('#mancano').innerHTML = catalogo.mancano
    .map(([simbolo, titolo, testo]) => `<li>${icona(simbolo)}<div><b>${esc(titolo)}</b><p>${esc(testo)}</p></div></li>`)
    .join('');
}
