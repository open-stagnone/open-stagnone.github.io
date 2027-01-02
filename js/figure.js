/* Le figure dei percorsi guidati: disegni semplici e in scala, per dare un corpo ai numeri del testo. */

import { esc, leggi, num } from './comuni.js';
import {
  INIZIALI_MESI,
  INIZIALI_MESI_EN,
  campo,
  dataItToEn,
  inInglese,
  traduciAcquaPunto,
  traduciHabitatNome,
  traduciSpecieAutore,
  traduciSpecieGruppo,
} from './lingua.js';

const didascalia = (testo) => `<figcaption>${testo}</figcaption>`;
const mesiIniziali = () => (inInglese() ? INIZIALI_MESI_EN : INIZIALI_MESI);
const GIORNATA_LUOGHI_EN = {
  'Dietro la Bocca Nord': 'Behind Bocca Nord',
  Atolli: 'Atolls',
  'Bocca Sud': 'Bocca Sud',
};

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
  bacini: () => {
    const en = inInglese();
    return `<svg viewBox="0 0 360 128" role="img" aria-label="${
      en
        ? 'Northern basin: 14 square kilometres, 1 metre deep. Southern basin: 6 square kilometres, 2 metres deep'
        : 'Bacino nord: 14 chilometri quadrati, profondo un metro. Bacino sud: 6 chilometri quadrati, profondo due metri'
    }">
      <path class="acqua" d="M4 34H242V70H4z" /><path class="acqua fonda" d="M242 34H356V106H242z" />
      <path class="onda" d="M4 34q10-5 20 0t20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 20 0 12 0" />
      <text x="4" y="18">${en ? 'Northern basin, 14 km²' : 'Bacino nord, 14 km²'}</text><text x="356" y="18" text-anchor="end">${en ? 'Southern basin, 6 km²' : 'Bacino sud, 6 km²'}</text>
      <text class="dentro" x="123" y="57" text-anchor="middle">${en ? '1 metre' : '1 metro'}</text><text class="dentro" x="299" y="75" text-anchor="middle">${en ? '2 metres' : '2 metri'}</text>
    </svg>${didascalia(
      en
        ? 'Surface area and average depth of the two basins, drawn to scale.'
        : 'Superficie e profondità media dei due bacini, in proporzione.',
    )}`;
  },

  /* Un metro vale 4 punti: atolli e pixel sono nella stessa scala. */
  pixel: () => {
    const en = inInglese();
    return `<svg viewBox="0 0 360 150" role="img" aria-label="${
      en
        ? 'A large atoll is 30 metres across, a small one 10. A Landsat pixel is 30 metres wide, a Sentinel-2 pixel 10'
        : 'Un atollo grande misura 30 metri, uno piccolo 10. Un pixel di Landsat è largo 30 metri, uno di Sentinel-2 10'
    }">
      <circle class="atollo" cx="64" cy="64" r="57" /><circle class="atollo" cx="152" cy="101" r="17" />
      <rect class="quadro" x="186" y="4" width="120" height="120" /><rect class="quadro" x="318" y="84" width="40" height="40" />
      <text x="64" y="69" text-anchor="middle">30 m</text><text x="152" y="144" text-anchor="middle">10 m</text>
      <text x="246" y="61" text-anchor="middle">Landsat</text><text x="246" y="79" text-anchor="middle">30 m</text>
      <text x="338" y="76" text-anchor="middle">10 m</text><text x="359" y="144" text-anchor="end">Sentinel-2</text>
    </svg>${didascalia(
      en
        ? 'A large and a small atoll beside the pixels of the two satellites, at the same scale.'
        : 'Un atollo grande e uno piccolo accanto ai pixel dei due satelliti, nella stessa scala.',
    )}`;
  },

  /* Un punto vale 8,3 metri in larghezza e un centimetro in profondita': 830 volte piu' alta che larga. */
  bocche: () => {
    const en = inInglese();
    return `<svg viewBox="0 0 360 212" role="img" aria-label="${
      en
        ? 'Bocca Nord is 400 metres wide and 30 centimetres deep. Bocca Sud is 2.9 kilometres wide and up to 1.5 metres deep'
        : 'La Bocca Nord è larga 400 metri e profonda 30 centimetri. La Bocca Sud è larga 2,9 chilometri e profonda fino a un metro e mezzo'
    }">
      <text x="4" y="14">Bocca Nord, 400 m × ${num(0.3, 2)} m</text><path class="onda" d="M4 24h48" /><path class="acqua" d="M4 24H52V54H4z" />
      <text x="4" y="82">Bocca Sud, ${num(2900)} m × 1–${num(1.5, 1)} m</text><path class="acqua fonda" d="M4 92H354V192L300 222H80L4 192z" clip-path="inset(0 0 10px 0)" /><path class="onda" d="M4 92H354" />
    </svg>${didascalia(
      en
        ? 'Cross-section of the two sea inlets, at the same scale. Vertical scale is exaggerated.'
        : 'Sezione delle due aperture verso il mare, nella stessa scala. L’altezza è esagerata.',
    )}`;
  },

  giornata: (figura) => {
    const en = inInglese(),
      valori = campo(figura, 'valori'),
      { colonna } = figura,
      momenti = en ? ['Morning', 'Afternoon', 'Night'] : ['Mattina', 'Pomeriggio', 'Notte'],
      segno = (x) => {
        const z = num(0, 1);
        const s = num(x, 1);
        return `${s === z || s === `−${z}` ? '' : x > 0 ? '+' : ''}${s.replace(`−${z}`, z)}`;
      };
    return `<table class="giornata"><thead><tr><td></td>${momenti
      .map((m, i) => `<th scope="col"${i === colonna ? ' class="ora"' : ''}>${m}</th>`)
      .join('')}</tr></thead><tbody>${valori
      .map(
        ([luogo, ...v]) =>
          `<tr><th scope="row">${esc(en ? GIORNATA_LUOGHI_EN[luogo] || luogo : luogo)}</th>${v
            .map(([x, basso, alto], i) => {
              const c = tinta(x, 2),
                scuro = c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11 < 140,
                incerto = basso <= 0 && alto >= 0,
                colori = incerto ? '' : ` style="background:rgb(${c});color:${scuro ? '#fff' : '#0a2c33'}"`;
              return `<td${i === colonna ? ' class="ora"' : ''}><span${incerto ? ' class="incerto"' : ''}${colori}>${segno(x)}<small>${segno(basso)} … ${segno(alto)}</small></span></td>`;
            })
            .join('')}</tr>`,
      )
      .join('')}</tbody></table>${didascalia(
      en
        ? 'Degrees above or below the lagoon median in July and August. Below, the 95% confidence interval. Grey cells are indistinguishable from zero.'
        : 'Gradi in più o in meno rispetto al valore mediano della laguna, in luglio e agosto. Sotto, l’intervallo al 95%. In grigio i valori che non si distinguono da zero.',
    )}`;
  },

  /* La temperatura tipica di ogni mese, laguna e mare: si vede quanto la laguna amplifica le stagioni. */
  annata: ({ valori: { laguna, mare } }) => {
    const en = inInglese(),
      x = (i) => 34 + i * 27.6,
      y = (v) => 14 + (32 - v) * 6.4,
      linea = (v) => v.map((t, i) => `${x(i).toFixed(1)} ${y(t).toFixed(1)}`).join('L'),
      mesi = mesiIniziali();
    return `<svg viewBox="0 0 360 172" role="img" aria-label="${
      en ? 'Temperature month by month. Lagoon' : 'Temperatura mese per mese. Laguna'
    }: ${laguna.map((v) => num(v, 1)).join(', ')}. ${en ? 'Sea' : 'Mare'}: ${mare.map((v) => num(v, 1)).join(', ')}">
      ${[10, 20, 30].map((v) => `<path class="asse" d="M30 ${y(v)}H352" /><text class="piccolo" x="22" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join('')}
      <path class="tra" d="M${linea(laguna)}L${[...mare]
        .map((t, i) => [t, i])
        .reverse()
        .map(([t, i]) => `${x(i).toFixed(1)} ${y(t).toFixed(1)}`)
        .join('L')}Z" />
      <path class="linea mare" d="M${linea(mare)}" /><path class="linea laguna" d="M${linea(laguna)}" />
      <text class="di-laguna" x="${x(4) + 2}" y="${y(laguna[4]) - 8}" text-anchor="end">${en ? 'Lagoon' : 'Laguna'}</text><text class="di-mare" x="${x(6) + 6}" y="${y(mare[6]) + 24}">${en ? 'Sea' : 'Mare'}</text>
      ${mesi.map((m, i) => `<text class="piccolo" x="${x(i)}" y="170" text-anchor="middle">${m}</text>`).join('')}
    </svg>${didascalia(
      en
        ? 'Median surface temperature of each month, in °C, mid-morning.'
        : 'Temperatura superficiale mediana di ogni mese, in gradi, a metà mattina.',
    )}`;
  },

  /* Il mare a nord e la lingua fredda mese per mese: lo zero e' il Mare delle Egadi. */
  fuori: ({ valori: { nord, lingua } }) => {
    const en = inInglese(),
      x = (i) => 40 + i * 27,
      y = (v) => 34 - v * 64,
      linea = (v) => v.map((t, i) => `${x(i).toFixed(1)} ${y(t).toFixed(1)}`).join('L'),
      mesi = mesiIniziali(),
      detti = (v) => v.map((t) => num(t, 1)).join(', ');
    return `<svg viewBox="0 0 360 172" role="img" aria-label="${
      en
        ? `Degrees above or below the Egadi Sea, month by month. Northern sea: ${detti(nord)}. Cold tongue: ${detti(lingua)}`
        : `Gradi in più o in meno del Mare delle Egadi, mese per mese. Mare a nord: ${detti(nord)}. Lingua fredda: ${detti(lingua)}`
    }">
      ${[0, -0.5, -1, -1.5].map((v) => `<path class="asse" d="M36 ${y(v)}H346" /><text class="piccolo" x="30" y="${y(v) + 4.5}" text-anchor="end">${num(v, v ? 1 : 0)}</text>`).join('')}
      <path class="linea laguna" d="M${linea(nord)}" /><path class="linea mare" d="M${linea(lingua)}" />
      <text class="di-laguna" x="${x(9) - 4}" y="${y(0) - 9}" text-anchor="middle">${en ? 'Northern sea' : 'Mare a nord'}</text><text class="di-mare" x="${x(4) + 12}" y="${y(-1.25)}" text-anchor="end">${en ? 'Cold tongue' : 'Lingua fredda'}</text>
      ${mesi.map((m, i) => `<text class="piccolo" x="${x(i)}" y="168" text-anchor="middle">${m}</text>`).join('')}
    </svg>${didascalia(
      en
        ? 'Degrees above or below the Egadi Sea, mid-morning. Monthly median since 1984.'
        : 'Gradi in più o in meno rispetto al Mare delle Egadi, a metà mattina. Mediana di ogni mese dal 1984.',
    )}`;
  },

  /* Due immagini dello stesso posto, una sull'altra: il cursore sposta il confine. Lo muove percorsi.js. */
  confronto: ({ prima, dopo }) => {
    const en = inInglese(),
      t1 = campo(prima, 'testo') === prima.testo && en ? dataItToEn(prima.testo) : campo(prima, 'testo'),
      t2 = campo(dopo, 'testo') === dopo.testo && en ? dataItToEn(dopo.testo) : campo(dopo, 'testo');
    return `<div class="confronto">
      <img src="${esc(prima.file)}" alt="${esc(t1)}" /><img src="${esc(dopo.file)}" alt="${esc(t2)}" />
      <span>${esc(t1)}</span><span>${esc(t2)}</span><i aria-hidden="true"></i>
      <input type="range" min="0" max="100" value="50" aria-label="${
        en
          ? `Slide to compare: ${esc(t1)} on the left, ${esc(t2)} on the right`
          : `Sposta il confine: a sinistra ${esc(t1)}, a destra ${esc(t2)}`
      }" />
    </div>${didascalia(
      en
        ? 'Drag to compare the same water on the two days. Same colour scale, same satellite.'
        : 'Trascina per confrontare la stessa acqua nei due giorni. Stessi colori, stesso satellite.',
    )}`;
  },

  /* Una barra per anno, sopra o sotto il valore tipico, con i colori delle mappe del calore. La linea e' la tendenza. */
  decenni: ({ valori: { anni, retta } }) => {
    const en = inInglese(),
      passo = 322 / anni.length,
      x = (i) => 34 + i * passo,
      y = (v) => 76 - v * 34,
      colore = (v) => `rgb(${tinta(Math.sign(v) * Math.max(0.7, Math.abs(v)), 1.6)})`,
      [primo, ultimo] = [anni[0][0], anni.at(-1)[0]];
    return `<svg viewBox="0 0 360 166" role="img" aria-label="${
      en
        ? `Departure of each year from typical temperature, ${primo} to ${ultimo}: ${anni.map(([a, v]) => `${a} ${num(v, 1)}`).join(', ')}. Trend goes from ${num(retta[0], 1)} to ${num(retta[1], 1)} degrees`
        : `Scarto di ogni anno dal valore tipico, dal ${primo} al ${ultimo}: ${anni.map(([a, v]) => `${a} ${num(v, 1)}`).join(', ')}. La tendenza va da ${num(retta[0], 1)} a ${num(retta[1], 1)} gradi`
    }">
      ${[1, 0, -1].map((v) => `<path class="asse" d="M34 ${y(v)}H356" /><text class="piccolo" x="27" y="${y(v) + 4.5}" text-anchor="end">${v > 0 ? '+' : ''}${num(v)}</text>`).join('')}
      ${anni.map(([a, v], i) => `<rect x="${(x(i) + 0.8).toFixed(1)}" y="${Math.min(y(v), y(0)).toFixed(1)}" width="${(passo - 1.6).toFixed(1)}" height="${Math.max(1, Math.abs(y(v) - y(0))).toFixed(1)}" rx="1.5" fill="${colore(v)}" />`).join('')}
      <path class="linea tendenza" d="M${x(0.5).toFixed(1)} ${y(retta[0]).toFixed(1)}L${x(anni.length - 0.5).toFixed(1)} ${y(retta[1]).toFixed(1)}" />
      ${anni
        .map(([a], i) => [a, i])
        .filter(([a]) => a % 10 === 0)
        .map(([a, i]) => `<text class="piccolo" x="${x(i + 0.5).toFixed(1)}" y="162" text-anchor="middle">${a}</text>`)
        .join('')}
    </svg>${didascalia(
      en
        ? 'Degrees each year departs from the typical temperature for those days of the year, in the lagoon. The line is the trend.'
        : 'Di quanti gradi ogni anno si scosta dal valore tipico degli stessi giorni, in laguna. La linea è la tendenza.',
    )}`;
  },

  /* Il sale in mezzo agli atolli, mese per mese: linea piena oggi, tratteggiata vent'anni prima, azzurra il mare aperto. */
  sale: ({ valori: { oggi, prima, mare, anni } }) => {
    const en = inInglese(),
      x = (i) => 34 + i * 27.6,
      y = (v) => 16 + (52 - v) * 9,
      linea = (v) => v.map((t, i) => `${x(i).toFixed(1)} ${y(t).toFixed(1)}`).join('L'),
      mesi = mesiIniziali(),
      detti = (v) => v.map((t) => num(t, 1)).join(', ');
    return `<svg viewBox="0 0 360 182" role="img" aria-label="${
      en
        ? `Salinity among the atolls, month by month. In ${anni[1]}: ${detti(oggi)}. In ${anni[0]}: ${detti(prima)}. Open sea stays around ${mare}`
        : `Salinità fra gli atolli mese per mese. Nel ${anni[1]}: ${detti(oggi)}. Nel ${anni[0]}: ${detti(prima)}. Il mare aperto resta attorno a ${mare}`
    }">
      ${[40, 45, 50].map((v) => `<path class="asse" d="M30 ${y(v)}H352" /><text class="piccolo" x="22" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join('')}
      <path class="linea mare" d="M30 ${y(mare)}H352" /><text class="di-mare" x="352" y="${y(mare) + 17}" text-anchor="end">${en ? 'Open sea' : 'Mare aperto'}</text>
      <path class="linea prima" d="M${linea(prima)}" /><path class="linea laguna" d="M${linea(oggi)}" />
      ${mesi.map((m, i) => `<text class="piccolo" x="${x(i)}" y="180" text-anchor="middle">${m}</text>`).join('')}
    </svg>${didascalia(
      en
        ? `Salinity among the atolls, roughly grams of salt per kilogram of water. Solid line ${anni[1]}, dashed ${anni[0]}.`
        : `Salinità in mezzo agli atolli, circa grammi di sale per chilo d’acqua. Linea piena ${anni[1]}, tratteggiata ${anni[0]}.`,
    )}`;
  },

  /* Il sale nei sei punti di ARPA, da nord a sud: d'inverno e' uguale dappertutto, d'estate no. */
  salepunti: (figura) => {
    const en = inInglese(),
      valori = campo(figura, 'valori'),
      colori = [
        [253, 240, 213],
        [246, 207, 142],
        [227, 154, 75],
        [181, 96, 42],
        [107, 45, 19],
      ],
      tinge = (v) => {
        const x = Math.max(0, Math.min(1, (v - 37) / 14)) * 4,
          i = Math.min(3, Math.floor(x));
        return colori[i].map((n, k) => Math.round(n + (colori[i + 1][k] - n) * (x - i)));
      };
    return `<table class="giornata"><thead><tr><td></td>${(en ? ['January', 'July', 'October'] : ['Gennaio', 'Luglio', 'Ottobre'])
      .map((m) => `<th scope="col">${m}</th>`)
      .join('')}</tr></thead><tbody>${valori
      .map(
        ([luogo, ...v]) =>
          `<tr><th scope="row">${esc(traduciAcquaPunto({ nome: luogo }).nome)}</th>${v
            .map((x) => {
              const c = tinge(x),
                scuro = c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11 < 140;
              return `<td><span style="background:rgb(${c});color:${scuro ? '#fff' : '#0a2c33'}">${num(x, 1)}</span></td>`;
            })
            .join('')}</tr>`,
      )
      .join('')}</tbody></table>${didascalia(
      en
        ? 'Salinity measured in 2024, from north to south: roughly grams of salt per kilogram of water.'
        : 'Salinità misurata nel 2024, da nord a sud: circa grammi di sale per chilo d’acqua.',
    )}`;
  },

  /* Il fondo attraverso la barriera: la linea e' la mediana di tutte le date, la fascia tiene otto misure su dieci. */
  scalino: ({ valori: { righe, date } }) => {
    const en = inInglese(),
      x = (m) => 190 + m * 0.162,
      y = (p) => 26 + p * 46,
      linea = (k, da = righe) => da.map((r) => `${x(r[0]).toFixed(1)} ${y(r[k]).toFixed(1)}`).join('L');
    return `<svg viewBox="0 0 360 192" role="img" aria-label="${
      en
        ? 'From south to north the seabed rises from about 2.5 metres to less than 1 metre on the barrier, then stays around 1 metre'
        : 'Da sud a nord il fondo sale da circa due metri e mezzo a meno di uno sulla barriera, poi resta attorno a un metro'
    }">
      <path class="acqua" d="M${x(righe[0][0])} 26H${x(righe.at(-1)[0])}V${y(righe.at(-1)[1])}L${linea(1, [...righe].reverse())}Z" />
      ${[1, 2].map((v) => `<path class="asse" d="M26 ${y(v)}H354" /><text class="piccolo" x="18" y="${y(v) + 4}" text-anchor="end">${v} m</text>`).join('')}
      <path class="tra" d="M${linea(2)}L${linea(3, [...righe].reverse())}Z" /><path class="linea laguna" d="M${linea(1)}" />
      <path class="onda" d="M${x(righe[0][0])} 26H${x(righe.at(-1)[0])}" />
      <text class="nome" x="190" y="14" text-anchor="middle">${en ? 'Barrier' : 'Barriera'}</text>
      <text x="30" y="14">${en ? 'South basin' : 'Bacino sud'}</text><text x="354" y="14" text-anchor="end">${en ? 'North basin' : 'Bacino nord'}</text>
      ${[-1000, -500, 0, 500, 1000].map((m) => `<text class="piccolo" x="${x(m)}" y="184" text-anchor="${m === -1000 ? 'start' : m === 1000 ? 'end' : 'middle'}">${m ? `${num(Math.abs(m))} m` : '0'}</text>`).join('')}
    </svg>${didascalia(
      en
        ? `Seabed measured by the ICESat-2 laser across ${date} dates. The shaded band covers eight out of ten measurements. Vertical scale is exaggerated.`
        : `Il fondo misurato dal laser ICESat-2 in ${date} date. La fascia contiene otto misure su dieci. L’altezza è esagerata.`,
    )}`;
  },

  /* Dove stava la lingua di sabbia ogni estate, vista di lato: la linea e' la riva verso il mare. */
  lingua: ({ valori: { estati, interrotta } }) => {
    const en = inInglese(),
      [primo, ultimo] = [estati[0][0], estati.at(-1)[0]],
      x = (a) => 8 + ((a - primo) / (ultimo - primo)) * 344,
      y = (v) => 26 + (215 - v) * 0.3,
      linea = (t, sotto = 0) => t.map(([a, s, l]) => `${x(a).toFixed(1)} ${y(s - sotto * l).toFixed(1)}`).join('L'),
      tratti = [estati.filter((e) => e[0] < interrotta[0]), estati.filter((e) => e[0] > interrotta[1])];
    return `<svg viewBox="0 0 360 158" role="img" aria-label="${
      en
        ? `From ${tratti[1][0][0]} to ${ultimo} the sand spit migrates seaward and narrows from 2017. Between ${interrotta[0]} and ${interrotta[1]} it was breached`
        : `Dal ${tratti[1][0][0]} al ${ultimo} la lingua di sabbia si sposta verso il mare aperto e dal 2017 si restringe. Fra il ${interrotta[0]} e il ${interrotta[1]} era interrotta`
    }">
      ${tratti.map((t) => `<path class="sabbia" d="M${linea(t)}L${linea([...t].reverse(), 1)}Z" /><path class="linea laguna" d="M${linea(t)}" />`).join('')}
      <text x="8" y="14">${en ? 'Open sea' : 'Mare aperto'}</text><text x="8" y="136">${en ? 'Lagoon' : 'Laguna'}</text>
      <text x="${x((interrotta[0] + interrotta[1]) / 2)}" y="84" text-anchor="middle">${en ? 'Breached' : 'Interrotta'}</text>
      ${[primo, 2003, 2015, ultimo].map((a, i, t) => `<text class="piccolo" x="${x(a)}" y="155" text-anchor="${i ? (i === t.length - 1 ? 'end' : 'middle') : 'start'}">${a}</text>`).join('')}
    </svg>${didascalia(
      en
        ? 'Position and width of dry sand, summer by summer.'
        : 'La posizione e la larghezza della sabbia asciutta, estate per estate.',
    )}`;
  },

  /* Quanta spiaggia in piu' o in meno sul lato mare di Isola Lunga: il cordone a nord-ovest e tutto il resto piu' a sud. */
  cordone: ({ valori: { dal, cordone, a_sud: sud } }) => {
    const en = inInglese(),
      x = (i) => 34 + (i / (cordone.length - 1)) * 318,
      y = (v) => 100 - v * 5,
      linea = (v) => v.map((ha, i) => `${x(i).toFixed(1)} ${y(ha).toFixed(1)}`).join('L'),
      alto = cordone.indexOf(Math.max(...cordone)),
      basso = cordone.indexOf(Math.min(...cordone));
    return `<svg viewBox="0 0 360 158" role="img" aria-label="${
      en
        ? `Hectares of beach gained or lost relative to 1984–1988. The spit reaches +${num(cordone[alto], 1)} in ${dal + alto} and drops to −${num(Math.abs(cordone[basso]), 1)} in ${dal + basso}; today it is ${num(cordone.at(-1), 1)}. Farther south the beach grows up to +${num(sud.at(-1), 1)}`
        : `Ettari di spiaggia in più o in meno del 1984–1988. Il cordone arriva a +${num(cordone[alto], 1)} nel ${dal + alto} e scende a −${num(Math.abs(cordone[basso]), 1)} nel ${dal + basso}; oggi è a ${num(cordone.at(-1), 1)}. Più a sud la spiaggia cresce fino a +${num(sud.at(-1), 1)}`
    }">
      ${[15, 10, 5, 0].map((v) => `<path class="asse" d="M30 ${y(v)}H352" /><text class="piccolo" x="24" y="${y(v) + 4.5}" text-anchor="end">${v ? '+' : ''}${v}</text>`).join('')}
      <path class="linea mare" d="M${linea(sud)}" /><path class="linea laguna" d="M${linea(cordone)}" />
      <text class="di-laguna" x="${x(15)}" y="${y(7.6)}" text-anchor="middle">${en ? 'Spit' : 'Cordone'}</text><text class="di-mare" x="${x(33)}" y="${y(12.6)}" text-anchor="end">${en ? 'Farther south' : 'Più a sud'}</text>
      ${[1984, 1995, 2010, 2026].map((a, i) => `<text class="piccolo" x="${x(a - dal)}" y="153" text-anchor="${['start', 'middle', 'middle', 'end'][i]}">${a}</text>`).join('')}
    </svg>${didascalia(
      en
        ? 'Hectares of beach gained or lost compared with 1984–1988, summer by summer.'
        : 'Ettari di spiaggia in più o in meno rispetto al 1984–1988, estate per estate.',
    )}`;
  },

  ettari: (figura) => {
    const en = inInglese(),
      valori = campo(figura, 'valori'),
      alto = Math.max(...valori.map((v) => v[1]));
    return `<ul class="ettari">${valori
      .map(
        ([nome, ha, colore]) =>
          `<li><span>${esc(traduciHabitatNome(nome))}</span><i><b style="width:${Math.max(1, (ha / alto) * 100)}%;background:${esc(colore)}"></b></i><em>${num(ha)}</em></li>`,
      )
      .join('')}</ul>${didascalia(
      en
        ? 'Hectares of each habitat in the Regione Siciliana map.'
        : 'Ettari di ogni ambiente nella carta della Regione.',
    )}`;
  },

  gruppi: (figura) => {
    const en = inInglese(),
      valori = campo(figura, 'valori'),
      alto = Math.max(...valori.map((v) => v[1]));
    return `<ul class="ettari">${valori
      .map(
        ([nome, quante]) =>
          `<li><span>${esc(traduciSpecieGruppo(nome))}</span><i><b style="width:${Math.max(1, (quante / alto) * 100)}%"></b></i><em>${num(quante)}</em></li>`,
      )
      .join('')}</ul>${didascalia(
      en
        ? 'Aquatic species in open observations, by group.'
        : 'Specie d’acqua nelle osservazioni aperte, per gruppo.',
    )}`;
  },

  specie: async ({ latini }) => {
    const en = inInglese(),
      tutte = await leggi('dati/specie.json'),
      scelte = latini.map((l) => tutte.find((s) => s.latino === l)).filter((s) => s?.foto);
    return `<div class="quattro">${scelte
      .map(
        (s) =>
          `<button data-specie-aperta="${esc(s.latino)}"><img src="dati/foto/${esc(s.foto[0])}" width="480" height="360" alt="" /><span>${esc(en ? s.nome_en || s.latino : s.nome || s.latino)}</span></button>`,
      )
      .join('')}</div>${didascalia(
      `${en ? 'Photos' : 'Foto'}: ${scelte.map((s) => esc(traduciSpecieAutore(s.foto[1]))).join(', ')}. ${
        en ? 'Licences on each species sheet.' : 'Licenze nella scheda di ogni specie.'
      }`,
    )}`;
  },

  immagine: (figura) =>
    `<img src="${esc(figura.file)}" alt="" />${didascalia(esc(campo(figura, 'testo')))}`,
};

export const disegna = async (figura) => (figura && FIGURE[figura.tipo] ? await FIGURE[figura.tipo](figura) : '');
