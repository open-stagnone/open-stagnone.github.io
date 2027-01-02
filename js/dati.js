/* La pagina dei dati aperti: quanto sono affidabili, i file da scaricare e l'elenco di quello che manca. */

import { $, ascolta, copia, esc, icona, peso } from './comuni.js';
import { campo, inInglese, lingua } from './lingua.js';
import { citazione, etichetta, inBreve, perEsteso } from './schede.js';
import { catalogo } from './strati.js';

const indirizzo = (file) => new URL(file, document.baseURI).href;
const tutti = () => [...catalogo.strati, ...(catalogo.tabelle || [])].filter((s) => s.scarica);

/* Un file: la scheda breve, la descrizione da aprire e i pulsanti. Le tabelle non sono sulla mappa: li' il testo si legge subito. */
function file(s, titolo) {
  const en = inInglese(),
    tabella = !s.variabile;
  return `${titolo ? `<h3>${esc(titolo)}</h3>` : ''}${tabella ? `<p>${esc(campo(s, 'testo'))}</p>` : ''}
    ${inBreve(s)}
    <details><summary>${en ? 'Full description' : 'Descrizione completa'}${icona('chevron-down')}</summary>${perEsteso(
      tabella ? { ...s, testo: '', testo_en: '' } : s,
    )}</details>
    <div class="azioni">
      <a class="pulsante piccolo" href="${esc(s.scarica)}" download>${icona('download')}${esc(s.formato)}, ${peso(s.peso)}</a>
      ${
        s.scheda
          ? `<a class="pulsante piccolo" href="${esc(s.scheda)}" target="_blank" rel="noopener">${icona('file-text')}${
              en ? 'Method, PDF' : 'Metodo, PDF'
            }</a>`
          : ''
      }
      <button class="pulsante piccolo" data-indirizzo="${esc(s.scarica)}">${icona('link')}${en ? 'Address' : 'Indirizzo'}</button>
      <button class="pulsante piccolo" data-citazione="${s.id}">${icona('quote')}${en ? 'Cite' : 'Cita'}</button>
    </div>`;
}

/* Gli strati della stessa famiglia stanno in una voce sola. */
function voci(gruppo) {
  const elenco = [];
  for (const s of tutti().filter((x) => x.gruppo === gruppo.id)) {
    const f = s.famiglia && catalogo.famiglie.find((x) => x.id === s.famiglia),
      gia = f && elenco.find((v) => v.famiglia === f.id);
    gia
      ? gia.file.push(s)
      : elenco.push({ famiglia: f?.id, titolo: (f && campo(f, 'titolo')) || campo(s, 'titolo'), file: [s] });
  }
  return elenco;
}

function voce(v) {
  const en = inInglese(),
    formatSet = [...new Set(v.file.map((s) => s.formato))].join(', '),
    quanti = v.file.length > 1 ? `${v.file.length} ${en ? 'files' : 'file'}, ` : '',
    unico = v.file.length === 1;
  return `<details class="dato">
    <summary>
      <span class="nome"><b>${esc(v.titolo)}</b><small>${quanti}${esc(formatSet)}, ${peso(v.file.reduce((n, s) => n + s.peso, 0))}</small></span>
      ${etichetta(v.file[0])}${icona('chevron-down')}
    </summary>
    ${v.file.map((s) => file(s, unico ? '' : campo(s, 'voce') || campo(s, 'titolo'))).join('')}
  </details>`;
}

/* Con che cosa sono stati confrontati i numeri del sito, e quanto tornano. */
function verifiche() {
  const en = inInglese(),
    righe = catalogo.verifiche.map(
      (v) =>
        `<tr><th scope="row">${esc(campo(v, 'che'))}<small>${esc(campo(v, 'contro'))}</small></th><td>${esc(
          campo(v, 'scarto') || '–',
        )}</td><td>${esc(campo(v, 'errore'))}</td></tr>`,
    ),
    note = catalogo.verifiche
      .filter((v) => campo(v, 'nota'))
      .map((v) => `<li><b>${esc(campo(v, 'che'))}.</b> ${esc(campo(v, 'nota'))}</li>`);
  $('#verifiche').innerHTML = `<table>
      <thead><tr><th scope="col">${en ? 'What, and against what' : 'Che cosa, e contro che cosa'}</th><th scope="col">${
        en ? 'Mean bias' : 'Scarto medio'
      }</th><th scope="col">${en ? 'Typical error' : 'Errore tipico'}</th></tr></thead>
      <tbody>${righe.join('')}</tbody>
    </table>
    <details><summary>${en ? 'Table notes' : 'Note alla tabella'}${icona('chevron-down')}</summary><ul class="punti">${note.join('')}</ul></details>`;
}

/* Il catalogo nella forma che leggono i motori di ricerca dei dati (schema.org). */
function perMotori() {
  const en = inInglese(),
    casa = 'https://open-stagnone.github.io/',
    chi = { '@type': 'Organization', name: 'Open Stagnone', url: casa };
  let e = $('#catalogo-ld');
  if (!e) {
    e = document.createElement('script');
    e.id = 'catalogo-ld';
    e.type = 'application/ld+json';
    document.head.append(e);
  }
  e.textContent = JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'DataCatalog',
    name: 'Open Stagnone',
    description: en
      ? 'Open data on the Stagnone of Marsala: temperature, circulation, bathymetry, shoreline, habitats and species.'
      : 'Dati aperti sullo Stagnone di Marsala: temperatura, circolazione, batimetria, linea di riva, habitat e specie.',
    url: casa,
    version: catalogo.versione,
    inLanguage: lingua(),
    dataset: tutti().map((s) => ({
      '@type': 'Dataset',
      name: campo(s, 'titolo'),
      description: campo(s, 'testo'),
      url: `${casa}#sezione=dati`,
      creator: chi,
      license: s.licenza,
      isAccessibleForFree: true,
      ...(campo(s, 'variabile') && { variableMeasured: campo(s, 'variabile') }),
      ...(campo(s, 'periodo') && { temporalCoverage: campo(s, 'periodo') }),
      ...(campo(s, 'fonte') && { isBasedOn: campo(s, 'fonte') }),
      spatialCoverage: {
        '@type': 'Place',
        name: en ? 'Stagnone of Marsala, Sicily' : 'Stagnone di Marsala, Sicilia',
        geo: { '@type': 'GeoShape', box: '37.77 12.38 37.96 12.51' },
      },
      distribution: {
        '@type': 'DataDownload',
        encodingFormat: s.formato,
        contentSize: `${s.peso} B`,
        contentUrl: casa + s.scarica,
      },
    })),
  });
}

function renderDati() {
  const en = inInglese();
  $('#catalogo').innerHTML = catalogo.gruppi
    .map((g) => {
      const elenco = voci(g);
      return elenco.length ? `<h3 class="gruppo">${esc(campo(g, 'titolo'))}</h3>${elenco.map(voce).join('')}` : '';
    })
    .join('');
  verifiche();
  perMotori();
  /* I dati si aggiornano ogni settimana: nella citazione serve il giorno in cui si sono presi. */
  $('#versione').textContent = catalogo.versione;
  const oggi = new Date().toLocaleDateString(en ? 'en-GB' : 'it-IT', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
  const dataEl = $('#citazione-data');
  if (dataEl) dataEl.textContent = en ? ` Accessed ${oggi}.` : ` Consultato il ${oggi}.`;
  const mancano = campo(catalogo, 'mancano') || catalogo.mancano || [];
  $('#mancano').innerHTML = mancano
    .map(([simbolo, titolo, testo]) => `<li>${icona(simbolo)}<div><b>${esc(titolo)}</b><p>${esc(testo)}</p></div></li>`)
    .join('');
}

export function creaDati() {
  renderDati();
  $('#catalogo').onclick = (e) => {
    const b = e.target.closest('button'),
      en = inInglese();
    if (b?.dataset.indirizzo)
      copia(
        indirizzo(b.dataset.indirizzo),
        en ? 'Address copied: paste it in QGIS.' : 'Indirizzo copiato: incollalo in QGIS.',
      );
    if (b?.dataset.citazione)
      copia(
        citazione(tutti().find((s) => s.id === b.dataset.citazione)),
        en ? 'Citation copied.' : 'Citazione copiata.',
      );
  };
  $('#copia-citazione').onclick = () =>
    copia(
      $('#citazione').textContent.replace(/\s+/g, ' ').trim(),
      inInglese() ? 'Citation copied.' : 'Citazione copiata.',
    );
  ascolta('lingua', renderDati);
}
