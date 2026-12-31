/* Le schede degli strati nel pannello e la legenda sulla mappa. */

import { posto } from './calcoli.js';
import { $, $$, annuncia, ascolta, avviso, copia, esc, icona, peso, telefono } from './comuni.js';
import { comandi, siPuo } from './contrasto.js';
import { cosaSiVede, inquadra } from './mappa.js';
import { alza } from './pannello.js';
import { accendi, accesi, cartella, catalogo, soltanto, strato, trasparenza } from './strati.js';

/* Quanto fidarsi, in una parola. La spiegazione si legge nella descrizione completa. */
export const STATI = {
  validato: ['badge-check', 'Validato', 'Confrontato con misure indipendenti.'],
  esplorativo: ['compass', 'Esplorativo', 'Utile per capire e confrontare, non per progettare.'],
  ufficiale: ['landmark', 'Ufficiale', 'Dato di un ente pubblico, riportato com’è.'],
  collaborativo: ['users', 'Collaborativo', 'Raccolto da molte persone, senza un piano di rilievo.'],
  immagine: ['image', 'Immagine', 'Da guardare: non è una misura.'],
  riferimento: ['map-pin', 'Riferimento', 'Serve a orientarsi e a confrontare le zone.'],
  da_confermare: ['circle-help', 'Da confermare', 'Origine o permesso ancora da chiarire.'],
};

/* Quello che serve subito a chi deve decidere se il dato va bene per il suo lavoro. */
const RIGHE = [
  ['variabile', 'Variabile'],
  ['dato', 'Dato'],
  ['periodo', 'Periodo'],
  ['campione', 'Campione'],
  ['risoluzione', 'Risoluzione'],
  ['incertezza', 'Incertezza'],
  ['verifica', 'Verifica'],
];

const sfumatura = (colori) => `linear-gradient(90deg, ${colori.join(', ')})`;

export function legenda(s) {
  const l = s.adattata || s.legenda;
  if (!l) return '';
  if (l.voci) {
    const segno = { circle: 'punto', line: 'tratto' }[s.stile?.tipo] || '';
    return `<ul class="voci">${l.voci
      .map(([colore, testo]) => `<li><i class="${segno}" style="background:${esc(colore)}"></i>${esc(testo)}</li>`)
      .join('')}</ul>`;
  }
  const { colori, intervallo } = l,
    tacche = l.tacche || [
      [0, l.da],
      [1, l.a],
    ],
    scala = l.tacche && intervallo ? l : { intervallo: [0, 1] };
  return `<div class="scala">${l.titolo ? `<p>${esc(l.titolo)}</p>` : ''}<div class="riga-colori" style="background:${sfumatura(colori)}"></div><div class="tacche">${tacche
    .map(([v, testo]) => `<span style="left:${posto(v, scala) * 100}%">${esc(testo)}</span>`)
    .join('')}</div></div>`;
}

const SCRIPT = 'https://github.com/open-stagnone/open-stagnone.github.io/blob/main/strumenti/';

export function etichetta(s) {
  const [simbolo, stato, spiegazione] = STATI[s.stato];
  return `<span class="stato ${s.stato}" title="${esc(spiegazione)}">${icona(simbolo)}${stato}</span>`;
}

/* Un numero non va a capo lontano dalla sua unita' o dal suo simbolo. */
const uniti = (testo) =>
  esc(testo)
    .replace(/(\d) (?=(?:m|cm|km²?|°C|psu|UTC|date|giorni|passaggi)(?![\wà]))/g, '$1&nbsp;')
    .replace(/\b(r|L) (?=\d)/g, '$1&nbsp;');

export const inBreve = (s) =>
  `<dl class="in-breve">${RIGHE.filter(([campo]) => s[campo])
    .map(([campo, nome]) => `<div><dt>${nome}</dt><dd>${uniti(s[campo])}</dd></div>`)
    .join('')}<div><dt>Affidabilità</dt><dd>${etichetta(s)}</dd></div></dl>`;

/* La stessa cosa spiegata per esteso, con parole semplici. */
export function perEsteso(s) {
  const parte = (titolo, testo) => (testo ? `<h3>${titolo}</h3><p>${testo}</p>` : ''),
    voci = (s.riferimenti || []).map(([testo, url]) => `<li><a href="${esc(url)}">${esc(testo)}</a></li>`);
  if (s.codice) voci.push(`<li>Codice: <a href="${SCRIPT}${esc(s.codice)}">${esc(s.codice)}</a></li>`);
  return `<div class="per-esteso">
    ${parte('Che cosa mostra', esc(s.testo))}
    ${parte('Come si ottiene', esc(s.metodo))}
    ${parte('Limiti', `<b>${STATI[s.stato][1]}.</b> ${STATI[s.stato][2]} ${esc(s.limite)}`)}
    ${parte('Fonte e licenza', `${esc(s.fonte).replace(/\.$/, '')}. ${esc(s.licenza)}.`)}
    ${voci.length ? `<ul>${voci.join('')}</ul>` : ''}
  </div>`;
}

const prova = (s) =>
  s.figura
    ? `<figure class="prova"><img src="${esc(s.figura.file)}" alt="" loading="lazy" /><figcaption>${esc(s.figura.testo)}</figcaption></figure>`
    : '';

/* Come citare uno strato: titolo, versione, indirizzo che lo riapre, fonte e giorno. */
export function citazione(s) {
  const oggi = new Date().toLocaleDateString('it-IT', { day: 'numeric', month: 'long', year: 'numeric' }),
    dove = catalogo.strati.includes(s) ? `#sezione=strati&strati=${s.id}` : '#sezione=dati';
  return `Open Stagnone (${new Date().getFullYear()}). ${s.titolo}. Versione ${catalogo.versione}. https://open-stagnone.github.io/${dove}. ${s.fonte.replace(/\.$/, '')}. Consultato il ${oggi}.`;
}

/* ---------- dettagli, una volta acceso ---------- */

/* Se una descrizione completa e' aperta resta aperta anche cambiando scelta: chi confronta non deve riaprirla ogni volta. */
let estesa = false;

function dettagli(s) {
  return `${legenda(s)}
    ${comandi(s)}
    ${inBreve(s)}
    ${s.tipo === 'raster' ? `<label class="cursore">Trasparenza<input type="range" min="0" max="1" step="0.05" value="${(1 - (s.opacita ?? 0.86)).toFixed(2)}" data-trasparenza="${s.id}" /></label>` : ''}
    <details${estesa ? ' open' : ''}><summary>Descrizione completa${icona('chevron-down')}</summary>${perEsteso(s)}${prova(s)}</details>
    <div class="azioni">
      ${s.scarica ? `<a class="pulsante piccolo" href="${esc(s.scarica)}" download aria-label="Scarica ${esc(s.formato)}, ${peso(s.peso)}">${icona('download')}${esc(s.formato)}</a>` : ''}
      ${s.scheda ? `<a class="pulsante piccolo" href="${esc(s.scheda)}" target="_blank" rel="noopener" aria-label="Scheda di metodo, PDF">${icona('file-text')}Metodo</a>` : ''}
      ${s.analisi ? `<button class="pulsante piccolo" data-analisi="${esc(s.analisi)}">${icona('chart-line')}Grafici</button>` : ''}
      <button class="pulsante piccolo" data-inquadra="${s.id}">${icona('scan')}Inquadra</button>
      <button class="pulsante piccolo" data-cita="${s.id}">${icona('quote')}Cita</button>
    </div>`;
}

/* ---------- elenco ---------- */

/* Gli strati della stessa famiglia diventano una scheda sola, con una scelta fra le voci. */
function voci(gruppo) {
  const elenco = [];
  for (const s of catalogo.strati.filter((x) => x.gruppo === gruppo.id)) {
    const f = s.famiglia && catalogo.famiglie?.find((x) => x.id === s.famiglia);
    if (!f) elenco.push({ id: s.id, titolo: s.titolo, breve: s.breve, strati: [s] });
    else {
      const gia = elenco.find((v) => v.id === f.id);
      gia ? gia.strati.push(s) : elenco.push({ id: f.id, titolo: f.titolo, breve: f.breve, strati: [s], scelta: true });
    }
  }
  return elenco;
}

function scheda(v) {
  const primo = v.strati[0];
  return `<article class="strato" data-voce="${v.id}">
    <button class="testa" role="switch" aria-checked="false" aria-describedby="b-${v.id}">
      <img src="${cartella(primo)}/miniature/${primo.id}.webp" width="56" height="56" alt="" loading="lazy" />
      <span class="nome"><b lang="en">${esc(v.titolo)}</b><small id="b-${v.id}">${uniti(v.breve)}</small>${
        primo.barra ? `<span class="barra"><i style="width:${primo.barra * 100}%"></i></span>` : ''
      }${primo.pubblico ? '' : '<em>Solo su questo computer</em>'}</span>
      <i class="interruttore" aria-hidden="true"></i>
    </button>
    ${v.scelta ? `<div class="scelta${v.strati.length > 4 ? ' molte' : ''}" role="group" aria-label="${esc(v.titolo)}" hidden>${v.strati.map((s) => `<button data-scelta="${s.id}" aria-pressed="false">${esc(s.voce)}</button>`).join('')}</div>` : ''}
    <div class="corpo" hidden></div>
  </article>`;
}

let schede = [];

let spiegato = false;
function aggiorna({ alPosto }) {
  for (const v of schede) {
    const e = $(`[data-voce="${v.id}"]`),
      attivo = v.strati.find((s) => accesi.has(s.id)),
      corpo = $('.corpo', e);
    $('.testa', e).setAttribute('aria-checked', !!attivo);
    e.classList.toggle('attivo', !!attivo);
    if (v.scelta) {
      $('.scelta', e).hidden = !attivo;
      $$('[data-scelta]', e).forEach((b) => b.setAttribute('aria-pressed', b.dataset.scelta === attivo?.id));
      /* Il sottotitolo dice che cosa si vede con questa scelta; a scheda spenta, che cosa c'e' in tutta la famiglia. */
      $('.nome small', e).innerHTML = uniti((attivo || v).breve);
      if (attivo) $('img', e).src = `${cartella(attivo)}/miniature/${attivo.id}.webp`;
    }
    corpo.hidden = !attivo;
    if (attivo && corpo.dataset.strato !== attivo.id) corpo.innerHTML = dettagli(attivo);
    corpo.dataset.strato = attivo?.id || '';
  }
  $('#spegni').hidden = !accesi.size;
  sullaMappa();
  if (alPosto && !spiegato) avviso('Le mappe a colori si vedono una per volta.');
  spiegato ||= alPosto;
}

/* Legende che non vengono da uno strato, come la mappa della sezione Analisi. Con immagine si dice anche che cosa si vede
   al centro, quando non e' lo sfondo: il nome dello sfondo resta accanto, per quello che c'e' attorno. */
const altre = new Map();
export function altraLegenda(id, testo, immagine) {
  testo ? altre.set(id, { testo, immagine }) : altre.delete(id);
  sullaMappa();
}

/* Il contrasto si puo' cambiare anche da qui, senza cercare la scheda. */
const tira = (s) =>
  siPuo(s)
    ? `<p class="tira" data-contrasto="${s.id}"><button data-tira="zona">${icona('contrast')}Adatta alla zona</button>${s.adattata ? '<button data-tira="via">Ripristina</button>' : ''}</p>`
    : '';

/* Sulla mappa: prima che immagine c'e' sotto e da dove viene, poi gli strati accesi, dal piu' in alto. */
function sullaMappa() {
  const { id, titolo, credito, testo } = cosaSiVede(),
    foto = [...accesi].map(strato).find((s) => s.immagine),
    immagine = foto?.immagine || [...altre.values()].find((a) => a.immagine)?.immagine;
  $('#legenda').dataset.sotto = id;
  $('#sotto-nome').textContent = immagine || titolo;
  $('#sotto-credito').textContent = immagine ? `Attorno: ${titolo[0].toLowerCase()}${titolo.slice(1)}` : credito;
  $('#sotto-testo').textContent = testo;
  $('#accese').innerHTML = [...accesi]
    .map(strato)
    .filter((s) => s.legenda || s.immagine)
    .sort((a, b) => b.ordine - a.ordine)
    .map((s) =>
      s.immagine
        ? `<section><h2>${esc(s.titolo.split(',')[0])}</h2><p>${esc(s.breve)}</p></section>`
        : s.legenda.voci?.length === 1
        ? `<section>${legenda({ ...s, legenda: { voci: [[s.legenda.voci[0][0], s.titolo]] } })}</section>`
        : `<section><h2>${esc(s.titolo)}</h2>${legenda(s)}${tira(s)}</section>`,
    )
    .concat([...altre.values()].map((a) => a.testo))
    .join('');
}

/* Sul telefono lo spazio serve alla mappa: resta il titolo, il resto si apre con un tocco. */
function ripiega(si) {
  $('#righe').hidden = si;
  $('#legenda .testata').setAttribute('aria-expanded', !si);
}

/* ---------- inquadrature ---------- */

const riquadri = {};
async function riquadroDi(s) {
  if (s.inquadra === 'laguna') return catalogo.vista;
  if (s.angoli) return [s.angoli[3], s.angoli[1]];
  if (s.tipo !== 'geojson') return catalogo.vista;
  riquadri[s.id] ||= fetch(s.file)
    .then((r) => r.json())
    .then((g) => {
      const r = [
        [180, 90],
        [-180, -90],
      ];
      const allarga = (c) => {
        if (typeof c[0] === 'number') {
          r[0] = [Math.min(r[0][0], c[0]), Math.min(r[0][1], c[1])];
          r[1] = [Math.max(r[1][0], c[0]), Math.max(r[1][1], c[1])];
        } else c.forEach(allarga);
      };
      g.features.forEach((f) => (f.geometry.geometries || [f.geometry]).forEach((x) => allarga(x.coordinates)));
      /* Qualche strato arriva al mare aperto: l'inquadratura resta attorno alla laguna. */
      const [[o, s0], [e, n]] = r;
      return [
        [Math.max(o, 12.4), Math.max(s0, 37.79)],
        [Math.min(e, 12.525), Math.min(n, 37.93)],
      ];
    });
  return riquadri[s.id];
}

export function creaSchede() {
  schede = [];
  $('#strati').innerHTML = catalogo.gruppi
    .map((g) => {
      const v = voci(g);
      schede.push(...v);
      return v.length
        ? `<h2>${esc(g.titolo)}</h2>${g.testo ? `<p class="nota">${esc(g.testo)}</p>` : ''}${v.map(scheda).join('')}`
        : '';
    })
    .join('');
  $('#strati').onclick = async (e) => {
    const scelta = e.target.closest('[data-scelta]'),
      vista = e.target.closest('[data-inquadra]'),
      grafici = e.target.closest('[data-analisi]'),
      cita = e.target.closest('[data-cita]'),
      testa = e.target.closest('.testa');
    if (scelta) accendi(scelta.dataset.scelta);
    else if (cita) copia(citazione(strato(cita.dataset.cita)), 'Citazione copiata.');
    else if (grafici) {
      annuncia('tema', grafici.dataset.analisi);
      annuncia('sezione', 'analisi');
    } else if (vista) {
      const riquadro = await riquadroDi(strato(vista.dataset.inquadra));
      if (telefono.matches) alza('mezzo');
      inquadra(riquadro);
    } else if (testa) {
      const v = schede.find((x) => x.id === testa.parentElement.dataset.voce),
        attivo = v.strati.find((s) => accesi.has(s.id));
      attivo ? accendi(attivo.id, false) : accendi((v.ultimo || v.strati[0]).id);
      v.ultimo = attivo;
    }
  };
  $('#strati').oninput = (e) => {
    const id = e.target.dataset.trasparenza;
    if (id) trasparenza(strato(id), 1 - e.target.value);
  };
  /* "toggle" non risale da solo: si ascolta mentre scende. */
  $('#strati').addEventListener('toggle', (e) => (estesa = e.target.open), true);
  $('#spegni').onclick = () => soltanto([]);
  $('#legenda .testata').onclick = () => ripiega(!$('#righe').hidden);
  telefono.addEventListener('change', () => ripiega(telefono.matches));
  ripiega(telefono.matches);
  ascolta('strati', aggiorna);
  ascolta('tavolozza', () => [...accesi].forEach((id) => annuncia('colori', id)));
  ascolta('colori', (id) => {
    const scala = $(`.corpo[data-strato="${id}"] > .scala`);
    if (scala) scala.outerHTML = legenda(strato(id));
    sullaMappa();
  });
  ascolta('sfondo', sullaMappa);
}
