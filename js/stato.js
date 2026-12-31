/* Lo stato della pagina sta nell'indirizzo: copiandolo si ritrova la stessa vista. */

import { $$, ascolta } from './comuni.js';
import { statoColori } from './contrasto.js';
import { statoAnalisi } from './analisi.js';
import { mappa, sfondo } from './mappa.js';
import { sezione, vai } from './pannello.js';
import { esci, inCorso, parti } from './percorsi.js';
import { apri, chiudi, specieAperta } from './specie.js';
import { accesi, soltanto, strato } from './strati.js';

/* I settori di prima: due in laguna fino alla 0.21, oggi nel Centro; quattro in mare fino alla 0.24. */
const DI_PRIMA = {
  atolli: 'centro',
  est: 'centro',
  mare: 'lingua',
  mare_nord: 'nord_fuori',
  mare_sud: 'lingua',
  largo: 'lingua',
};

export function leggiStato() {
  const testo = decodeURIComponent(location.hash.slice(1));
  if (!testo) return {};
  /* Gli indirizzi della prima versione avevano soltanto gli strati: #ingressi,praterie */
  if (!testo.includes('=')) {
    const strati = testo.split(',').filter(strato);
    return strati.length ? { strati, sezione: 'strati' } : {};
  }
  const q = new URLSearchParams(location.hash.slice(1)),
    vista = q.get('vista')?.split(',').map(Number);
  return {
    sezione: q.get('sezione') || undefined,
    strati: q.has('strati') ? q.get('strati').split(',').filter(strato) : undefined,
    sfondo: ['mappa', 'fondale'].includes(q.get('sfondo')) ? q.get('sfondo') : undefined,
    vista: vista?.length === 3 && vista.every(Number.isFinite) ? vista : undefined,
    colori: q.get('colori') || undefined,
    percorso: q.get('percorso') || undefined,
    specie: q.get('specie') || undefined,
    analisi: Object.fromEntries(
      ['che', 'dal', 'dove', 'misura', 'mesi', 'anno', 'grandezza', 'punto', 'mese', 'mostra', 'giorno', 'opera', 'profilo', 'estate', 'riva', 'taglio'].map(
        (k) => [k, (k === 'dove' && DI_PRIMA[q.get(k)]) || q.get(k) || undefined],
      ),
    ),
  };
}

/* Indietro del browser: chiude la scheda, il percorso o la sezione invece di uscire dal sito. Gli spostamenti sulla mappa
   e gli strati accesi aggiornano solo l'indirizzo, senza aggiungere passi. */
let attesa,
  dove = null;

function scrivi() {
  clearTimeout(attesa);
  attesa = setTimeout(() => {
    const parti = [],
      metti = (nome, valore) => valore && parti.push(`${nome}=${encodeURIComponent(valore).replace(/%2C/g, ',')}`);
    if (inCorso()) metti('percorso', inCorso());
    else {
      if (sezione !== 'esplora') metti('sezione', sezione);
      if (sezione === 'specie') metti('specie', specieAperta());
      if (sezione === 'analisi') Object.entries(statoAnalisi()).forEach(([k, v]) => metti(k, v));
      else {
        parti.push(`strati=${[...accesi].join(',')}`);
        metti('colori', statoColori());
      }
      if (sfondo !== 'satellite') metti('sfondo', sfondo);
      const { lng, lat } = mappa.getCenter();
      metti('vista', `${lng.toFixed(4)},${lat.toFixed(4)},${mappa.getZoom().toFixed(2)}`);
    }
    const qui = inCorso()?.split('.')[0] || `${sezione} ${(sezione === 'specie' && specieAperta()) || ''}`,
      nuovo = dove !== null && qui !== dove;
    dove = qui;
    history[nuovo ? 'pushState' : 'replaceState'](null, '', `#${parti.join('&')}`);
    const titolo = $$('#contenuto h1').find((h) => h.offsetParent)?.textContent;
    document.title =
      titolo && titolo !== 'Open Stagnone'
        ? `${titolo} · Open Stagnone`
        : 'Open Stagnone: mappe e dati aperti sullo Stagnone di Marsala';
  }, 250);
}

function torna() {
  const s = leggiStato();
  dove = null; // il passo c'e' gia': si riscrive, non si aggiunge
  if (s.percorso) {
    const [id, tappa] = s.percorso.split('.');
    return parti(id, (tappa || 1) - 1);
  }
  if (inCorso()) esci(false);
  vai(s.sezione || 'esplora');
  if (s.specie) apri(s.specie);
  else if (specieAperta()) chiudi();
  if (s.strati) soltanto(s.strati);
}

export function seguiStato() {
  for (const nome of ['strati', 'sfondo', 'colori', 'percorso', 'specie', 'stato']) ascolta(nome, scrivi);
  mappa.on('moveend', scrivi);
  addEventListener('popstate', torna);
  scrivi();
}
