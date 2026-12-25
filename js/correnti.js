/* Le correnti animate: particelle che seguono il campo di velocita' ora per ora. */

import { $, calmo, leggi, num } from './comuni.js';
import { mappa, sfondo } from './mappa.js';
import { accesi, catalogo, strato } from './strati.js';

const VUOTO = -128;
let campo, velocita, bagnate, tela, c;
let acceso = false,
  scorre = !calmo,
  ora = 0,
  ultimo = 0,
  particelle = [];

const polinomio = (k, a, b) => k[0] + k[1] * a + k[2] * b + k[3] * a * b + k[4] * a * a + k[5] * b * b;

function nasce() {
  const i = bagnate[(Math.random() * bagnate.length) | 0];
  return {
    col: (i % campo.nx) + Math.random(),
    riga: ((i / campo.nx) | 0) + Math.random(),
    eta: (Math.random() * 160) | 0,
  };
}

async function prepara() {
  if (campo) return;
  campo = catalogo.correnti;
  velocita = new Int8Array(await leggi(campo.file, 'arrayBuffer'));
  bagnate = [];
  for (let i = 0; i < campo.nx * campo.ny; i++) if (velocita[i] !== VUOTO) bagnate.push(i);
  particelle = Array.from({ length: innerWidth < 700 ? 900 : 1900 }, nasce);
  tela = document.createElement('canvas');
  tela.className = 'correnti';
  c = tela.getContext('2d');
  mappa.getCanvasContainer().append(tela);
  misura();
  mappa.on('move', pulisci);
  mappa.on('moveend', ferma);
  mappa.on('resize', misura);
}

function misura() {
  const k = devicePixelRatio || 1,
    { clientWidth: w, clientHeight: h } = mappa.getContainer();
  tela.width = w * k;
  tela.height = h * k;
  tela.style.width = `${w}px`;
  tela.style.height = `${h}px`;
  c.setTransform(k, 0, 0, k, 0, 0);
}

function pulisci() {
  c.save();
  c.setTransform(1, 0, 0, 1, 0, 0);
  c.clearRect(0, 0, tela.width, tela.height);
  c.restore();
}

/* Velocita' in metri al secondo, interpolata fra un'ora e la successiva. */
function velocitaIn(col, riga, quando) {
  const i = riga | 0,
    j = col | 0;
  if (i < 0 || j < 0 || i >= campo.ny || j >= campo.nx) return null;
  const n = campo.nx * campo.ny,
    k = i * campo.nx + j;
  if (velocita[k] === VUOTO) return null;
  const a = quando | 0,
    b = (a + 1) % 24,
    f = quando - a,
    leggo = (h, asse) => velocita[(h * 2 + asse) * n + k];
  return [0, 1].map((asse) => (leggo(a, asse) * (1 - f) + leggo(b, asse) * f) * campo.scala);
}

function schermo(p) {
  const [lon0, lat0] = catalogo.centro,
    a = p.col - campo.nx / 2,
    b = p.riga - campo.ny / 2;
  return mappa.project([lon0 + polinomio(campo.lon, a, b), lat0 + polinomio(campo.lat, a, b)]);
}

function scrivi() {
  const a = ora | 0,
    b = (a + 1) % 24,
    f = ora - a,
    [forza, da] = campo.vento[a],
    livello = campo.livello[a] * (1 - f) + campo.livello[b] * f,
    minuti = Math.floor(f * 60);
  $('#ora').value = ora;
  $('#oratesto').innerHTML =
    `<b>${String(a).padStart(2, '0')}:${String(minuti - (minuti % 5)).padStart(2, '0')}</b>` +
    `<span>Vento ${num(forza)} m/s da ${da}</span><span>Mare ${livello >= 0 ? '+' : '−'}${num(Math.abs(livello * 100))} cm</span>`;
}

const suScuro = () => sfondo === 'satellite' || [...accesi].some((id) => strato(id).tipo === 'raster');

/* Con le animazioni ridotte le correnti si disegnano ferme: una linea per punto, lunga mezz'ora di cammino. */
function ritratto() {
  pulisci();
  c.lineWidth = 1.5;
  c.strokeStyle = suScuro() ? 'rgba(255,255,255,.8)' : 'rgba(8,66,84,.75)';
  for (const p of particelle) {
    let q = { ...p },
      a = schermo(q);
    c.beginPath();
    c.moveTo(a.x, a.y);
    for (let k = 0; k < 15; k++) {
      const v = velocitaIn(q.col, q.riga, ora);
      if (!v) break;
      q = { col: q.col + (v[0] * 120) / campo.passo, riga: q.riga - (v[1] * 120) / campo.passo };
      a = schermo(q);
      c.lineTo(a.x, a.y);
    }
    c.stroke();
  }
}
const ferma = () => acceso && calmo && !scorre && ritratto();

function passo(adesso) {
  if (!acceso) return;
  if (calmo && !scorre) return ritratto();
  const dt = Math.min(0.05, (adesso - ultimo) / 1000 || 0),
    ore = dt * 0.45,
    celle = (ore * 3600) / campo.passo;
  ultimo = adesso;
  if (scorre) {
    ora = (ora + ore) % 24;
    scrivi();
  }
  c.save();
  c.setTransform(1, 0, 0, 1, 0, 0);
  c.globalCompositeOperation = 'destination-in';
  c.fillStyle = 'rgba(0,0,0,.94)';
  c.fillRect(0, 0, tela.width, tela.height);
  c.restore();
  c.lineWidth = 1.6;
  c.lineCap = 'round';
  const chiare = suScuro();
  for (const p of particelle) {
    const v = velocitaIn(p.col, p.riga, ora);
    if (!v || p.eta++ > 170) {
      Object.assign(p, nasce(), { eta: 0 });
      continue;
    }
    const a = schermo(p);
    p.col += v[0] * celle;
    p.riga -= v[1] * celle;
    const b = schermo(p),
      forza = Math.min(1, Math.hypot(...v) / 0.1);
    c.strokeStyle = chiare ? `rgba(255,255,255,${0.35 + 0.6 * forza})` : `rgba(8,66,84,${0.3 + 0.65 * forza})`;
    c.beginPath();
    c.moveTo(a.x, a.y);
    c.lineTo(b.x, b.y);
    c.stroke();
  }
  requestAnimationFrame(passo);
}

function pulsante() {
  const g = $('#gioca');
  g.ariaLabel = scorre ? 'Pausa' : 'Avvia';
  $('use', g).setAttribute('href', `grafica/icone.svg#${scorre ? 'pause' : 'play'}`);
}

export const correnti = {
  avvia() {
    $('#gioca').onclick = () => {
      scorre = !scorre;
      pulsante();
      if (calmo && scorre) {
        ultimo = performance.now();
        requestAnimationFrame(passo);
      }
    };
    $('#ora').oninput = (e) => {
      ora = +e.target.value;
      scorre = false;
      pulsante();
      scrivi();
      ferma();
    };
  },
  async mostra(si) {
    const prima = acceso;
    acceso = si;
    if (si) await prepara();
    $('#orario').hidden = !acceso;
    document.body.classList.toggle('con-orario', acceso);
    if (!campo) return;
    if (!acceso) return pulisci();
    pulsante();
    scrivi();
    if (!prima) {
      ultimo = performance.now();
      requestAnimationFrame(passo);
    }
  },
};
