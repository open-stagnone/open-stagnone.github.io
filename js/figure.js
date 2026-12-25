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

  /* Un metro vale 4 punti. Un campo da tennis e' lungo 23,77 metri e largo 10,97. */
  misure:
    () => `<svg viewBox="0 0 360 148" role="img" aria-label="Un atollo grande misura 30 metri, uno piccolo 10. Un campo da tennis è lungo 24 metri">
      <circle class="atollo" cx="66" cy="66" r="57" /><circle class="atollo" cx="164" cy="103" r="17" />
      <g class="campo"><path d="M214 79.1h95.1V123H214zM214 84.6h95.1M214 117.5h95.1M261.5 77v48M235.9 84.6v32.9M287.1 84.6v32.9M235.9 101h51.2" /></g>
      <text x="66" y="71" text-anchor="middle">30 m</text><text x="164" y="142" text-anchor="middle">10 m</text><text x="261" y="142" text-anchor="middle">campo da tennis</text>
    </svg>${didascalia('Un atollo grande e uno piccolo accanto a un campo da tennis, nella stessa scala.')}`,

  salinita:
    () => `<svg viewBox="0 0 360 96" role="img" aria-label="Il mare ha una salinità di circa 38. La laguna varia da 38 a oltre 51">
      <defs><linearGradient id="sale"><stop offset="0" stop-color="#4fd0c0" /><stop offset="1" stop-color="#f08aa4" /></linearGradient></defs>
      <path class="asse" d="M4 58H356" /><rect x="48" y="50" width="296" height="16" rx="8" fill="url(#sale)" />
      <circle class="segno" cx="48" cy="58" r="10" />
      <text x="48" y="32" text-anchor="middle">Mare</text><text x="344" y="32" text-anchor="end">Laguna, fino a</text>
      <text class="forte" x="48" y="88" text-anchor="middle">38</text><text class="forte" x="344" y="88" text-anchor="end">51</text>
    </svg>${didascalia('Salinità misurata nello Stagnone (scala pratica, PSU).')}`,

  bocche:
    () => `<svg viewBox="0 0 360 104" role="img" aria-label="La Bocca Nord è larga 400 metri, la Bocca Sud quasi tre chilometri">
      <text x="4" y="16">Bocca Nord, 400 metri</text><rect class="barretta" x="4" y="24" width="48" height="16" rx="4" />
      <text x="4" y="68">Bocca Sud, quasi 3 chilometri</text><rect class="barretta" x="4" y="76" width="348" height="16" rx="4" />
    </svg>${didascalia('Larghezza delle due aperture verso il mare, in proporzione.')}`,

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
      )}</tbody></table>${didascalia('Gradi in più o in meno rispetto alla media della laguna, valore tipico di luglio e agosto.')}`;
  },

  cronologia: ({ passo }) => {
    const fatti = [
      ['800 a.C. circa', 'I Fenici si stabiliscono a Mozia'],
      ['550 a.C. circa', 'Il santuario del Kothon e la strada per Birgi'],
      ['397 a.C.', 'Dionisio di Siracusa distrugge Mozia'],
      ['Subito dopo', 'Nasce Lilibeo, oggi Marsala'],
    ];
    return `<ol class="cronologia">${fatti
      .map(
        ([quando, che], i) =>
          `<li${passo.includes(i) ? ' aria-current="true"' : ''}><b>${quando}</b><span>${che}</span></li>`,
      )
      .join('')}</ol>`;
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
