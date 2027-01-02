/* I grafici dell'analisi: temperatura, profilo del fondo e riva. SVG disegnati sulla larghezza del pannello. */

import { num } from './comuni.js';
import { INIZIALI_MESI, INIZIALI_MESI_EN, inInglese } from './lingua.js';

const MESI = () => (inInglese() ? INIZIALI_MESI_EN : INIZIALI_MESI);
const INIZI = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334, 365]; // primo giorno di ogni mese
const MARGINI = { sinistra: 34, destra: 6, alto: 10, basso: 24 };

/* Tacche tonde, al massimo sette fra il minimo e il massimo. */
function tacche(basso, alto) {
  const passo = [0.2, 0.5, 1, 2, 5, 10, 20, 50].find((p) => (alto - basso) / p <= 5.5) || 100,
    da = Math.floor(basso / passo),
    a = Math.ceil(alto / passo);
  return Array.from({ length: a - da + 1 }, (_, i) => +((da + i) * passo).toFixed(1));
}

const conSegno = (v, segno, decimali) => `${segno && v > 0 ? '+' : ''}${num(v, decimali)}`;

function cornice(dove, altezza, valori, segno) {
  const larghezza = dove.clientWidth || 360,
    t = tacche(Math.min(...valori), Math.max(...valori)),
    { sinistra, destra, alto, basso } = MARGINI,
    y = (v) => alto + ((t.at(-1) - v) / (t.at(-1) - t[0])) * (altezza - alto - basso),
    decimali = t.some((v) => v % 1) ? 1 : 0;
  return {
    larghezza,
    y,
    dentro: larghezza - sinistra - destra,
    fondo: altezza - basso,
    righe: t
      .map(
        (v) =>
          `<path class="griglia${v === 0 && segno ? ' zero' : ''}" d="M${sinistra} ${y(v).toFixed(1)}H${larghezza - destra}"/><text x="${sinistra - 7}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${conSegno(v, segno, decimali)}</text>`,
      )
      .join(''),
  };
}

/* Passando sopra, o con le frecce della tastiera, si legge il punto piu' vicino. */
function leggibile(dove, punti, alClic, alPasso) {
  const svg = dove.querySelector('svg'),
    bolla = document.createElement('p'),
    segno = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
  bolla.className = 'bolla';
  bolla.hidden = true;
  bolla.setAttribute('role', 'status');
  segno.setAttribute('class', 'scelto');
  segno.setAttribute('r', 7);
  segno.style.display = 'none';
  svg.append(segno);
  dove.append(bolla);
  let quale = -1;
  const mostra = (i) => {
    if (i !== quale) alPasso?.(punti[i]);
    quale = i;
    const p = punti[i];
    segno.style.display = p ? '' : 'none';
    bolla.hidden = !p;
    if (!p) return;
    segno.setAttribute('cx', p.x);
    segno.setAttribute('cy', p.y);
    bolla.textContent = p.testo;
    const mezzo = bolla.offsetWidth / 2 + 2;
    bolla.style.left = `${Math.max(mezzo, Math.min(svg.clientWidth - mezzo, p.x))}px`;
    bolla.style.top = `${p.y < 52 ? p.y + 14 : p.y - 42}px`;
  };
  svg.onpointermove = svg.onpointerdown = (e) => {
    const r = svg.getBoundingClientRect(),
      x = e.clientX - r.left,
      y = e.clientY - r.top;
    let vicino = -1,
      minima = 34;
    punti.forEach((p, i) => {
      const d = Math.hypot(p.x - x, (p.y - y) * 0.7);
      if (d < minima) [minima, vicino] = [d, i];
    });
    mostra(vicino);
  };
  svg.onpointerleave = () => mostra(-1);
  svg.onblur = () => mostra(-1);
  svg.onkeydown = (e) => {
    const passo = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (passo) {
      e.preventDefault();
      mostra(Math.max(0, Math.min(punti.length - 1, quale + passo)));
    } else if (e.key === 'Enter' && punti[quale]) alClic?.(punti[quale]);
  };
  if (alClic) svg.onclick = () => punti[quale] && alClic(punti[quale]);
}

/* La fascia dice che cosa e' normale negli altri anni; i punti pieni sono i passaggi dell'anno scelto. */
export function cicloDellAnno(dove, { punti, fascia, mesi, anno, segno, etichetta }) {
  const c = cornice(dove, 216, [...punti.map((p) => p.v), ...fascia.flatMap((f) => [f.basso, f.alto])], segno),
    x = (g) => MARGINI.sinistra + (g / 365) * c.dentro,
    posto = (g, v) => `${x(g).toFixed(1)} ${c.y(v).toFixed(1)}`,
    scelti = mesi.length < 12 ? mesi : [],
    suoi = punti.filter((p) => p.anno === anno).map((p) => ({ ...p, x: x(p.giorno), y: c.y(p.v) }));
  dove.innerHTML = `<svg viewBox="0 0 ${c.larghezza} 216" height="216" role="img" tabindex="0" aria-label="${etichetta}">
    ${scelti.map((m) => `<rect class="mesi-scelti" x="${x(INIZI[m - 1]).toFixed(1)}" y="${MARGINI.alto}" width="${(x(INIZI[m]) - x(INIZI[m - 1])).toFixed(1)}" height="${c.fondo - MARGINI.alto}"/>`).join('')}
    ${c.righe}
    ${MESI().map((m, i) => `<text x="${((x(INIZI[i]) + x(INIZI[i + 1])) / 2).toFixed(1)}" y="208" text-anchor="middle"${scelti.includes(i + 1) ? ' class="forte"' : ''}>${m}</text>`).join('')}
    <path class="banda" d="M${fascia.map((f) => posto(f.giorno, f.alto)).join('L')}L${[...fascia]
      .reverse()
      .map((f) => posto(f.giorno, f.basso))
      .join('L')}Z"/>
    <path class="curva" d="M${fascia.map((f) => posto(f.giorno, f.mezzo)).join('L')}"/>
    ${suoi.map((p) => `<circle class="passaggio" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4.5"/>`).join('')}
  </svg>`;
  leggibile(dove, suoi);
}

/* Le misure fatte in acqua, una al mese: la linea e' il punto scelto, i puntini gli altri, il tratteggio lo stesso posto
   vent'anni prima, i rombi i passaggi del satellite. Un valore dubbio resta vuoto e la linea lo salta. Toccando un mese lo
   si porta sulla mappa. */
export function mesePerMese(
  dove,
  { valori, tutti, prima, satellite, riferimento, dubbio, mese, testo, etichetta },
  scegli,
) {
  const altri = [...tutti.flat(), ...(prima || []), ...(satellite || []).map(([, v]) => v)],
    c = cornice(dove, 226, [...valori, ...altri, ...(riferimento ? [riferimento] : [])], false),
    x = (g) => MARGINI.sinistra + (g / 365) * c.dentro,
    centro = (i) => (x(INIZI[i]) + x(INIZI[i + 1])) / 2,
    linea = (v) => `M${v.flatMap((n, i) => (dubbio(n) ? [] : [`${centro(i).toFixed(1)} ${c.y(n).toFixed(1)}`])).join('L')}`,
    suoi = valori.map((v, i) => ({ v, mese: i + 1, x: centro(i), y: c.y(v), testo: testo(v, i + 1) }));
  dove.innerHTML = `<svg viewBox="0 0 ${c.larghezza} 226" height="226" role="img" tabindex="0" aria-label="${etichetta}">
    <rect class="mesi-scelti" x="${x(INIZI[mese - 1]).toFixed(1)}" y="${MARGINI.alto}" width="${(x(INIZI[mese]) - x(INIZI[mese - 1])).toFixed(1)}" height="${c.fondo - MARGINI.alto}"/>
    ${c.righe}
    ${MESI().map((m, i) => `<text x="${centro(i).toFixed(1)}" y="218" text-anchor="middle"${i + 1 === mese ? ' class="forte"' : ''}>${m}</text>`).join('')}
    ${riferimento ? `<path class="riferimento" d="M${MARGINI.sinistra} ${c.y(riferimento).toFixed(1)}H${c.larghezza - MARGINI.destra}"/>` : ''}
    ${tutti.map((v) => v.map((n, i) => `<circle class="singolo" cx="${centro(i).toFixed(1)}" cy="${c.y(n).toFixed(1)}" r="2.8"/>`).join('')).join('')}
    ${prima ? `<path class="prima" d="${linea(prima)}"/>` : ''}
    <path class="serie" d="${linea(valori)}"/>
    ${(satellite || []).map(([g, v]) => `<path class="foto" d="M${x(g).toFixed(1)} ${(c.y(v) - 4.5).toFixed(1)}l4.5 4.5-4.5 4.5-4.5-4.5z"/>`).join('')}
    ${suoi.map((p) => `<circle class="${dubbio(p.v) ? 'dubbio' : 'passaggio'}" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${p.mese === mese ? 6.5 : 4.5}"/>`).join('')}
  </svg>`;
  leggibile(dove, suoi, (p) => scegli(p.mese));
}

/* Un risultato del modello, mese per mese: la linea sono le ipotesi di riferimento, la fascia quanto cambia con le altre, i
   rombi quello che e' stato misurato davvero. */
export function mesiDelModello(dove, { valori, basso, alto, misure, riferimento, mese, testo, etichetta }, scegli) {
  const c = cornice(
      dove,
      226,
      [...valori, ...(basso || []), ...(alto || []), ...misure.map(([, v]) => v), ...(riferimento ? [riferimento] : [])],
      false,
    ),
    x = (g) => MARGINI.sinistra + (g / 365) * c.dentro,
    centro = (i) => (x(INIZI[i]) + x(INIZI[i + 1])) / 2,
    posti = (v) => v.map((n, i) => `${centro(i).toFixed(1)} ${c.y(n).toFixed(1)}`),
    suoi = valori.map((v, i) => ({ v, mese: i + 1, x: centro(i), y: c.y(v), testo: testo(v, i + 1) }));
  dove.innerHTML = `<svg viewBox="0 0 ${c.larghezza} 226" height="226" role="img" tabindex="0" aria-label="${etichetta}">
    <rect class="mesi-scelti" x="${x(INIZI[mese - 1]).toFixed(1)}" y="${MARGINI.alto}" width="${(x(INIZI[mese]) - x(INIZI[mese - 1])).toFixed(1)}" height="${c.fondo - MARGINI.alto}"/>
    ${c.righe}
    ${MESI().map((m, i) => `<text x="${centro(i).toFixed(1)}" y="218" text-anchor="middle"${i + 1 === mese ? ' class="forte"' : ''}>${m}</text>`).join('')}
    ${basso ? `<path class="banda" d="M${posti(alto).join('L')}L${posti(basso).reverse().join('L')}Z"/>` : ''}
    ${riferimento ? `<path class="riferimento" d="M${MARGINI.sinistra} ${c.y(riferimento).toFixed(1)}H${c.larghezza - MARGINI.destra}"/>` : ''}
    <path class="serie" d="M${posti(valori).join('L')}"/>
    ${suoi.map((p) => `<circle class="passaggio" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${p.mese === mese ? 6.5 : 4.5}"/>`).join('')}
    ${misure.map(([m, v]) => `<path class="foto" d="M${centro(m - 1).toFixed(1)} ${(c.y(v) - 4.5).toFixed(1)}l4.5 4.5-4.5 4.5-4.5-4.5z"/>`).join('')}
  </svg>`;
  leggibile(dove, suoi, (p) => scegli(p.mese));
}

/* Quanta acqua passa da una bocca in un giorno: una barra per ora, sopra lo zero se entra e sotto se esce. */
export function portataOraria(dove, { valori, etichetta }, scegli) {
  const en = inInglese(),
    c = cornice(dove, 196, [...valori, 0], true),
    largo = c.dentro / 24,
    x = (h) => MARGINI.sinistra + (h + 0.5) * largo,
    suoi = valori.map((v, ora) => ({
      ora,
      x: x(ora),
      y: c.y(v),
      testo: en
        ? `${String(ora).padStart(2, '0')}:00: ${num(Math.abs(v))} m³/s ${v >= 0 ? 'inflow' : 'outflow'}`
        : `Ore ${ora}: ${num(Math.abs(v))} m³/s ${v >= 0 ? 'in entrata' : 'in uscita'}`,
    }));
  dove.innerHTML = `<svg viewBox="0 0 ${c.larghezza} 196" height="196" role="img" tabindex="0" aria-label="${etichetta}">
    ${c.righe}
    ${[0, 6, 12, 18, 23].map((h) => `<text x="${x(h).toFixed(1)}" y="188" text-anchor="middle">${h}</text>`).join('')}
    ${valori.map((v, h) => `<rect class="${v >= 0 ? 'entra' : 'esce'}" x="${(x(h) - largo * 0.36).toFixed(1)}" y="${Math.min(c.y(v), c.y(0)).toFixed(1)}" width="${(largo * 0.72).toFixed(1)}" height="${Math.max(1, Math.abs(c.y(v) - c.y(0))).toFixed(1)}" rx="1.5"/>`).join('')}
  </svg>`;
  leggibile(dove, suoi, (p) => scegli(p.ora));
}

/* Uno scarto per passaggio e, per ogni anno, la mediana; la linea e' la tendenza, se c'e'. Toccando un anno lo si porta nel
   primo grafico. Quando gli anni sono tanti si scrive un'etichetta ogni cinque, e sempre quella dell'anno scelto. */
export function annoPerAnno(dove, { punti, mediane, anno, retta, etichetta }, scegli) {
  const c = cornice(dove, 178, [...punti.map((p) => p.v), 0.5, -0.5], true),
    anni = mediane.map((m) => m.anno),
    largo = c.dentro / anni.length,
    x = (a) => MARGINI.sinistra + (anni.indexOf(a) + 0.5) * largo,
    con = mediane.filter((m) => m.v !== null),
    segna = (a) => (a === anno ? ' ora' : ''),
    scritti = largo > 20 ? anni : anni.filter((a) => a === anno || (a % 5 === 0 && Math.abs(a - anno) * largo > 24)),
    capi = [anni[0], anni.at(-1)];
  dove.innerHTML = `<svg viewBox="0 0 ${c.larghezza} 178" height="178" role="img" tabindex="0" aria-label="${etichetta}">
    ${c.righe}
    ${scritti.map((a) => `<text x="${x(a).toFixed(1)}" y="170" text-anchor="middle"${a === anno ? ' class="forte"' : ''}>’${String(a).slice(2)}</text>`).join('')}
    ${punti.map((p) => `<circle class="singolo${segna(p.anno)}" cx="${x(p.anno).toFixed(1)}" cy="${c.y(p.v).toFixed(1)}" r="${largo > 20 ? 2.6 : 1.8}"/>`).join('')}
    ${con.map((m) => `<rect class="mediana${segna(m.anno)}" x="${(x(m.anno) - largo * (largo > 20 ? 0.36 : 0.44)).toFixed(1)}" y="${(c.y(m.v) - 2).toFixed(1)}" width="${(largo * (largo > 20 ? 0.72 : 0.88)).toFixed(1)}" height="4" rx="2"/>`).join('')}
    ${retta ? `<path class="tendenza" d="M${capi.map((a) => `${x(a).toFixed(1)} ${c.y(retta(a)).toFixed(1)}`).join('L')}"/>` : ''}
  </svg>`;
  leggibile(
    dove,
    con.map((m) => ({ ...m, x: x(m.anno), y: c.y(m.v) })),
    (p) => scegli(p.anno),
  );
}

/* La stima del satellite lungo il laser: una linea, interrotta dove per 60 metri non ci sono misure. */
function linea(punti, x, y) {
  let ultimo = -Infinity;
  return punti
    .filter((p) => p.stima !== null)
    .map((p) => {
      const passo = `${p.da - ultimo > 60 ? 'M' : 'L'}${x(p.da).toFixed(1)} ${y(p.stima).toFixed(1)}`;
      ultimo = p.da;
      return passo;
    })
    .join('');
}

/* Il fondo lungo un passaggio del laser, da sud a nord. Lo zero e' la barriera di Posidonia fra i due bacini: cosi' tutti i
   profili si leggono con lo stesso metro. */
export function profiloDelFondo(dove, { punti, altri, etichetta }, guarda) {
  const en = inInglese(),
    larghezza = dove.clientWidth || 360,
    alto = 24,
    fondo = 190,
    da = Math.min(punti[0].da, -200) / 1000,
    a = Math.max(punti.at(-1).da, 200) / 1000,
    x = (m) => 30 + ((m / 1000 - da) / (a - da)) * (larghezza - 38),
    y = (p) => alto + (p / 3.4) * (fondo - alto),
    passo = a - da > 5 ? 2 : 1,
    primo = Math.ceil(da / passo),
    chilometri = Array.from({ length: Math.floor(a / passo) - primo + 1 }, (_, i) => (primo + i) * passo),
    suoi = punti.map((p) => ({ ...p, x: x(p.da), y: y(p.p) }));
  dove.innerHTML = `<svg viewBox="0 0 ${larghezza} 226" height="226" role="img" tabindex="0" aria-label="${etichetta}">
    <rect class="acqua" x="30" y="${alto}" width="${larghezza - 38}" height="${fondo - alto}"/>
    ${[1, 2, 3].map((v) => `<path class="griglia" d="M30 ${y(v).toFixed(1)}H${larghezza - 8}"/><text x="22" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${v}</text>`).join('')}
    <text x="22" y="${alto + 4}" text-anchor="end">0</text>
    <path class="barriera" d="M${x(0).toFixed(1)} ${alto - 6}V${fondo}"/><text class="forte" x="${x(0).toFixed(1)}" y="12" text-anchor="middle">${en ? 'Barrier' : 'Barriera'}</text>
    ${altri.map((p) => `<circle class="singolo" cx="${x(p.da).toFixed(1)}" cy="${y(p.p).toFixed(1)}" r="1.5"/>`).join('')}
    <path class="stima" d="${linea(punti, x, y)}"/>
    ${suoi.map((p) => `<circle class="misura" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="1.9"/>`).join('')}
    <path class="superficie" d="M30 ${alto}H${larghezza - 8}"/>
    ${chilometri.map((k) => `<text x="${x(k * 1000).toFixed(1)}" y="${fondo + 17}" text-anchor="middle">${num(Math.abs(k))}</text>`).join('')}
    <text x="30" y="224">${en ? 'South, km' : 'Sud, km'}</text><text x="${larghezza - 8}" y="224" text-anchor="end">${en ? 'North, km' : 'Nord, km'}</text>
  </svg>`;
  leggibile(dove, suoi, null, guarda);
}

/* La riva in un punto della costa: in alto il mare, in basso la terra; lo zero sono le prime cinque estati. La linea e'
   Landsat, i punti Sentinel-2, i rombi le rive tracciate sulle foto aeree. */
export function costaNelTempo(dove, { primo, serie, sentinel, dal, foto, anno, etichetta }, scegli) {
  const en = inInglese(),
    larghezza = dove.clientWidth || 360,
    alto = 26,
    fondo = 196,
    valori = [...serie, ...sentinel, ...foto.map((f) => f[1]), -24, 24].filter((v) => v !== null),
    [basso, cima] = [Math.min(...valori) - 6, Math.max(...valori) + 8],
    ultimo = primo + serie.length - 1,
    x = (a) => 44 + ((a - primo) / (ultimo - primo)) * (larghezza - 58),
    y = (v) => alto + ((cima - v) / (cima - basso)) * (fondo - alto),
    posto = (a, v) => `${x(a).toFixed(1)} ${y(v).toFixed(1)}`,
    passo = [10, 20, 50, 100].find((p) => (cima - basso) / p < 6.5),
    segni = Array.from({ length: 13 }, (_, i) => (i - 6) * passo).filter((v) => v > basso && v < cima),
    decenni = [1990, 2000, 2010, 2020].filter((a) => a > primo && a < ultimo),
    punti = serie.map((v, i) => ({ anno: primo + i, v })),
    tratti = punti.reduce((t, p) => {
      if (p.v === null) t.push([]);
      else t.at(-1).push(p);
      return t;
    }, [[]]),
    scelta = serie[anno - primo] ?? null;
  dove.innerHTML = `<svg viewBox="0 0 ${larghezza} 226" height="226" role="img" tabindex="0" aria-label="${etichetta}">
    ${segni.map((v) => `<path class="griglia${v ? '' : ' zero'}" d="M44 ${y(v).toFixed(1)}H${larghezza - 14}"/><text x="37" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${conSegno(v, true, 0)}</text>`).join('')}
    <text x="44" y="14">${en ? 'Seaward' : 'Verso il mare'}</text><text class="sopra" x="48" y="${fondo - 5}">${en ? 'Landward' : 'Verso terra'}</text>
    <path class="ora" d="M${x(anno).toFixed(1)} ${alto}V${fondo}"/>
    ${tratti
      .filter((t) => t.length)
      .map((t) => `<path class="riva" d="M${(t.length > 1 ? t : [t[0], t[0]]).map((p) => posto(p.anno, p.v)).join('L')}"/>`)
      .join('')}
    ${sentinel.map((v, i) => (v === null ? '' : `<circle class="fine" cx="${x(dal + i).toFixed(1)}" cy="${y(v).toFixed(1)}" r="3"/>`)).join('')}
    ${foto.map(([a, v]) => `<path class="foto" d="M${x(a).toFixed(1)} ${(y(v) - 5.5).toFixed(1)}l5.5 5.5-5.5 5.5-5.5-5.5z"/>`).join('')}
    ${scelta === null ? '' : `<circle class="passaggio" cx="${x(anno).toFixed(1)}" cy="${y(scelta).toFixed(1)}" r="5.5"/>`}
    ${decenni.map((a) => `<text x="${x(a).toFixed(1)}" y="${fondo + 18}" text-anchor="middle">${a}</text>`).join('')}
  </svg>`;
  leggibile(
    dove,
    punti.map(({ anno: a, v }) => ({
      anno: a,
      x: x(a),
      y: v === null ? (alto + fondo) / 2 : y(v),
      testo: v === null ? `${a}: ${en ? 'not visible' : 'non si vede'}` : `${a}: ${conSegno(v, true, 0)} m`,
    })),
    (p) => scegli(p.anno),
  );
}

/* La lingua di sabbia vista di lato nel tempo: in alto il mare aperto, in basso la laguna. La fascia va da una riva
   all'altra; dove manca, la lingua era interrotta. I rombi sono le rive tracciate sulle foto aeree, i punti le misure a 2 metri. */
export function rivaNelTempo(dove, { estati, foto, fini, interrotta, anno, etichetta }, scegli) {
  const en = inInglese(),
    larghezza = dove.clientWidth || 360,
    alto = 26,
    fondo = 196,
    con = estati.filter((e) => e.spostamento !== null),
    valori = [...con.flatMap((e) => [e.spostamento, e.spostamento - e.larghezza]), ...fini.map((f) => f[1])],
    [basso, cima] = [Math.min(...valori) - 12, Math.max(...valori) + 14],
    [primo, ultimo] = [estati[0].anno, estati.at(-1).anno],
    x = (a) => 44 + ((a - primo) / (ultimo - primo)) * (larghezza - 58),
    y = (v) => alto + ((cima - v) / (cima - basso)) * (fondo - alto),
    posto = (a, v) => `${x(a).toFixed(1)} ${y(v).toFixed(1)}`,
    tratti = con.reduce((t, e) => {
      if (e.anno - (t.at(-1)?.at(-1).anno ?? -9) > 1) t.push([]);
      t.at(-1).push(e);
      return t;
    }, []),
    segni = [-100, 0, 100, 200, 300].filter((v) => v > basso && v < cima),
    decenni = [1990, 2000, 2010, 2020].filter((a) => a > primo && a < ultimo),
    vuoto = [x(interrotta[0] - 0.6), x(interrotta[1] + 0.6)],
    scelta = estati.find((e) => e.anno === anno);
  dove.innerHTML = `<svg viewBox="0 0 ${larghezza} 226" height="226" role="img" tabindex="0" aria-label="${etichetta}">
    ${segni.map((v) => `<path class="griglia${v ? '' : ' zero'}" d="M44 ${y(v).toFixed(1)}H${larghezza - 14}"/><text x="37" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${conSegno(v, true, 0)}</text>`).join('')}
    <rect class="vuoto" x="${vuoto[0].toFixed(1)}" y="${alto}" width="${(vuoto[1] - vuoto[0]).toFixed(1)}" height="${fondo - alto}"/>
    <text x="44" y="14">${en ? 'Towards open sea' : 'Verso il mare aperto'}</text><text x="44" y="${fondo - 5}">${en ? 'Towards lagoon' : 'Verso la laguna'}</text>
    <path class="ora" d="M${x(anno).toFixed(1)} ${alto}V${fondo}"/>
    <text${anno >= interrotta[0] && anno <= interrotta[1] ? ' class="sopra"' : ''} x="${((vuoto[0] + vuoto[1]) / 2).toFixed(1)}" y="${((alto + fondo) / 2 + 4).toFixed(1)}" text-anchor="middle">${en ? 'Breached' : 'Interrotta'}</text>
    ${tratti
      .map(
        (t) =>
          `<path class="sabbia" d="M${t.map((e) => posto(e.anno, e.spostamento)).join('L')}L${[...t]
            .reverse()
            .map((e) => posto(e.anno, e.spostamento - e.larghezza))
            .join('L')}Z"/><path class="riva" d="M${t.map((e) => posto(e.anno, e.spostamento)).join('L')}"/>`,
      )
      .join('')}
    ${fini.map(([t, v]) => `<circle class="fine" cx="${x(t).toFixed(1)}" cy="${y(v).toFixed(1)}" r="3"/>`).join('')}
    ${foto.map((f) => `<path class="foto" d="M${x(f.anno).toFixed(1)} ${(y(f.spostamento_m) - 5.5).toFixed(1)}l5.5 5.5-5.5 5.5-5.5-5.5z"/>`).join('')}
    ${scelta.spostamento === null ? '' : `<circle class="passaggio" cx="${x(anno).toFixed(1)}" cy="${y(scelta.spostamento).toFixed(1)}" r="5.5"/>`}
    ${decenni.map((a) => `<text x="${x(a).toFixed(1)}" y="${fondo + 18}" text-anchor="middle">${a}</text>`).join('')}
  </svg>`;
  leggibile(
    dove,
    estati.map((e) => ({
      ...e,
      x: x(e.anno),
      y: e.spostamento === null ? (alto + fondo) / 2 : y(e.spostamento),
      testo:
        e.spostamento === null
          ? `${e.anno}: ${en ? 'breached' : 'interrotta'}`
          : `${e.anno}: ${conSegno(e.spostamento, true, 0)} m, ${en ? 'width' : 'larga'} ${num(e.larghezza)}`,
    })),
    (p) => scegli(p.anno),
  );
}
