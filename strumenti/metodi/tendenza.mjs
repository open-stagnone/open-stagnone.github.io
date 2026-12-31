/* La tendenza con lo stesso codice della sezione Analisi (js/calcoli.js), per la scheda di metodo della temperatura.
   Legge da standard input { giorni, anni, decenni, valori, errori } e scrive stima, zero e intervallo al 95%. */

import { ciclo, tendenza } from '../../js/calcoli.js';

let testo = '';
for await (const pezzo of process.stdin) testo += pezzo;
const { giorni, anni, decenni, valori, errori } = JSON.parse(testo),
  atteso = ciclo(giorni, valori),
  scarti = valori.map((v, i) => v - atteso(giorni[i]));
process.stdout.write(JSON.stringify({ ...tendenza(decenni, anni, scarti, errori), scarti }));
