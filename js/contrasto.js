/* Il contrasto delle mappe a colori: si tendono sui valori della zona che si sta guardando, come in un GIS. Cambiano solo i
   colori, mai i numeri. Il sito si apre sempre con la scala fissa, l'unica con cui due zone si confrontano a occhio.

   I valori sono quelli del file che si legge toccando la mappa. Si ridisegnano su una tela, con la sagoma dell'immagine di
   partenza: cosi' rive e bordi sfumati restano gli stessi. */

import { posto } from './calcoli.js';
import { $, $$, annuncia, ascolta, avviso, icona, num } from './comuni.js';
import { sfuma } from './griglia.js';
import { campo, inInglese } from './lingua.js';
import { mappa, margini } from './mappa.js';
import { accesi, catalogo, dipingi, numeriDi, polinomio, strato } from './strati.js';

const VUOTO = -32768,
  TAGLIO = 0.02, // quota di valori scartata a ogni estremo, come fa QGIS
  POCHI = 150, // celle: con meno la distribuzione non dice niente
  BARRE = 56;
const stati = new Map(), // per ogni mappa adattata: modo, basso, alto, segui e quello che c'e' nella zona
  pronti = {};

export const siPuo = (s) => s?.tipo === 'raster' && !!s.griglia && !!s.legenda?.colori;

/* ---------- valori e disegno ---------- */

/* I numeri della mappa, la sagoma e la tela. Le celle vuote accanto a quelle piene prendono il loro valore: la sagoma le
   ritaglia, ma senza di loro la riva verrebbe trasparente a meta'. */
function prepara(s) {
  return (pronti[s.id] ||= (async () => {
    const { nx, ny } = s.griglia,
      [numeri, sagoma] = await Promise.all([numeriDi(s), immagine(s.file)]),
      pieni = numeri.slice(),
      vicini = [-1, 1, -nx, nx, -nx - 1, -nx + 1, nx - 1, nx + 1];
    let minimo = 32767,
      massimo = VUOTO;
    for (let k = 0; k < numeri.length; k++) {
      const v = numeri[k];
      if (v !== VUOTO) {
        if (v < minimo) minimo = v;
        if (v > massimo) massimo = v;
        continue;
      }
      for (const passo of vicini) {
        const w = numeri[k + passo];
        if (w !== undefined && w !== VUOTO) {
          pieni[k] = w;
          break;
        }
      }
    }
    const piccola = new OffscreenCanvas(nx, ny),
      tela = document.createElement('canvas');
    [tela.width, tela.height] = [sagoma.naturalWidth, sagoma.naturalHeight];
    return { numeri, pieni, sagoma, minimo, massimo, piccola, tela };
  })().catch((errore) => {
    delete pronti[s.id];
    throw errore;
  }));
}

const immagine = (indirizzo) =>
  new Promise((bene, male) => {
    const i = new Image();
    i.onload = () => bene(i);
    i.onerror = () => male(new Error(indirizzo));
    i.src = indirizzo;
  });

function ridisegna(s) {
  const { pieni, sagoma, minimo, massimo, piccola, tela } = stati.get(s.id).pronto,
    { nx, ny, scala } = s.griglia,
    { colori } = s.adattata,
    tavola = new Uint32Array(65536);
  for (let v = minimo; v <= massimo; v++) {
    const [r, g, b] = sfuma(colori, posto(v * scala, s.adattata)).map(Math.round);
    tavola[v & 0xffff] = (255 << 24) | (b << 16) | (g << 8) | r;
  }
  const p = piccola.getContext('2d'),
    dati = p.createImageData(nx, ny),
    punti = new Uint32Array(dati.data.buffer);
  for (let k = 0; k < punti.length; k++) punti[k] = tavola[pieni[k] & 0xffff];
  p.putImageData(dati, 0, 0);
  const g = tela.getContext('2d');
  g.globalCompositeOperation = 'copy';
  g.drawImage(piccola, 0, 0, tela.width, tela.height);
  g.globalCompositeOperation = 'destination-in';
  g.drawImage(sagoma, 0, 0);
  dipingi(s, tela);
}

/* ---------- la zona che si guarda ---------- */

/* Quante celle ha ogni valore, nella parte di mappa che i pannelli lasciano libera. */
function guarda(s, { numeri, minimo, massimo }) {
  const m = margini(),
    { clientWidth: l, clientHeight: h } = mappa.getContainer(),
    [lon0, lat0] = catalogo.centro,
    { nx, ny, col, riga } = s.griglia,
    angoli = [
      [m.left, m.top],
      [l - m.right, m.top],
      [l - m.right, h - m.bottom],
      [m.left, h - m.bottom],
    ].map((q) => {
      const { lng, lat } = mappa.unproject(q);
      return [polinomio(col, lng - lon0, lat - lat0), polinomio(riga, lng - lon0, lat - lat0)];
    }),
    fra = (v, alto) => Math.max(0, Math.min(alto, Math.round(v))),
    [xs, ys] = [0, 1].map((k) => angoli.map((a) => a[k])),
    [c0, c1] = [fra(Math.min(...xs), nx), fra(Math.max(...xs), nx)],
    [r0, r1] = [fra(Math.min(...ys), ny), fra(Math.max(...ys), ny)],
    quanti = new Uint32Array(massimo - minimo + 1);
  let totale = 0;
  for (let r = r0; r < r1; r++)
    for (let k = r * nx + c0; k < r * nx + c1; k++)
      if (numeri[k] !== VUOTO) {
        quanti[numeri[k] - minimo]++;
        totale++;
      }
  return { quanti, totale, minimo };
}

/* I valori sotto cui stanno queste quote delle celle, contando solo quelle fra i due estremi. */
function quantili({ quanti, minimo }, quote, basso = -Infinity, alto = Infinity) {
  const dentro = (k) => k + minimo >= basso && k + minimo <= alto,
    totale = quanti.reduce((t, n, k) => t + (dentro(k) ? n : 0), 0),
    esito = [];
  let somma = 0,
    k = -1;
  for (const q of quote) {
    while (k < quanti.length - 1 && (somma < q * totale || somma === 0)) {
      k++;
      if (dentro(k)) somma += quanti[k];
    }
    esito.push(k + minimo);
  }
  return esito;
}

/* ---------- la scala nuova ---------- */

const cifre = (ampiezza) => (ampiezza < 1.5 ? 2 : ampiezza < 30 ? 1 : 0);

/* Dallo stato alla legenda: lineare fra i due estremi, oppure un colore ogni tanto di celle (equalizzata). */
function scala(s) {
  const st = stati.get(s.id),
    k = s.griglia.scala,
    { colori, riferimento } = s.legenda,
    titolo = campo(s.legenda, 'titolo'),
    unita = campo(s.legenda, 'unita');
  let soglie;
  if (st.modo === 'equalizzata' && st.zona.totale) {
    const quote = colori.map((_, i) => i / (colori.length - 1));
    soglie = quantili(st.zona, quote, Math.round(st.basso / k), Math.round(st.alto / k)).map((v) => v * k);
    soglie[0] = st.basso;
    soglie[soglie.length - 1] = st.alto;
    for (let i = 1; i < soglie.length; i++) soglie[i] = Math.max(soglie[i], soglie[i - 1] + k / 100);
  }
  const valori = soglie || colori.map((_, i) => st.basso + ((st.alto - st.basso) * i) / (colori.length - 1)),
    d = cifre(st.alto - st.basso),
    tacche = [0, 0.25, 0.5, 0.75, 1].map((q) => {
      const x = q * (valori.length - 1),
        i = Math.min(valori.length - 2, Math.floor(x)),
        v = valori[i] + (valori[i + 1] - valori[i]) * (x - i);
      return [v, `${num(v, d)}${q === 1 ? ` ${unita}` : ''}`];
    }),
    titoloAdattato = inInglese()
      ? `${titolo.split(';')[0]}; colours fitted to view${riferimento ? ', white is no longer the lagoon median' : ''}`
      : `${titolo.split(';')[0]}; colori adattati alla zona${riferimento ? ', il bianco non è più la mediana della laguna' : ''}`;
  s.adattata = {
    ...s.legenda,
    titolo: titoloAdattato,
    titolo_en: titoloAdattato,
    unita,
    unita_en: unita,
    intervallo: [valori[0], valori.at(-1)],
    soglie,
    tacche,
    tacche_en: tacche,
  };
}

let atteso = null;
function applica(s) {
  scala(s);
  annuncia('colori', s.id);
  rinfresca(s);
  /* Trascinando arrivano molte richieste: si disegna una volta per fotogramma. */
  atteso ||= requestAnimationFrame(() => {
    atteso = null;
    if (stati.has(s.id)) ridisegna(s);
  });
}

/* Tende i colori sulla zona. Con `come` si parte da estremi gia' scelti, per esempio da un indirizzo condiviso. */
export async function adatta(id, come = {}) {
  const s = strato(id);
  if (!siPuo(s)) return;
  try {
    const pronto = await prepara(s),
      zona = guarda(s, pronto),
      prima = stati.get(s.id);
    if (zona.totale < POCHI && come.basso === undefined) {
      if (!come.zitto)
        avviso(
          inInglese()
            ? 'Too few values in view here: pan or zoom out slightly.'
            : 'Qui la mappa ha troppo pochi valori: spostati o allontanati un poco.',
        );
      return;
    }
    const st = { modo: 'lineare', segui: false, ...prima, ...come, pronto, zona },
      passo = s.griglia.scala;
    if (come.basso === undefined) {
      const [basso, alto] = quantili(zona, [TAGLIO, 1 - TAGLIO]),
        largo = Math.max(0, 6 - (alto - basso)) / 2; // una zona tutta uguale: si allarga un poco, per non colorare il nulla
      [st.basso, st.alto] = [(basso - largo) * passo, (alto + largo) * passo];
    }
    const [da, a] = zona.totale ? quantili(zona, [0.001, 0.999]).map((v) => v * passo) : [st.basso, st.alto];
    [st.da, st.a] = [Math.min(da, st.basso), Math.max(a, st.alto)];
    stati.set(s.id, st);
    applica(s);
  } catch (errore) {
    console.error(errore);
    avviso(
      inInglese()
        ? 'Could not read the values for this map. Try again shortly.'
        : 'Non riesco a leggere i valori di questa mappa. Riprova fra poco.',
    );
  }
}

export function ripristina(id) {
  const s = strato(id);
  if (!stati.delete(s.id)) return;
  delete s.adattata;
  dipingi(s, null);
  annuncia('colori', s.id);
  rinfresca(s);
}

export const azzera = () => [...stati.keys()].forEach(ripristina);

/* Per l'indirizzo condiviso. */
export function statoColori() {
  const id = [...accesi].find((x) => stati.has(x)),
    st = stati.get(id);
  return st && `${st.modo === 'lineare' ? 'lin' : 'eq'},${st.basso.toFixed(2)},${st.alto.toFixed(2)}`;
}
export function leggiColori(testo) {
  const [modo, ...estremi] = (testo || '').split(','),
    [basso, alto] = estremi.map(Number);
  if (!['lin', 'eq'].includes(modo) || !(alto > basso)) return;
  const id = [...accesi].find((x) => siPuo(strato(x)));
  if (id) adatta(id, { modo: modo === 'lin' ? 'lineare' : 'equalizzata', basso, alto });
}

/* ---------- i comandi nella scheda ---------- */

export const comandi = (s) => (siPuo(s) ? `<div class="contrasto" data-contrasto="${s.id}">${dentro(s)}</div>` : '');

function dentro(s) {
  const st = stati.get(s.id),
    en = inInglese();
  if (!st)
    return `<button class="pulsante piccolo" data-tira="zona">${icona('contrast')}${en ? 'Fit colours to view' : 'Adatta i colori alla zona'}</button>`;
  const scegli = (modo, testo) =>
    `<button data-tira="${modo}" aria-pressed="${st.modo === modo}">${testo}</button>`,
    unita = campo(s.legenda, 'unita');
  return `<h3>${en ? 'Contrast' : 'Contrasto'}</h3>
    <div class="istogramma">
      <svg viewBox="0 0 ${BARRE} 40" preserveAspectRatio="none" role="img" aria-label="${en ? 'Cell count per value in the current view' : 'Quante celle ha ogni valore, nella zona inquadrata'}"></svg>
      <input type="range" data-estremo="basso" aria-label="${en ? 'First colour value' : 'Valore del primo colore'}" />
      <input type="range" data-estremo="alto" aria-label="${en ? 'Last colour value' : 'Valore dell’ultimo colore'}" />
    </div>
    <div class="estremi">
      <label>${en ? 'From' : 'Da'} <input type="text" inputmode="decimal" data-numero="basso" /></label>
      <label>${en ? 'to' : 'a'} <input type="text" inputmode="decimal" data-numero="alto" /> ${unita}</label>
    </div>
    <div class="scelta" role="group" aria-label="${en ? 'Colour distribution' : 'Come distribuire i colori'}">${scegli('lineare', en ? 'Linear' : 'Lineare')}${scegli('equalizzata', en ? 'Equalised' : 'Equalizzata')}</div>
    <label class="spunta"><input type="checkbox" data-segui ${st.segui ? 'checked' : ''} /> ${en ? 'Follow map while panning' : 'Segui la mappa mentre mi sposto'}</label>
    <div class="azioni">
      <button class="pulsante piccolo" data-tira="zona">${icona('contrast')}${en ? 'Refit' : 'Riadatta'}</button>
      <button class="pulsante piccolo" data-tira="via">${icona('x')}${en ? 'Reset' : 'Ripristina'}</button>
    </div>`;
}

const blocco = (s) => $(`#strati [data-contrasto="${s.id}"]`);

/* Aggiorna i comandi senza rifarli: rifacendoli si perderebbe il cursore che si sta trascinando. */
function rinfresca(s, forza = false) {
  const b = blocco(s),
    st = stati.get(s.id);
  if (!b) return;
  if (forza || !st || !$('.istogramma', b)) b.innerHTML = dentro(s);
  if (!st) return;
  $$('[data-tira][aria-pressed]', b).forEach((x) => x.setAttribute('aria-pressed', x.dataset.tira === st.modo));
  $('[data-segui]', b).checked = st.segui;
  const d = cifre(st.a - st.da),
    unita = campo(s.legenda, 'unita');
  for (const x of $$('[data-estremo]', b)) {
    [x.min, x.max, x.step] = [st.da, st.a, 'any'];
    if (x !== document.activeElement || Math.abs(x.value - st[x.dataset.estremo]) > 1e-6) x.value = st[x.dataset.estremo];
    x.setAttribute('aria-valuetext', `${num(st[x.dataset.estremo], d)} ${unita}`);
  }
  for (const x of $$('[data-numero]', b))
    if (x !== document.activeElement) x.value = num(st[x.dataset.numero], Math.max(1, d));
  const { quanti, minimo } = st.zona,
    k = s.griglia.scala,
    alte = new Array(BARRE).fill(0);
  quanti.forEach((n, i) => {
    const x = (((i + minimo) * k - st.da) / (st.a - st.da)) * BARRE;
    if (n && x >= 0 && x <= BARRE) alte[Math.min(BARRE - 1, Math.floor(x))] += n;
  });
  const cima = Math.max(...alte, 1);
  $('.istogramma svg', b).innerHTML = alte
    .map((n, i) => {
      const v = st.da + ((i + 0.5) / BARRE) * (st.a - st.da),
        colore = sfuma(s.adattata.colori, posto(v, s.adattata)).map(Math.round),
        h = n ? Math.max(1, Math.sqrt(n / cima) * 40) : 0;
      return `<rect x="${i}" y="${40 - h}" width="1.04" height="${h}" fill="rgb(${colore})" opacity="${v < st.basso || v > st.alto ? 0.35 : 1}" />`;
    })
    .join('');
}

function sposta(s, quale, valore) {
  const st = stati.get(s.id),
    minimo = s.griglia.scala * 4;
  if (!st || !Number.isFinite(valore)) return rinfresca(s);
  st[quale] = quale === 'basso' ? Math.min(valore, st.alto - minimo) : Math.max(valore, st.basso + minimo);
  st.segui = false; // chi sceglie gli estremi a mano non vuole vederseli cambiare
  [st.da, st.a] = [Math.min(st.da, st.basso), Math.max(st.a, st.alto)];
  applica(s);
}

function ascoltaComandi(radice) {
  const quale = (e) => strato(e.target.closest('[data-contrasto]')?.dataset.contrasto);
  radice.addEventListener('click', (e) => {
    const b = e.target.closest('[data-tira]'),
      s = b && quale(e);
    if (!s) return;
    const che = b.dataset.tira;
    if (che === 'zona') adatta(s.id);
    else if (che === 'via') ripristina(s.id);
    else {
      stati.get(s.id).modo = che;
      applica(s);
    }
  });
  radice.addEventListener('input', (e) => {
    if (e.target.dataset.estremo) sposta(quale(e), e.target.dataset.estremo, +e.target.value);
  });
  radice.addEventListener('change', (e) => {
    if (e.target.dataset.numero)
      sposta(quale(e), e.target.dataset.numero, parseFloat(e.target.value.replace(/\s/g, '').replace('−', '-').replace(',', '.')));
    if (e.target.dataset.segui !== undefined) {
      const s = quale(e);
      stati.get(s.id).segui = e.target.checked;
      if (e.target.checked) adatta(s.id);
    }
  });
}

export function avviaContrasto() {
  ascoltaComandi($('#strati'));
  ascoltaComandi($('#accese'));
  /* Riaccendendo una mappa adattata, o cambiando scheda, i comandi tornano come si erano lasciati. */
  ascolta('tavolozza', () => [...stati.keys()].map(strato).forEach(applica));
  ascolta('strati', () => [...accesi].map(strato).filter((s) => stati.has(s.id)).forEach((s) => rinfresca(s)));
  ascolta('lingua', () => {
    for (const id of stati.keys()) {
      const s = strato(id);
      if (!s) continue;
      scala(s);
      annuncia('colori', s.id);
      rinfresca(s, true);
    }
  });
  mappa.on('moveend', () => {
    for (const id of accesi) if (stati.get(id)?.segui) adatta(id, { zitto: true });
  });
}
