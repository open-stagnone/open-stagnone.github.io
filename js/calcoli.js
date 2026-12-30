/* I calcoli dell'analisi: quantili, ciclo medio dell'anno, tendenza con il suo intervallo, mappa dei mesi scelti. */

/* Come numpy: fra due valori ordinati si interpola. */
export function quantile(ordinati, q) {
  const p = (ordinati.length - 1) * q,
    i = Math.floor(p),
    dopo = ordinati[Math.min(i + 1, ordinati.length - 1)];
  return ordinati[i] + (dopo - ordinati[i]) * (p - i);
}
export const ordina = (valori) => Float64Array.from(valori).sort();
export const mediana = (valori) => quantile(ordina(valori), 0.5);

/* Il ciclo dell'anno con due armoniche: una descrive l'estate e l'inverno, l'altra quanto sono asimmetrici. */
const onde = (giorno) => {
  const w = (2 * Math.PI * (giorno + 1)) / 365.25;
  return [1, Math.cos(w), Math.sin(w), Math.cos(2 * w), Math.sin(2 * w)];
};

/* Sistema lineare piccolo, per eliminazione con scambio di righe. */
function risolvi(matrice, noti) {
  const n = noti.length,
    m = matrice.map((riga, i) => [...riga, noti[i]]);
  for (let c = 0; c < n; c++) {
    let p = c;
    for (let r = c + 1; r < n; r++) if (Math.abs(m[r][c]) > Math.abs(m[p][c])) p = r;
    [m[c], m[p]] = [m[p], m[c]];
    for (let r = 0; r < n; r++) {
      if (r === c) continue;
      const f = m[r][c] / m[c][c];
      for (let k = c; k <= n; k++) m[r][k] -= f * m[c][k];
    }
  }
  return m.map((riga, i) => riga[n] / riga[i]);
}

/* Minimi quadrati: restituisce il valore atteso in ogni giorno dell'anno, da 0 a 364. */
export function ciclo(giorni, valori) {
  const n = onde(0).length,
    a = Array.from({ length: n }, () => new Array(n).fill(0)),
    b = new Array(n).fill(0);
  giorni.forEach((g, i) => {
    const x = onde(g);
    for (let r = 0; r < n; r++) {
      b[r] += x[r] * valori[i];
      for (let c = 0; c < n; c++) a[r][c] += x[r] * x[c];
    }
  });
  const coefficienti = risolvi(a, b);
  return (giorno) => onde(giorno).reduce((s, x, i) => s + x * coefficienti[i], 0);
}

/* Che cosa e' normale in ogni periodo dell'anno: gli scarti dal ciclo nei venti giorni prima e dopo. */
export function fascia(giorni, scarti, atteso, passo = 5, finestra = 20) {
  const uscita = [];
  for (let g = 0; g <= 365; g += passo) {
    const vicini = scarti.filter((_, i) => {
      const d = Math.abs(giorni[i] - g);
      return Math.min(d, 365 - d) <= finestra;
    });
    if (vicini.length < 6) continue;
    const s = ordina(vicini),
      centro = atteso(g);
    uscita.push({
      giorno: g,
      basso: centro + quantile(s, 0.1),
      mezzo: centro + quantile(s, 0.5),
      alto: centro + quantile(s, 0.9),
      quanti: vicini.length,
    });
  }
  return uscita;
}

/* Numeri casuali sempre uguali: lo stesso dato da' sempre lo stesso intervallo. */
function dadi(seme) {
  return () => {
    seme = (seme + 0x6d2b79f5) | 0;
    let t = Math.imul(seme ^ (seme >>> 15), 1 | seme);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/* Gradi per decennio, con l'intervallo al 95%. Si ricampionano gli anni interi, perche' i passaggi dello stesso anno si
   somigliano e contarli come indipendenti darebbe un intervallo troppo stretto. Se la taratura dei satelliti e' incerta,
   "errori" dice di quanto puo' sbagliare ogni passaggio in ognuna delle prove di taratura: ogni ricampionamento ne usa una. */
export function tendenza(decenni, anni, scarti, errori = null, prove = 2000) {
  const somme = (valori) => {
    const perAnno = new Map();
    anni.forEach((a, i) => {
      const s = perAnno.get(a) || [0, 0, 0, 0, 0],
        t = decenni[i],
        y = valori[i];
      [1, t, y, t * t, t * y].forEach((v, k) => (s[k] += v));
      perAnno.set(a, s);
    });
    return [...perAnno.values()];
  };
  const blocchi = somme(scarti);
  if (blocchi.length < 8 || scarti.length < 24) return null;
  const retta = (scelti) => {
    const [n, t, y, tt, ty] = scelti.reduce((s, b) => s.map((v, k) => v + b[k]), [0, 0, 0, 0, 0]),
      pendenza = (n * ty - t * y) / (n * tt - t * t);
    return [pendenza, (y - pendenza * t) / n];
  };
  const caso = dadi(7),
    varianti = errori ? errori.map((e) => somme(scarti.map((y, i) => y - e[i]))) : [blocchi],
    tiri = Array.from({ length: prove }, (_, k) => {
      const v = varianti[k % varianti.length];
      return retta(v.map(() => v[Math.floor(caso() * v.length)]))[0];
    }),
    s = ordina(tiri.filter(Number.isFinite)),
    [stima, zero] = retta(blocchi);
  return { stima, zero, basso: quantile(s, 0.025), alto: quantile(s, 0.975) };
}

/* Per ogni cella la mediana, sui passaggi scelti, della differenza dal valore della laguna. Il cubo e' in decimi di
   grado, un passaggio dopo l'altro. */
export function mappaDeiMesi(cubo, celle, scelti, laguna, vuoto = -32768) {
  const uscita = new Float32Array(celle).fill(NaN),
    deposito = new Float64Array(scelti.length),
    minimo = Math.max(4, 0.3 * scelti.length);
  for (let c = 0; c < celle; c++) {
    let n = 0;
    for (const p of scelti) {
      const v = cubo[p * celle + c];
      if (v !== vuoto && laguna[p] !== null) deposito[n++] = v / 10 - laguna[p];
    }
    if (n >= minimo) uscita[c] = quantile(deposito.subarray(0, n).sort(), 0.5);
  }
  return uscita;
}

/* Da longitudine e latitudine WGS 84 a est e nord in UTM 33N (EPSG:32633): serie di Krueger, errore sotto il millimetro. */
export function utm(lng, lat) {
  const f = 1 / 298.257223563,
    n = f / (2 - f),
    raggio = (0.9996 * 6378137 * (1 + n ** 2 / 4 + n ** 4 / 64)) / (1 + n),
    serie = [
      n / 2 - (2 / 3) * n ** 2 + (5 / 16) * n ** 3,
      (13 / 48) * n ** 2 - (3 / 5) * n ** 3,
      (61 / 240) * n ** 3,
    ],
    e = (2 * Math.sqrt(n)) / (1 + n),
    seno = Math.sin((lat * Math.PI) / 180),
    l = ((lng - 15) * Math.PI) / 180,
    t = Math.sinh(Math.atanh(seno) - e * Math.atanh(e * seno)),
    x = Math.atan2(t, Math.cos(l)),
    y = Math.atanh(Math.sin(l) / Math.hypot(1, t));
  const somma = (a, b, inizio) =>
    serie.reduce((s, k, i) => s + k * a(2 * (i + 1) * x) * b(2 * (i + 1) * y), inizio);
  return [500000 + raggio * somma(Math.cos, Math.sinh, y), raggio * somma(Math.sin, Math.cosh, x)];
}

/* Da un valore alla sua posizione sulla scala, da 0 a 1. Con le soglie i gradini non sono tutti uguali: tre metri d'acqua
   bassa occupano piu' spazio di dieci metri al largo. */
export function posto(v, { intervallo, soglie }) {
  const [basso, alto] = intervallo;
  if (!soglie) return Math.max(0, Math.min(1, (v - basso) / (alto - basso)));
  const k = Math.max(0, Math.min(soglie.length - 2, soglie.findLastIndex((s) => v >= s)));
  return Math.max(0, Math.min(1, (k + (v - soglie[k]) / (soglie[k + 1] - soglie[k])) / (soglie.length - 1)));
}
