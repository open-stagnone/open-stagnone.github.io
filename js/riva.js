/* La riva dal satellite, estate per estate dal 1984, in due posti: Punta d'Alga, qui, e la costa esterna, in costa.js. Scorrendo
   gli anni la mappa mostra l'immagine di quell'estate; a Punta d'Alga anche la scia delle rive precedenti. */

import { $, $$, ascolta, avviso, annuncia, calmo, esc, icona, leggi, num } from './comuni.js';
import { campo, inInglese } from './lingua.js';
import * as costa from './costa.js';
import { creaFilm, leggiFoglio } from './film.js';
import { rivaNelTempo } from './grafici.js';
import { aggiornaFonte, inquadra, mappa } from './mappa.js';
import { sezione } from './pannello.js';
import { altraLegenda, legenda } from './schede.js';
import { primoNome, strato } from './strati.js';

const LIVELLI = ['riva-estate', 'riva-scia', 'riva-bordo', 'riva-scelta'];
const PASSO = calmo ? 900 : 420; // millesimi di secondo per ogni estate, quando scorrono da sole

let dati, // estati, controlli e posto delle immagini
  estati, // le stesse, per anno
  foglio, // tutte le immagini, una accanto all'altra
  film, // la funzione che ne mostra una sulla mappa
  posto = 'punta', // oppure "costa"
  anno = null,
  attiva = false,
  orologio = null; // quando gli anni scorrono da soli

export const statoRiva = () => ({ estate: anno, ...(posto === 'costa' && { riva: 'costa', ...costa.statoCosta() }) });

async function carica() {
  if (dati) return;
  const d = await leggi('dati/riva/riva.json');
  estati = d.estati.map(([a, satelliti, immagini, spostamento, larghezza]) => ({
    anno: a,
    satelliti,
    immagini,
    spostamento,
    larghezza,
  }));
  foglio = await leggiFoglio(d.fotogrammi);
  dati = d;
}

const quella = (a) => estati.find((e) => e.anno === a);
const anni = () => (posto === 'costa' ? costa.estatiCosta() : estati.map((e) => e.anno));

/* ---------- la mappa ---------- */

function creaLivelli() {
  if (mappa.getSource('riva-estate')) return;
  const { stile, file } = strato('punta'),
    credito = esc(campo(strato('punta'), 'credito')),
    sotto = primoNome(),
    colore = ['interpolate', ['linear'], ['get', 'anno'], ...stile.gradi.flat()],
    tondo = { 'line-join': 'round', 'line-cap': 'round' };
  film = creaFilm('riva-estate', dati.fotogrammi, foglio, sotto);
  mappa.addSource('riva', { type: 'geojson', data: file, attribution: credito });
  for (const [id, larga, tinta, opaca] of [
    ['riva-scia', 1.3, colore, 0.75],
    ['riva-bordo', 5.5, '#06202a', 0.75],
    ['riva-scelta', 2.8, '#ffffff', 1],
  ])
    mappa.addLayer(
      {
        id,
        type: 'line',
        source: 'riva',
        layout: tondo,
        filter: ['==', ['get', 'anno'], 0],
        paint: {
          'line-color': tinta,
          'line-opacity': opaca,
          'line-width': ['interpolate', ['linear'], ['zoom'], 12, larga * 0.6, 15, larga, 18, larga * 1.6],
        },
      },
      sotto,
    );
}

const vedi = (si) =>
  LIVELLI.forEach((id) => mappa.getLayer(id) && mappa.setLayoutProperty(id, 'visibility', si ? 'visible' : 'none'));

/* ---------- numeri e grafico ---------- */

const metri = (v) => `${num(Math.abs(v))} m`;

function racconta(e) {
  const en = inInglese(),
    { fasi, passi, controlli, interrotta, bocca_nord_m: nord } = dati,
    fini = controlli.due_metri,
    voce = (che, valore, nota) => `<div><dt>${che}</dt><dd>${valore}<small>${nota}</small></dd></div>`,
    ultima = estati.at(-1),
    larga = estati.reduce((m, x) => ((x.larghezza ?? 0) > m.larghezza ? x : m)),
    prima = estati.findLast((x) => x.anno < interrotta[0]),
    [prima_, poi] = passi.map((p) => p.velocita),
    libere = controlli.foto.filter((f) => !f.taratura), // quelle che non hanno deciso le soglie
    sat = en ? e.satelliti.replace(' e ', ' and ') : e.satelliti;
  altraLegenda(
    'analisi',
    `<section><h2>${en ? 'Shoreline each summer' : 'La riva di ogni estate'}</h2>${legenda({ legenda: strato('punta').legenda })}<p class="nota">${
      en
        ? `In white: the shoreline of summer ${e.anno}.`
        : `In bianco la riva dell'estate ${e.anno}.`
    }</p></section>`,
    `${en ? 'Summer' : 'Estate'} ${e.anno}, ${sat}`,
  );
  $('#r-scena').textContent = en
    ? `${e.immagini} ${sat} images, between June and September. ` +
      (e.spostamento === null
        ? 'The northern half of the spit does not emerge.'
        : e.anno === estati[0].anno
          ? `Dry sand ${metri(e.larghezza)} wide. Shifts are measured from here.`
          : `The shoreline is ${metri(e.spostamento)} ${
              e.spostamento >= 0 ? 'further seaward' : 'towards the lagoon'
            } than in ${estati[0].anno}; dry sand is ${metri(e.larghezza)} wide.`)
    : `${e.immagini} immagini di ${e.satelliti}, fra giugno e settembre. ` +
      (e.spostamento === null
        ? 'La metà nord della lingua non emerge.'
        : e.anno === estati[0].anno
          ? `Sabbia asciutta larga ${metri(e.larghezza)}. Da qui si contano gli spostamenti.`
          : `La riva è ${metri(e.spostamento)} più ${
              e.spostamento >= 0 ? 'al largo' : 'verso la laguna'
            } che nel ${estati[0].anno}; la sabbia asciutta è larga ${metri(e.larghezza)}.`);
  $('#r-numeri').innerHTML =
    voce(
      en ? 'Speed' : 'Velocità',
      en
        ? `${num(prima_[0], 1)} metres per year, then ${num(poi[0], 1)}`
        : `${num(prima_[0], 1)} metri all'anno, poi ${num(poi[0], 1)}`,
      en
        ? `From ${passi[0].da} to ${passi[0].a}: between ${num(prima_[1], 1)} and ${num(prima_[2], 1)}; later between ${num(poi[1], 1)} and ${num(poi[2], 1)} (95% intervals). Between ${fasi.prima.da} and ${fasi.prima.a} it was ${num(fasi.prima.velocita[0], 1)}.`
        : `Dal ${passi[0].da} al ${passi[0].a} fra ${num(prima_[1], 1)} e ${num(prima_[2], 1)}, dopo fra ${num(poi[1], 1)} e ${num(poi[2], 1)} (intervalli al 95%). Fra ${fasi.prima.da} e ${fasi.prima.a} erano ${num(fasi.prima.velocita[0], 1)}.`,
    ) +
    voce(
      en ? `From ${interrotta[0]} to ${interrotta[1]}` : `Dal ${interrotta[0]} al ${interrotta[1]}`,
      en ? 'Broken' : 'Interrotta',
      en
        ? `The northern half was underwater. Confirmed by the 1997 and 1999 aerial photos. In ${interrotta[1] + 1} it reappeared, closer to the lagoon.`
        : `La metà nord era sott'acqua. Lo confermano le foto aeree del 1997 e del 1999. Nel ${interrotta[1] + 1} è ricomparsa, più vicina alla laguna.`,
    ) +
    voce(
      en ? 'Width' : 'Larghezza',
      en ? `From ${metri(larga.larghezza)} to ${num(ultima.larghezza)}` : `Da ${metri(larga.larghezza)} a ${num(ultima.larghezza)}`,
      en
        ? `Between ${larga.anno} and ${ultima.anno}, dry sand only. In ${prima.anno}, the last summer before the breach, it was ${metri(prima.larghezza)}. The lagoon side wets and dries: within a month width can change by 40 metres.`
        : `Fra ${larga.anno} e ${ultima.anno}, solo la sabbia asciutta. Nel ${prima.anno}, l'ultima estate prima dell'interruzione, era ${metri(prima.larghezza)}. Il lato verso la laguna si bagna e si asciuga: in un mese la larghezza può cambiare di 40 metri.`,
    ) +
    voce(
      en ? 'Check' : 'Controllo',
      en ? `${num(fini.tipica)} metres typical difference` : `${num(fini.tipica)} metri di differenza tipica`,
      en
        ? `From ${num(fini.date)} satellite images at 2-metre detail, between ${fini.dal} and ${fini.al}, measured separately; the maximum, ${num(fini.massima)}, was in ${fini.massima_anno}, when the spit had just re-emerged. From shorelines hand-drawn on the ${libere.map((f) => f.anno).join(' and ')} aerial photos, the difference is ${libere.map((f) => num(f.differenza_m)).join(' and ')} metres.`
        : `Da ${num(fini.date)} immagini satellitari con dettagli di 2 metri, fra il ${fini.dal} e il ${fini.al}, misurate a parte; la massima, ${num(fini.massima)}, è del ${fini.massima_anno}, quando la lingua era appena riemersa. Dalle rive tracciate a mano sulle foto aeree del ${libere.map((f) => f.anno).join(' e del ')} la differenza è di ${libere.map((f) => num(f.differenza_m)).join(' e ')} metri.`,
    ) +
    voce(
      'Bocca Nord',
      en
        ? `Stable, about ${num(Math.round(nord[0] / 10) * 10)} metres`
        : `Ferma, circa ${num(Math.round(nord[0] / 10) * 10)} metri`,
      en
        ? `Its width, measured the same way, stays between ${num(nord[1])} and ${num(nord[2])} metres across all summers.`
        : `La sua larghezza, misurata allo stesso modo, resta fra ${num(nord[1])} e ${num(nord[2])} metri in tutte le estati.`,
    );
}

function cursore() {
  const [primo, ultimo] = [anni()[0], anni().at(-1)];
  $('#r-estate').textContent = anno;
  $('#r-anno').min = primo;
  $('#r-anno').max = ultimo;
  $('#r-anno').value = anno;
  $('#r-anno').style.setProperty('--fatto', (anno - primo) / (ultimo - primo));
  $('#r-anno').setAttribute('aria-valuetext', `${inInglese() ? 'Summer' : 'Estate'} ${anno}`);
}

const daGrafico = (a) => {
  ferma();
  scegli(a);
};

function disegna() {
  if (!attiva || !pronto) return;
  cursore();
  if (posto === 'costa') return costa.disegnaCosta(anno, daGrafico);
  const en = inInglese(),
    ultima = estati.at(-1);
  racconta(quella(anno));
  rivaNelTempo(
    $('#r-grafico'),
    {
      estati,
      foto: dati.controlli.foto,
      fini: dati.controlli.due_metri.punti,
      interrotta: dati.interrotta,
      anno,
      etichetta: esc(
        en
          ? `Shift of Punta d'Alga towards the open sea, from ${estati[0].anno} to ${ultima.anno}. In ${ultima.anno}: ${ultima.spostamento} metres relative to ${estati[0].anno}. Broken from ${dati.interrotta.join(' to ')}.`
          : `Spostamento di Punta d'Alga verso il mare aperto, dal ${estati[0].anno} al ${ultima.anno}. Nel ${ultima.anno}: ${ultima.spostamento} metri rispetto al ${estati[0].anno}. Interrotta dal ${dati.interrotta.join(' al ')}.`,
      ),
    },
    daGrafico,
  );
}

function scegli(a) {
  if (!pronto) return;
  anno = a;
  if (posto === 'costa') costa.mostraEstate(a);
  else {
    film(estati.indexOf(quella(a)));
    mappa.setFilter('riva-scia', ['<', ['get', 'anno'], a]);
    for (const id of ['riva-bordo', 'riva-scelta']) mappa.setFilter(id, ['==', ['get', 'anno'], a]);
  }
  disegna();
  if (!orologio) annuncia('stato');
}

/* ---------- gli anni che scorrono ---------- */

function pulsante() {
  const en = inInglese();
  $('#r-gioca').innerHTML = icona(orologio ? 'pause' : 'play');
  $('#r-gioca').ariaLabel = orologio
    ? en
      ? 'Stop years'
      : 'Ferma gli anni'
    : en
      ? 'Play through years'
      : 'Fai scorrere gli anni';
}

function ferma() {
  if (!orologio) return;
  clearInterval(orologio);
  orologio = null;
  pulsante();
  annuncia('stato');
}

function gioca() {
  if (!pronto) return;
  if (orologio) return ferma();
  const tutti = anni(),
    ultimo = tutti.at(-1);
  if (anno === ultimo) scegli(tutti[0]);
  orologio = setInterval(() => {
    if (anno >= ultimo) return ferma();
    scegli(tutti[tutti.indexOf(anno) + 1]);
  }, PASSO);
  pulsante();
}

/* ---------- entrare e uscire ---------- */

/* Un tocco sulla mappa sceglie l'estate della riva piu' vicina sotto il dito; sulla costa esterna sceglie il punto. */
export function toccoRiva(dove) {
  if (posto === 'costa') return pronto && vaiAlPunto(costa.puntoToccato(dove), false);
  const { x, y } = mappa.project(dove),
    trovate = mappa.queryRenderedFeatures(
      [
        [x - 6, y - 6],
        [x + 6, y + 6],
      ],
      { layers: ['riva-scia'] },
    );
  if (!trovate.length)
    return avviso(
      inInglese()
        ? 'Tap a shoreline to view its summer, or scrub through the years.'
        : 'Tocca una riva per vedere la sua estate, o scorri gli anni.',
    );
  ferma();
  scegli(trovate.at(-1).properties.anno);
}

function vaiAlPunto(taglio, sposta) {
  if (taglio === null || !costa.scegliPunto(taglio)) return;
  disegna();
  if (sposta) costa.guardaCosta();
  annuncia('stato');
}

let pronto = false; // i dati del posto scelto sono arrivati

/* Il cursore degli anni e il pulsante nascono fermi, in index.html: si accendono quando arrivano i dati. */
function pronti(si, testo) {
  pronto = si;
  $('#r-anno').disabled = $('#r-gioca').disabled = !si;
  if (!si) $('#r-scena').textContent = testo;
}

function insiemePunta() {
  if (!dati) return;
  const { fasi, passi } = dati,
    [prima, poi] = passi.map((p) => p.velocita[0]);
  $('#r-insieme').innerHTML = inInglese()
    ? `<p><b>${metri(fasi.ora.metri)}</b><span>towards the open sea between ${fasi.ora.da} and ${fasi.ora.a}. Since about ${passi[1].da} it moves ${
        poi < prima ? 'slower' : 'faster'
      }: ${num(poi, 1)} m per year instead of ${num(prima, 1)}</span></p>`
    : `<p><b>${metri(fasi.ora.metri)}</b><span>verso il mare aperto fra il ${fasi.ora.da} e il ${fasi.ora.a}. Dal ${passi[1].da} circa va più ${
        poi < prima ? 'piano' : 'in fretta'
      }: ${num(poi, 1)} all'anno invece di ${num(prima, 1)}</span></p>`;
}

export async function entraRiva(sposta) {
  attiva = true;
  const qui = posto;
  $$('#r-dove button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.riva === posto));
  $$('#a-riva [data-posto]').forEach((e) => (e.hidden = e.dataset.posto !== posto));
  try {
    await (posto === 'costa' ? costa.caricaCosta() : carica());
  } catch (errore) {
    console.error(errore);
    if (qui !== posto) return;
    pronti(
      false,
      inInglese()
        ? 'Summers could not be loaded: reload the page.'
        : 'Le estati non sono arrivate: ricarica la pagina.',
    );
    return avviso(inInglese() ? 'Shorelines are not available.' : 'Le rive non sono disponibili.');
  }
  if (qui !== posto) return; // nel frattempo e' stato scelto l'altro
  pronti(true);
  if (!attiva || sezione !== 'analisi') return;
  if (!anni().includes(anno)) anno = anni().at(-1);
  pulsante();
  if (posto === 'costa') {
    costa.preparaCosta();
    costa.creaCosta();
    costa.vediCosta(true);
    if (sposta) costa.guardaCosta(false);
    return scegli(anno);
  }
  insiemePunta();
  creaLivelli();
  vedi(true);
  if (sposta) inquadra([dati.fotogrammi.angoli[3], dati.fotogrammi.angoli[1]]);
  scegli(anno);
}

/* Da un posto all'altro: gli anni si fermano e l'altro sparisce dalla mappa. */
function passaA(nuovo) {
  if (nuovo === posto) return;
  ferma();
  vedi(false);
  costa.vediCosta(false);
  pronti(false, inInglese() ? 'Summers are loading…' : 'Le estati stanno arrivando…');
  posto = nuovo;
  entraRiva(true);
  annuncia('stato');
}

/* Chi manda qui da un percorso dice quale dei due posti aprire. */
export const mostraRiva = (quale) => (posto = quale === 'costa' ? 'costa' : 'punta');

export function esciRiva() {
  ferma();
  attiva = false;
  vedi(false);
  costa.vediCosta(false);
  altraLegenda('analisi', '');
}

export function avviaRiva(q) {
  if (q?.estate) anno = +q.estate;
  mostraRiva(q?.riva);
  costa.ricordaTaglio(q?.taglio);
  $('#r-dove').onclick = (e) => {
    const b = e.target.closest('button');
    if (b) passaA(b.dataset.riva);
  };
  $('#c-dove').onclick = (e) => {
    const b = e.target.closest('button');
    if (b) vaiAlPunto(b.dataset.taglio, true);
  };
  $('#r-gioca').onclick = gioca;
  $('#r-anno').oninput = (e) => {
    ferma();
    scegli(+e.target.value);
  };
  ascolta('lingua', () => {
    aggiornaFonte('riva', esc(campo(strato('punta'), 'credito')));
    costa.aggiornaFonteCosta();
    if (!attiva || !pronto) return;
    pulsante();
    if (posto === 'costa') costa.preparaCosta();
    else insiemePunta();
    disegna();
  });
  for (const id of ['#r-grafico', '#c-grafico']) {
    let larga = 0;
    new ResizeObserver(([{ contentRect }]) => {
      const nuova = Math.round(contentRect.width);
      if (nuova && nuova !== larga) requestAnimationFrame(disegna);
      larga = nuova;
    }).observe($(id));
  }
}
