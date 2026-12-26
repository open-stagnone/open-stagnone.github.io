/* Le figure dei percorsi guidati: disegni semplici e in scala, per dare un corpo ai numeri del testo. */

import { esc, leggi, num } from './comuni.js';

const didascalia = (testo) => `<figcaption>${testo}</figcaption>`;

/* Colore di un valore sulla scala blu, bianco, rosso delle mappe del calore. */
const SCALA = ['#1c5a9c', '#7fb0d8', '#ecebe6', '#e39a6b', '#a93a17'].map((c) =>
  [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)),
);
function tinta(valore, massimo) {
  const x = Math.max(0, Math.min(1, (valore / massimo + 1) / 2)) * (SCALA.length - 1),
    i = Math.min(SCALA.length - 2, Math.floor(x));
  return SCALA[i].map((c, k) => Math.round(c + (SCALA[i + 1][k] - c) * (x - i)));
}

const FIGURE = {
  /* Larghezza = superficie, altezza = profondita' media. */
  bacini:
    () => `<svg viewBox="0 0 360 128" role="img" aria-label="Bacino nord: 14 chilometri quadrati, profondo un metro. Bacino sud: 6 chilometri quadrati, profondo due metri">
      <path class="acqua" d="M4 34H242V70H4z" /><path class="acqua fonda" d="M242 34H356V106H242z" />
      <path class="onda" d="M4 34q10-5 20 0t20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 12 0" />
      <text x="4" y="18">Bacino nord, 14 km²</text><text x="356" y="18" text-anchor="end">Bacino sud, 6 km²</text>
      <text class="dentro" x="123" y="57" text-anchor="middle">1 metro</text><text class="dentro" x="299" y="75" text-anchor="middle">2 metri</text>
    </svg>${didascalia('Superficie e profondità media dei due bacini, in proporzione.')}`,

  /* Un metro vale 4 punti: atolli e pixel sono nella stessa scala. */
  pixel:
    () => `<svg viewBox="0 0 360 150" role="img" aria-label="Un atollo grande misura 30 metri, uno piccolo 10. Un pixel di Landsat è largo 30 metri, uno di Sentinel-2 10">
      <circle class="atollo" cx="64" cy="64" r="57" /><circle class="atollo" cx="152" cy="101" r="17" />
      <rect class="quadro" x="186" y="4" width="120" height="120" /><rect class="quadro" x="318" y="84" width="40" height="40" />
      <text x="64" y="69" text-anchor="middle">30 m</text><text x="152" y="144" text-anchor="middle">10 m</text>
      <text x="246" y="61" text-anchor="middle">Landsat</text><text x="246" y="79" text-anchor="middle">30 m</text>
      <text x="338" y="76" text-anchor="middle">10 m</text><text x="359" y="144" text-anchor="end">Sentinel-2</text>
    </svg>${didascalia('Un atollo grande e uno piccolo accanto ai pixel dei due satelliti, nella stessa scala.')}`,

  salinita:
    () => `<svg viewBox="0 0 360 96" role="img" aria-label="Il mare ha una salinità di circa 38. La laguna varia da 38 a oltre 51">
      <defs><linearGradient id="sale"><stop offset="0" stop-color="#4fd0c0" /><stop offset="1" stop-color="#f08aa4" /></linearGradient></defs>
      <path class="asse" d="M4 58H356" /><rect x="48" y="50" width="296" height="16" rx="8" fill="url(#sale)" />
      <circle class="segno" cx="48" cy="58" r="10" />
      <text x="48" y="32" text-anchor="middle">Mare</text><text x="344" y="32" text-anchor="end">Laguna, fino a</text>
      <text class="forte" x="48" y="88" text-anchor="middle">38</text><text class="forte" x="344" y="88" text-anchor="end">51</text>
    </svg>${didascalia('Salinità misurata nello Stagnone (scala pratica, PSU).')}`,

  /* Un punto vale 8,3 metri in larghezza e un centimetro in profondita': 830 volte piu' alta che larga. */
  bocche:
    () => `<svg viewBox="0 0 360 212" role="img" aria-label="La Bocca Nord è larga 400 metri e profonda 30 centimetri. La Bocca Sud è larga 2,9 chilometri e profonda fino a un metro e mezzo">
      <text x="4" y="14">Bocca Nord, 400 m × 0,30 m</text><path class="onda" d="M4 24h48" /><path class="acqua" d="M4 24H52V54H4z" />
      <text x="4" y="82">Bocca Sud, 2.900 m × 1–1,5 m</text><path class="acqua fonda" d="M4 92H354V192L300 222H80L4 192z" clip-path="inset(0 0 10px 0)" /><path class="onda" d="M4 92H354" />
    </svg>${didascalia('Sezione delle due aperture verso il mare, nella stessa scala. L’altezza è esagerata.')}`,

  giornata: ({ valori, colonna }) => {
    const momenti = ['Mattina', 'Pomeriggio', 'Notte'];
    return `<table class="giornata"><thead><tr><td></td>${momenti
      .map((m, i) => `<th scope="col"${i === colonna ? ' class="ora"' : ''}>${m}</th>`)
      .join('')}</tr></thead><tbody>${valori
      .map(
        ([luogo, ...v]) =>
          `<tr><th scope="row">${esc(luogo)}</th>${v
            .map((x, i) => {
              const c = tinta(x, 2),
                scuro = c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11 < 140;
              return `<td${i === colonna ? ' class="ora"' : ''}><span style="background:rgb(${c});color:${scuro ? '#fff' : '#0a2c33'}">${x > 0 ? '+' : ''}${num(x, 1)}</span></td>`;
            })
            .join('')}</tr>`,
      )
      .join(
        '',
      )}</tbody></table>${didascalia('Gradi in più o in meno rispetto al valore mediano della laguna, in luglio e agosto.')}`;
  },

  /* La temperatura tipica di ogni mese, laguna e mare: si vede quanto la laguna amplifica le stagioni. */
  annata: ({ valori: { laguna, mare } }) => {
    const x = (i) => 34 + i * 27.6,
      y = (v) => 14 + (32 - v) * 6.4,
      linea = (v) => v.map((t, i) => `${x(i).toFixed(1)} ${y(t).toFixed(1)}`).join('L'),
      mesi = ['G', 'F', 'M', 'A', 'M', 'G', 'L', 'A', 'S', 'O', 'N', 'D'];
    return `<svg viewBox="0 0 360 172" role="img" aria-label="Temperatura mese per mese. Laguna: ${laguna.map((v) => num(v, 1)).join(', ')}. Mare: ${mare.map((v) => num(v, 1)).join(', ')}">
      ${[10, 20, 30].map((v) => `<path class="asse" d="M30 ${y(v)}H352" /><text class="piccolo" x="22" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join('')}
      <path class="tra" d="M${linea(laguna)}L${[...mare]
        .map((t, i) => [t, i])
        .reverse()
        .map(([t, i]) => `${x(i).toFixed(1)} ${y(t).toFixed(1)}`)
        .join('L')}Z" />
      <path class="linea mare" d="M${linea(mare)}" /><path class="linea laguna" d="M${linea(laguna)}" />
      <text class="di-laguna" x="${x(4) + 2}" y="${y(laguna[4]) - 8}" text-anchor="end">Laguna</text><text class="di-mare" x="${x(6) + 6}" y="${y(mare[6]) + 24}">Mare</text>
      ${mesi.map((m, i) => `<text class="piccolo" x="${x(i)}" y="170" text-anchor="middle">${m}</text>`).join('')}
    </svg>${didascalia('Temperatura superficiale mediana di ogni mese, in gradi, a metà mattina.')}`;
  },

  /* Il fondo attraverso la barriera: la linea e' la mediana di tutte le date, la fascia tiene otto misure su dieci. */
  scalino: ({ valori: { righe, date } }) => {
    const x = (m) => 190 + m * 0.162,
      y = (p) => 26 + p * 46,
      linea = (k, da = righe) => da.map((r) => `${x(r[0]).toFixed(1)} ${y(r[k]).toFixed(1)}`).join('L');
    return `<svg viewBox="0 0 360 192" role="img" aria-label="Da sud a nord il fondo sale da circa due metri e mezzo a meno di uno sulla barriera, poi resta attorno a un metro">
      <path class="acqua" d="M${x(righe[0][0])} 26H${x(righe.at(-1)[0])}V${y(righe.at(-1)[1])}L${linea(1, [...righe].reverse())}Z" />
      ${[1, 2].map((v) => `<path class="asse" d="M26 ${y(v)}H354" /><text class="piccolo" x="18" y="${y(v) + 4}" text-anchor="end">${v} m</text>`).join('')}
      <path class="tra" d="M${linea(2)}L${linea(3, [...righe].reverse())}Z" /><path class="linea laguna" d="M${linea(1)}" />
      <path class="onda" d="M${x(righe[0][0])} 26H${x(righe.at(-1)[0])}" />
      <text class="nome" x="190" y="14" text-anchor="middle">Barriera</text>
      <text x="30" y="14">Bacino sud</text><text x="354" y="14" text-anchor="end">Bacino nord</text>
      ${[-1000, -500, 0, 500, 1000].map((m) => `<text class="piccolo" x="${x(m)}" y="184" text-anchor="${m === -1000 ? 'start' : m === 1000 ? 'end' : 'middle'}">${m ? `${num(Math.abs(m))} m` : '0'}</text>`).join('')}
    </svg>${didascalia(`Il fondo misurato dal laser ICESat-2 in ${date} date. La fascia contiene otto misure su dieci. L’altezza è esagerata.`)}`;
  },

  /* Dove stava la lingua di sabbia ogni estate, vista di lato: la linea e' la riva verso il mare. */
  lingua: ({ valori: { estati, interrotta } }) => {
    const [primo, ultimo] = [estati[0][0], estati.at(-1)[0]],
      x = (a) => 8 + ((a - primo) / (ultimo - primo)) * 344,
      y = (v) => 26 + (215 - v) * 0.3,
      linea = (t, sotto = 0) => t.map(([a, s, l]) => `${x(a).toFixed(1)} ${y(s - sotto * l).toFixed(1)}`).join('L'),
      tratti = [estati.filter((e) => e[0] < interrotta[0]), estati.filter((e) => e[0] > interrotta[1])];
    return `<svg viewBox="0 0 360 158" role="img" aria-label="Dal ${tratti[1][0][0]} al ${ultimo} la lingua di sabbia si sposta verso il mare aperto e dal 2017 si restringe. Fra il ${interrotta[0]} e il ${interrotta[1]} era interrotta">
      ${tratti.map((t) => `<path class="sabbia" d="M${linea(t)}L${linea([...t].reverse(), 1)}Z" /><path class="linea laguna" d="M${linea(t)}" />`).join('')}
      <text x="8" y="14">Mare aperto</text><text x="8" y="136">Laguna</text>
      <text x="${x((interrotta[0] + interrotta[1]) / 2)}" y="84" text-anchor="middle">Interrotta</text>
      ${[primo, 2003, 2015, ultimo].map((a, i, t) => `<text class="piccolo" x="${x(a)}" y="155" text-anchor="${i ? (i === t.length - 1 ? 'end' : 'middle') : 'start'}">${a}</text>`).join('')}
    </svg>${didascalia('La posizione e la larghezza della sabbia asciutta, estate per estate.')}`;
  },

  ettari: ({ valori }) => {
    const alto = Math.max(...valori.map((v) => v[1]));
    return `<ul class="ettari">${valori
      .map(
        ([nome, ha, colore]) =>
          `<li><span>${esc(nome)}</span><i><b style="width:${Math.max(1, (ha / alto) * 100)}%;background:${esc(colore)}"></b></i><em>${num(ha)}</em></li>`,
      )
      .join('')}</ul>${didascalia('Ettari di ogni ambiente nella carta della Regione.')}`;
  },

  gruppi: ({ valori }) => {
    const alto = Math.max(...valori.map((v) => v[1]));
    return `<ul class="ettari">${valori
      .map(
        ([nome, quante]) =>
          `<li><span>${esc(nome)}</span><i><b style="width:${Math.max(1, (quante / alto) * 100)}%"></b></i><em>${num(quante)}</em></li>`,
      )
      .join('')}</ul>${didascalia('Specie d’acqua nelle osservazioni aperte, per gruppo.')}`;
  },

  specie: async ({ latini }) => {
    const tutte = await leggi('dati/specie.json'),
      scelte = latini.map((l) => tutte.find((s) => s.latino === l)).filter((s) => s?.foto);
    return `<div class="quattro">${scelte
      .map(
        (s) =>
          `<button data-specie-aperta="${esc(s.latino)}"><img src="dati/foto/${esc(s.foto[0])}" width="480" height="360" alt="" /><span>${esc(s.nome)}</span></button>`,
      )
      .join(
        '',
      )}</div>${didascalia(`Foto: ${scelte.map((s) => esc(s.foto[1])).join(', ')}. Licenze nella scheda di ogni specie.`)}`;
  },

  immagine: ({ file, testo }) => `<img src="${esc(file)}" alt="" />${didascalia(esc(testo))}`,
};

export const disegna = async (figura) => (figura && FIGURE[figura.tipo] ? await FIGURE[figura.tipo](figura) : '');
