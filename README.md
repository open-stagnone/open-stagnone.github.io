# Open Stagnone

Piattaforma open source per l'analisi e il monitoraggio dello Stagnone di Marsala, per la protezione degli ecosistemi e la valorizzazione della biodiversità.

**[Apri la mappa](https://open-stagnone.github.io/)**

![Open Stagnone: la pagina iniziale con i percorsi guidati e la laguna vista dal satellite](grafica/schermata.jpg)

<sub>Satellite: Open Stagnone, contiene dati Copernicus Sentinel modificati 2026. Atolli e Mozia: ortofoto ATA 2012-2013, Regione Siciliana, CC BY 4.0, elaborata (scatti del 21 ottobre 2013). Fenicotteri: El Golli Mohamed, CC BY-SA 4.0.</sub>

## Che cosa ci trovi

- **Percorsi guidati.** Quattro racconti a tappe: gli atolli di Posidonia, dove l'acqua scalda, Mozia e il sale, chi vive qui. Ogni fatto ha la sua fonte.
- **Quattordici strati** da accendere e interrogare, elencati qui sotto.
- **467 specie** con foto libere, mesi di osservazione e categoria di rischio.
- **Tre sfondi.** Il satellite dell'estate 2026, il fondale ricavato dalla foto aerea dell'autunno 2013, dove si vedono gli atolli uno per uno, e una mappa chiara. La mappa dice sempre quale immagine stai guardando e da dove viene.
- **Dati da scaricare**, con l'indirizzo pronto da incollare in QGIS.

| Strato | Fonte | Affidabilità |
|---|---|---|
| Acqua più calda al mattino | Landsat 8 e 9, 59 passaggi, 2013–2026 | Solido |
| Acqua più calda al pomeriggio e di notte | ECOSTRESS, 38 passaggi, 2023–2026 | Esplorativo |
| Bocche della laguna | Ingrassia et al., 2024 | Posizioni indicative |
| Qualità per la balneazione, siti Natura 2000 | Agenzia europea dell'ambiente, attraverso EMODnet | Solido |
| Habitat protetti, riserva con zone A e B | Regione Siciliana | Solido |
| Mosaico della Posidonia | ISPRA, attraverso EMODnet, edizione 2025 | Solido, a scala nazionale |
| Specie osservate per quadrato | GBIF, solo licenze CC0 e CC BY | Solido, ma dipende da chi osserva |
| Saline, isole, canali, luoghi antichi | OpenStreetMap | Solido, non ufficiale |

Delle specie mostriamo elenchi e conteggi, mai le posizioni esatte, per non disturbare nidi e popolazioni fragili.

## Come contribuire

Basta anche una sola misura, se è documentata.

1. Compila la [scheda dei dati](contributi/scheda_dati.md).
2. Per le misure usa il [modello pronto](contributi/modello_misure.csv).
3. Apri una [nuova segnalazione](https://github.com/open-stagnone/open-stagnone.github.io/issues/new/choose) e allega i file.

La paternità del dato resta tua ed è sempre visibile accanto allo strato. Puoi chiedere di pubblicare solo dati aggregati, oppure dopo una certa data.

Mancano soprattutto: correnti e livelli misurati, sale e temperatura in acqua, un fondale con data e riferimento, mappe recenti della Posidonia, osservazioni sott'acqua.

## Usarlo sul proprio computer

È un sito statico: niente server, niente registrazioni, niente chiavi.

Scarica la cartella e fai doppio clic su `avvia.cmd` (serve solo Python). Su Mac o Linux: `python3 strumenti/avvia.py`.

Senza connessione restano visibili il satellite, il fondale, i nomi, tutti gli strati, i percorsi e le specie. Dalla rete arrivano soltanto la foto aerea da vicino e lo sfondo chiaro.

## Com'è fatto

| Cartella | Contenuto |
|---|---|
| `js/` | Il codice, in moduli piccoli: mappa, strati, percorsi, specie, dati |
| `dati/` | Strati, foto, tessere del satellite e del fondale, cataloghi |
| `grafica/` | Carattere, icone, immagini |
| `strumenti/` | Gli script che scaricano, preparano e controllano i dati |

**Le mappe del calore.** Per ogni passaggio estivo si tengono solo i punti d'acqua senza nuvole e si toglie la media della laguna. Così giorni diversi diventano confrontabili. Poi, per ogni punto, si prende la mediana di tutti i passaggi. Il risultato dice dove l'acqua è *di solito* più calda o più fresca, non quanti gradi ci sono in un giorno preciso. I primi 100 metri dalla riva sono esclusi, perché lì il sensore mescola acqua e terra. Il codice è in [mappe_termiche.py](strumenti/mappe_termiche.py).

**Lo sfondo "Fondale".** La foto aerea regionale è un mosaico. Sulla laguna sono una trentina di scatti, presi il 13 ottobre, il 21 ottobre e il 5 dicembre 2013 con luci diverse (giorno e ora sono nei [grafici di volo della Regione](https://map.sitr.regione.sicilia.it/gis/rest/services/grafici_volo/ATA_2013/MapServer)): sull'acqua le giunture si vedono come macchie scure dai bordi netti. Lo script trova i confini fra uno scatto e l'altro, tiene le differenze fra punti vicini dentro ogni scatto, annulla quelle attraverso le giunture e ricostruisce l'immagine (equazione di Poisson). Poi pareggia luce e contrasto, toglie la grana e assegna i colori. Serve a guardare le forme, non a misurare i colori. Il codice è in [prepara_fondale.py](strumenti/prepara_fondale.py).

## Aggiornare i dati

Gli script stanno in `strumenti/` e si lanciano in quest'ordine:

1. `scarica_osm.py`, `scarica_biodiversita.py`, `scarica_posidonia.py`, `scarica_regione.py` e `scarica_sentinel.py` prendono i dati aperti più recenti.
2. `prepara_vettori.py`, `prepara_regione.py`, `prepara_posidonia.py`, `prepara_tutele.py`, `prepara_foto.py`, `prepara_specie.py`, `prepara_sfondo.py`, `crea_velo.py` e `prepara_fondale.py` li elaborano.
3. `costruisci.py` rigenera le mappe e i cataloghi, `miniature.py` le anteprime.
4. `controlla.py` verifica che ogni strato, foto e tappa abbia fonte, licenza e file. Va lanciato sempre prima di pubblicare.

Servono Python 3.11 e i pacchetti in `strumenti/requisiti.txt`.

**Aggiungere uno strato:** le descrizioni stanno in [strati.toml](strumenti/strati.toml). Basta copiare un blocco simile e cambiare i testi, senza toccare il codice.

**Aggiungere un percorso:** i testi e le viste stanno in [percorsi.toml](strumenti/percorsi.toml).

**Cambiare la foto di una specie:** si modifica la riga in [foto_specie.csv](strumenti/foto_specie.csv).

**Aggiungere misure ricevute:** un comando controlla il file e lo mette sulla mappa.

```
python strumenti/aggiungi_misure.py misure.csv --fonte "Nome dell'ente, anno" --licenza "CC BY 4.0"
```

Lo strato compare prima solo in locale. Con `--pubblico` entra nella versione in rete. Aggiungendo `?pubblico` all'indirizzo locale si vede il sito come appare a tutti.

## Licenze

- **Codice:** MIT, vedi [LICENSE](LICENSE).
- **Dati e foto:** la licenza è scritta accanto a ogni voce e riassunta in [LICENZE.md](dati/LICENZE.md).
- **Mappa:** MapLibre GL JS, BSD a 3 clausole.
- **Carattere e icone:** Schibsted Grotesk (OFL 1.1) e Lucide (ISC).

Per citare il progetto c'è il file [CITATION.cff](CITATION.cff).
