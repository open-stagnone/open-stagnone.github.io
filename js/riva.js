/* La riva a Punta d'Alga, estate per estate dal 1984. Scorrendo gli anni la mappa mostra l'immagine di quell'estate e la scia
   delle rive precedenti. Le immagini stanno tutte in un file solo e si disegnano su una tela posata sulla mappa. */

import { $, avviso, annuncia, calmo, esc, icona, leggi, num } from './comuni.js';
import { rivaNelTempo } from './grafici.js';
import { inquadra, mappa } from './mappa.js';
import { sezione } from './pannello.js';
import { altraLegenda, legenda } from './schede.js';
import { primoNome, strato } from './strati.js';

const LIVELLI = ['riva-estate', 'riva-scia', 'riva-bordo', 'riva-scelta'];
const BORDO = 26; // punti da 10 metri: sul bordo l'immagine si scioglie nello sfondo
const PASSO = calmo ? 900 : 420; // millesimi di secondo per ogni estate, quando scorrono da sole
const FUSIONE = 240; // passaggio da un'immagine alla successiva

let dati, // estati, controlli e posto delle immagini
  estati, // le stesse, per anno
  foglio, // tutte le immagini, una accanto all'altra
  tela, // quella che si vede sulla mappa
  maschera,
  anno = null,
  attiva = false,
  orologio = null, // quando gli anni scorrono da soli
  disegno = 0;

export const statoRiva = () => ({ estate: anno });

async function carica() {
  if (dati) return;
  const d = await leggi('dati/riva/riva.json');
  estati = d.estati.map(([a, satelliti, immagini, spostamento, larghezza], i) => ({
    anno: a,
    satelliti,
    immagini,
    spostamento,
    larghezza,
    posto: [(i % d.fotogrammi.colonne) * d.fotogrammi.largo, Math.floor(i / d.fotogrammi.colonne) * d.fotogrammi.alto],
  }));
  foglio = new Image();
  foglio.src = d.fotogrammi.file;
  await foglio.decode();
  dati = d;
}

const quella = (a) => estati.find((e) => e.anno === a);

/* ---------- la mappa ---------- */

/* Una cornice trasparente verso l'esterno: toglie il taglio netto fra l'immagine dell'estate e lo sfondo. */
function creaTela() {
  const { largo, alto } = dati.fotogrammi,
    nuova = () => Object.assign(document.createElement('canvas'), { width: largo, height: alto });
  tela = nuova();
  maschera = nuova();
  const c = maschera.getContext('2d'),
    dati_ = c.createImageData(largo, alto);
  for (let y = 0; y < alto; y++)
    for (let x = 0; x < largo; x++) {
      const t = Math.min(1, Math.min(x, y, largo - 1 - x, alto - 1 - y) / BORDO);
      dati_.data[(y * largo + x) * 4 + 3] = 255 * t * t * (3 - 2 * t);
    }
  c.putImageData(dati_, 0, 0);
}

function posa(da, a, quanto) {
  const { largo, alto } = dati.fotogrammi,
    c = tela.getContext('2d'),
    metti = (e, opaca) => {
      c.globalAlpha = opaca;
      c.drawImage(foglio, ...e.posto, largo, alto, 0, 0, largo, alto);
    };
  c.globalCompositeOperation = 'source-over';
  metti(da, 1);
  if (quanto > 0) metti(a, quanto);
  c.globalAlpha = 1;
  c.globalCompositeOperation = 'destination-in';
  c.drawImage(maschera, 0, 0);
  const sorgente = mappa.getSource('riva-estate');
  sorgente?.play();
  sorgente?.pause();
}

let mostrata = null;
function mostra(a) {
  const nuova = quella(a),
    vecchia = mostrata || nuova,
    mio = ++disegno,
    inizio = performance.now();
  mostrata = nuova;
  const avanti = (ora) => {
    if (mio !== disegno) return;
    const t = calmo || vecchia === nuova ? 1 : Math.min(1, (ora - inizio) / FUSIONE);
    posa(vecchia, nuova, t);
    if (t < 1) requestAnimationFrame(avanti);
  };
  requestAnimationFrame(avanti);
}

function creaLivelli() {
  if (mappa.getSource('riva-estate')) return;
  const { stile, file, credito } = strato('punta'),
    sotto = primoNome(),
    colore = ['interpolate', ['linear'], ['get', 'anno'], ...stile.gradi.flat()],
    tondo = { 'line-join': 'round', 'line-cap': 'round' };
  creaTela();
  mappa.addSource('riva-estate', {
    type: 'canvas',
    canvas: tela,
    coordinates: dati.fotogrammi.angoli,
    animate: false,
  });
  mappa.addSource('riva', { type: 'geojson', data: file, attribution: credito });
  mappa.addLayer(
    {
      id: 'riva-estate',
      type: 'raster',
      source: 'riva-estate',
      paint: { 'raster-fade-duration': 0, 'raster-resampling': 'linear' },
    },
    sotto,
  );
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
  const { fasi, passi, controlli, interrotta, bocca_nord_m: nord } = dati,
    fini = controlli.due_metri,
    voce = (che, valore, nota) => `<div><dt>${che}</dt><dd>${valore}<small>${nota}</small></dd></div>`,
    ultima = estati.at(-1),
    larga = estati.reduce((m, x) => ((x.larghezza ?? 0) > m.larghezza ? x : m)),
    prima = estati.findLast((x) => x.anno < interrotta[0]),
    [prima_, poi] = passi.map((p) => p.velocita),
    libere = controlli.foto.filter((f) => !f.taratura); // quelle che non hanno deciso le soglie
  $('#r-estate').textContent = e.anno;
  altraLegenda(
    'analisi',
    `<section><h2>La riva di ogni estate</h2>${legenda({ legenda: strato('punta').legenda })}<p class="nota">In bianco la riva dell'estate ${e.anno}.</p></section>`,
    `Estate ${e.anno}, ${e.satelliti}`,
  );
  $('#r-scena').textContent =
    `${e.immagini} immagini di ${e.satelliti}, fra giugno e settembre. ` +
    (e.spostamento === null
      ? 'La metà nord della lingua non emerge.'
      : e.anno === estati[0].anno
        ? `Sabbia asciutta larga ${metri(e.larghezza)}. Da qui si contano gli spostamenti.`
        : `La riva è ${metri(e.spostamento)} più ${e.spostamento >= 0 ? 'al largo' : 'verso la laguna'} che nel ${estati[0].anno}; la sabbia asciutta è larga ${metri(e.larghezza)}.`);
  $('#r-numeri').innerHTML =
    voce(
      'Velocità',
      `${num(prima_[0], 1)} metri all'anno, poi ${num(poi[0], 1)}`,
      `Dal ${passi[0].da} al ${passi[0].a} fra ${num(prima_[1], 1)} e ${num(prima_[2], 1)}, dopo fra ${num(poi[1], 1)} e ${num(poi[2], 1)} (intervalli al 95%). Fra ${fasi.prima.da} e ${fasi.prima.a} erano ${num(fasi.prima.velocita[0], 1)}.`,
    ) +
    voce(
      `Dal ${interrotta[0]} al ${interrotta[1]}`,
      'Interrotta',
      `La metà nord era sott'acqua. Lo confermano le foto aeree del 1997 e del 1999. Nel ${interrotta[1] + 1} è ricomparsa, più vicina alla laguna.`,
    ) +
    voce(
      'Larghezza',
      `Da ${metri(larga.larghezza)} a ${num(ultima.larghezza)}`,
      `Fra ${larga.anno} e ${ultima.anno}, solo la sabbia asciutta. Nel ${prima.anno}, l'ultima estate prima dell'interruzione, era ${metri(prima.larghezza)}. Il lato verso la laguna si bagna e si asciuga: in un mese la larghezza può cambiare di 40 metri.`,
    ) +
    voce(
      'Controllo',
      `${num(fini.tipica)} metri di differenza tipica`,
      `Da ${num(fini.date)} immagini satellitari con dettagli di 2 metri, fra il ${fini.dal} e il ${fini.al}, misurate a parte; la massima, ${num(fini.massima)}, è del ${fini.massima_anno}, quando la lingua era appena riemersa. Dalle rive tracciate a mano sulle foto aeree del ${libere.map((f) => f.anno).join(' e del ')} la differenza è di ${libere.map((f) => num(f.differenza_m)).join(' e ')} metri.`,
    ) +
    voce(
      'Bocca Nord',
      `Ferma, circa ${num(Math.round(nord[0] / 10) * 10)} metri`,
      `La sua larghezza, misurata allo stesso modo, resta fra ${num(nord[1])} e ${num(nord[2])} metri in tutte le estati.`,
    );
}

function disegna() {
  if (!dati || !attiva) return;
  const e = quella(anno),
    ultima = estati.at(-1);
  $('#r-anno').value = anno;
  $('#r-anno').style.setProperty('--fatto', (anno - estati[0].anno) / (ultima.anno - estati[0].anno));
  $('#r-anno').setAttribute('aria-valuetext', `Estate ${anno}`);
  racconta(e);
  rivaNelTempo(
    $('#r-grafico'),
    {
      estati,
      foto: dati.controlli.foto,
      fini: dati.controlli.due_metri.punti,
      interrotta: dati.interrotta,
      anno,
      etichetta: esc(
        `Spostamento di Punta d'Alga verso il mare aperto, dal ${estati[0].anno} al ${ultima.anno}. Nel ${ultima.anno}: ${ultima.spostamento} metri rispetto al ${estati[0].anno}. Interrotta dal ${dati.interrotta.join(' al ')}.`,
      ),
    },
    (a) => {
      ferma();
      scegli(a);
    },
  );
}

function scegli(a) {
  if (!dati) return;
  anno = a;
  mostra(a);
  mappa.setFilter('riva-scia', ['<', ['get', 'anno'], a]);
  for (const id of ['riva-bordo', 'riva-scelta']) mappa.setFilter(id, ['==', ['get', 'anno'], a]);
  disegna();
  if (!orologio) annuncia('stato');
}

/* ---------- gli anni che scorrono ---------- */

function pulsante() {
  $('#r-gioca').innerHTML = icona(orologio ? 'pause' : 'play');
  $('#r-gioca').ariaLabel = orologio ? 'Ferma gli anni' : 'Fai scorrere gli anni';
}

function ferma() {
  if (!orologio) return;
  clearInterval(orologio);
  orologio = null;
  pulsante();
  annuncia('stato');
}

function gioca() {
  if (!dati) return;
  if (orologio) return ferma();
  const ultimo = estati.at(-1).anno;
  if (anno === ultimo) scegli(estati[0].anno);
  orologio = setInterval(() => {
    if (anno >= ultimo) return ferma();
    scegli(estati[estati.indexOf(quella(anno)) + 1].anno);
  }, PASSO);
  pulsante();
}

/* ---------- entrare e uscire ---------- */

/* Un tocco sulla mappa sceglie l'estate della riva piu' vicina sotto il dito. */
export function toccoRiva(dove) {
  const { x, y } = mappa.project(dove),
    trovate = mappa.queryRenderedFeatures(
      [
        [x - 6, y - 6],
        [x + 6, y + 6],
      ],
      { layers: ['riva-scia'] },
    );
  if (!trovate.length) return avviso('Tocca una riva per vedere la sua estate, o scorri gli anni.');
  ferma();
  scegli(trovate.at(-1).properties.anno);
}

/* Il cursore degli anni e il pulsante nascono fermi, in index.html: si accendono quando arrivano i dati. */
function pronti(si, testo) {
  $('#r-anno').disabled = $('#r-gioca').disabled = !si;
  if (!si) $('#r-scena').textContent = testo;
}

export async function entraRiva(sposta) {
  attiva = true;
  try {
    await carica();
  } catch (errore) {
    console.error(errore);
    pronti(false, 'Le estati non sono arrivate: ricarica la pagina.');
    return avviso('Le rive non sono disponibili.');
  }
  pronti(true);
  if (!attiva || sezione !== 'analisi') return;
  const { fasi, passi } = dati,
    [prima, poi] = passi.map((p) => p.velocita[0]),
    ultima = estati.at(-1);
  $('#r-insieme').innerHTML =
    `<p><b>${metri(fasi.ora.metri)}</b><span>verso il mare aperto fra il ${fasi.ora.da} e il ${fasi.ora.a}. Dal ${passi[1].da} circa va più ${poi < prima ? 'piano' : 'in fretta'}: ${num(poi, 1)} all'anno invece di ${num(prima, 1)}</span></p>`;
  $('#r-anno').min = estati[0].anno;
  $('#r-anno').max = ultima.anno;
  if (!quella(anno)) anno = ultima.anno;
  creaLivelli();
  vedi(true);
  if (sposta) inquadra([dati.fotogrammi.angoli[3], dati.fotogrammi.angoli[1]]);
  pulsante();
  scegli(anno);
}

export function esciRiva() {
  ferma();
  attiva = false;
  vedi(false);
  altraLegenda('analisi', '');
}

export function avviaRiva(estate) {
  if (estate) anno = +estate;
  $('#r-gioca').onclick = gioca;
  $('#r-anno').oninput = (e) => {
    ferma();
    scegli(+e.target.value);
  };
  let larga = 0;
  new ResizeObserver(([{ contentRect }]) => {
    const nuova = Math.round(contentRect.width);
    if (nuova && nuova !== larga) requestAnimationFrame(disegna);
    larga = nuova;
  }).observe($('#r-grafico'));
}
