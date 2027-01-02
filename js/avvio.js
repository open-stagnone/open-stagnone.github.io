/* Mette insieme i pezzi: prima i contenuti, poi la mappa, cosi' si legge anche se la rete e' lenta. */

import { avviaAnalisi } from './analisi.js';
import { $, ascolta, avviso } from './comuni.js';
import { avviaColori } from './colori.js';
import { avviaContrasto, azzera, leggiColori } from './contrasto.js';
import { correnti } from './correnti.js';
import { creaDati } from './dati.js';
import { avviaLingua, inInglese } from './lingua.js';
import { cambiaSfondo, creaMappa } from './mappa.js';
import { avviaPannello, vai } from './pannello.js';
import { creaElenco, inCorso, leggiPercorsi, parti } from './percorsi.js';
import { creaSchede } from './schede.js';
import { apri, avviaSpecie, seSpecie } from './specie.js';
import { leggiStato, seguiStato } from './stato.js';
import { accendi, avviaStrati, leggiCatalogo, soltanto, strato } from './strati.js';

async function avvia() {
  avviaLingua();
  avviaPannello();
  avviaSpecie();
  let catalogo;
  try {
    [catalogo] = await Promise.all([leggiCatalogo(), leggiPercorsi()]);
  } catch (errore) {
    console.error(errore);
    avviso(
      inInglese()
        ? 'Data files not found. Open the site with avvia.cmd or from a web server.'
        : 'Non trovo i dati. Apri il sito con avvia.cmd oppure da un indirizzo web.',
    );
    return;
  }
  avviaColori();
  creaSchede();
  creaDati();
  creaElenco();
  correnti.avvia();
  const inizio = leggiStato();
  if (inizio.sezione && inizio.sezione !== 'percorso') vai(inizio.sezione);
  const mappa = await creaMappa(catalogo, inizio.vista);
  avviaStrati();
  avviaContrasto();
  /* I percorsi raccontano le mappe con i loro colori: si torna alla scala fissa. */
  ascolta('percorso', () => inCorso() && azzera());
  if (inizio.sfondo) cambiaSfondo(inizio.sfondo);
  soltanto(inizio.strati || catalogo.accesi);
  if (inizio.colori) leggiColori(inizio.colori);
  avviaAnalisi(inizio.analisi, !!inizio.vista);
  if (inizio.specie) {
    await seSpecie();
    apri(inizio.specie);
  }
  if (inizio.percorso) {
    const [id, tappa] = inizio.percorso.split('.');
    parti(id, (tappa || 1) - 1);
  }
  seguiStato();
  document.body.classList.add('pronto');
  /* Le fonti si leggono all'arrivo, poi restano a un clic sul pulsante con la i. */
  setTimeout(
    () => $('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show'),
    innerWidth < 1260 ? 3500 : 7000,
  );
  window.openStagnone = { mappa, strato, accendi, soltanto };
}

avvia();
