/* La pagina dei dati aperti: quanto sono affidabili, i file da scaricare e l'elenco di quello che manca. */

import { $, copia, esc, icona, peso } from './comuni.js';
import { citazione, etichetta, inBreve, perEsteso } from './schede.js';
import { catalogo } from './strati.js';

const indirizzo = (file) => new URL(file, document.baseURI).href;
const tutti = () => [...catalogo.strati, ...(catalogo.tabelle || [])].filter((s) => s.scarica);

/* Un file: la scheda breve, la descrizione da aprire e i pulsanti. Le tabelle non sono sulla mappa: li' il testo si legge subito. */
function file(s, titolo) {
  const tabella = !s.variabile;
  return `${titolo ? `<h3>${esc(titolo)}</h3>` : ''}${tabella ? `<p>${esc(s.testo)}</p>` : ''}
    ${inBreve(s)}
    <details><summary>Descrizione completa${icona('chevron-down')}</summary>${perEsteso(tabella ? { ...s, testo: '' } : s)}</details>
    <div class="azioni">
      <a class="pulsante piccolo" href="${esc(s.scarica)}" download>${icona('download')}${esc(s.formato)}, ${peso(s.peso)}</a>
      ${s.scheda ? `<a class="pulsante piccolo" href="${esc(s.scheda)}" target="_blank" rel="noopener">${icona('file-text')}Metodo, PDF</a>` : ''}
      <button class="pulsante piccolo" data-indirizzo="${esc(s.scarica)}">${icona('link')}Indirizzo</button>
      <button class="pulsante piccolo" data-citazione="${s.id}">${icona('quote')}Cita</button>
    </div>`;
}

/* Gli strati della stessa famiglia stanno in una voce sola. */
function voci(gruppo) {
  const elenco = [];
  for (const s of tutti().filter((x) => x.gruppo === gruppo.id)) {
    const f = s.famiglia && catalogo.famiglie.find((x) => x.id === s.famiglia),
      gia = f && elenco.find((v) => v.famiglia === f.id);
    gia ? gia.file.push(s) : elenco.push({ famiglia: f?.id, titolo: f?.titolo || s.titolo, file: [s] });
  }
  return elenco;
}

function voce(v) {
  const formati = [...new Set(v.file.map((s) => s.formato))].join(', '),
    quanti = v.file.length > 1 ? `${v.file.length} file, ` : '',
    unico = v.file.length === 1;
  return `<details class="dato">
    <summary>
      <span class="nome"><b>${esc(v.titolo)}</b><small>${quanti}${esc(formati)}, ${peso(v.file.reduce((n, s) => n + s.peso, 0))}</small></span>
      ${etichetta(v.file[0])}${icona('chevron-down')}
    </summary>
    ${v.file.map((s) => file(s, unico ? '' : s.voce || s.titolo)).join('')}
  </details>`;
}

/* Con che cosa sono stati confrontati i numeri del sito, e quanto tornano. */
function verifiche() {
  const righe = catalogo.verifiche.map(
      (v) => `<tr><th scope="row">${esc(v.che)}<small>${esc(v.contro)}</small></th><td>${esc(v.scarto || '–')}</td><td>${esc(v.errore)}</td></tr>`,
    ),
    note = catalogo.verifiche.filter((v) => v.nota).map((v) => `<li><b>${esc(v.che)}.</b> ${esc(v.nota)}</li>`);
  $('#verifiche').innerHTML = `<table>
      <thead><tr><th scope="col">Che cosa, e contro che cosa</th><th scope="col">Scarto medio</th><th scope="col">Errore tipico</th></tr></thead>
      <tbody>${righe.join('')}</tbody>
    </table>
    <details><summary>Note alla tabella${icona('chevron-down')}</summary><ul class="punti">${note.join('')}</ul></details>`;
}

/* Il catalogo nella forma che leggono i motori di ricerca dei dati (schema.org). */
function perMotori() {
  const e = document.createElement('script'),
    casa = 'https://open-stagnone.github.io/',
    chi = { '@type': 'Organization', name: 'Open Stagnone', url: casa };
  e.type = 'application/ld+json';
  e.textContent = JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'DataCatalog',
    name: 'Open Stagnone',
    description: 'Dati aperti sullo Stagnone di Marsala: temperatura, circolazione, batimetria, linea di riva, habitat e specie.',
    url: casa,
    version: catalogo.versione,
    inLanguage: 'it',
    dataset: tutti().map((s) => ({
      '@type': 'Dataset',
      name: s.titolo,
      description: s.testo,
      url: `${casa}#sezione=dati`,
      creator: chi,
      license: s.licenza,
      isAccessibleForFree: true,
      ...(s.variabile && { variableMeasured: s.variabile }),
      ...(s.periodo && { temporalCoverage: s.periodo }),
      ...(s.fonte && { isBasedOn: s.fonte }),
      spatialCoverage: { '@type': 'Place', name: 'Stagnone di Marsala, Sicilia', geo: { '@type': 'GeoShape', box: '37.77 12.38 37.96 12.51' } },
      distribution: { '@type': 'DataDownload', encodingFormat: s.formato, contentSize: `${s.peso} B`, contentUrl: casa + s.scarica },
    })),
  });
  document.head.append(e);
}

export function creaDati() {
  $('#catalogo').innerHTML = catalogo.gruppi
    .map((g) => {
      const elenco = voci(g);
      return elenco.length ? `<h3 class="gruppo">${esc(g.titolo)}</h3>${elenco.map(voce).join('')}` : '';
    })
    .join('');
  $('#catalogo').onclick = (e) => {
    const b = e.target.closest('button');
    if (b?.dataset.indirizzo) copia(indirizzo(b.dataset.indirizzo), 'Indirizzo copiato: incollalo in QGIS.');
    if (b?.dataset.citazione)
      copia(citazione(tutti().find((s) => s.id === b.dataset.citazione)), 'Citazione copiata.');
  };
  verifiche();
  perMotori();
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
