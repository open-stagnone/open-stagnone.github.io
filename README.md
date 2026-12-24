# Open Stagnone

Piattaforma open source per l'analisi e il monitoraggio dello Stagnone di Marsala, per la protezione degli ecosistemi e la valorizzazione della biodiversità.

**[Apri la mappa](https://giovanninocera.github.io/open-stagnone/)**

![Open Stagnone: le praterie di Posidonia dello Stagnone viste dal satellite](anteprima.jpg)

<sub>Praterie: ISPRA attraverso EMODnet. Sfondo: EOxCloudless di EOX IT Services GmbH, dati Copernicus Sentinel modificati 2016.</sub>

## Che cosa contiene

| Strato | Fonte | Affidabilità |
|---|---|---|
| Acqua più calda al mattino | Landsat 8 e 9, 59 passaggi, 2013–2026 | Solido |
| Acqua più calda al pomeriggio e di notte | ECOSTRESS, 38 passaggi, 2023–2026 | Esplorativo |
| Praterie di Posidonia | ISPRA, attraverso EMODnet, edizione 2025 | Solido, a scala nazionale |
| Specie osservate, 467 | GBIF, solo licenze CC0 e CC BY | Solido, ma dipende da chi osserva |
| Siti Natura 2000, qualità per la balneazione | Agenzia europea dell'ambiente, attraverso EMODnet | Solido |
| Riserva, saline, isole, canali, siti antichi | OpenStreetMap | Solido, non ufficiale |
| Bocche della laguna | Ingrassia et al., 2024 | Posizioni indicative |

Ogni strato dichiara nel sito la fonte, il periodo, la licenza e i suoi limiti. Quasi tutti si possono scaricare.

Delle specie mostriamo elenchi e conteggi, mai le posizioni esatte, per non disturbare nidi e popolazioni fragili.

## Come contribuire

Basta anche una sola misura, se è documentata.

1. Compila la [scheda dei dati](contributi/scheda_dati.md).
2. Per le misure usa il [modello pronto](contributi/modello_misure.csv).
3. Apri una [nuova segnalazione](https://github.com/giovanninocera/open-stagnone/issues/new/choose) e allega i file.

La paternità del dato resta tua ed è sempre visibile accanto allo strato. Puoi chiedere di pubblicare solo dati aggregati, oppure dopo una certa data.

Mancano soprattutto: correnti e livelli misurati, sale e temperatura in acqua, un fondale con data e riferimento, mappe recenti della Posidonia, osservazioni sott'acqua.

## Usarlo sul proprio computer

È un sito statico: niente server, niente registrazioni, niente chiavi.

Scarica la cartella e fai doppio clic su `avvia.cmd` (serve solo Python). Su Mac o Linux: `python3 strumenti/avvia.py`.

Lo sfondo della mappa arriva da internet. Senza connessione restano visibili tutti gli strati.

## Come sono fatte le mappe del calore

Per ogni passaggio estivo si tengono solo i punti d'acqua senza nuvole e si toglie la media della laguna. Così giorni diversi diventano confrontabili. Poi, per ogni punto, si prende la mediana di tutti i passaggi.

Il risultato dice dove l'acqua è *di solito* più calda o più fresca, non quanti gradi ci sono in un giorno preciso. I primi 100 metri dalla riva sono esclusi, perché lì il sensore mescola acqua e terra. Il codice è in [mappe_termiche.py](strumenti/mappe_termiche.py).

## Aggiornare i dati

Gli script stanno in `strumenti/` e si lanciano in quest'ordine:

1. `scarica_osm.py`, `scarica_biodiversita.py` e `scarica_posidonia.py` prendono i dati aperti più recenti.
2. `prepara_vettori.py`, `prepara_specie.py`, `prepara_posidonia.py` e `prepara_tutele.py` li elaborano.
3. `costruisci.py` rigenera le mappe e il catalogo.
4. `controlla.py` verifica che ogni strato abbia fonte, licenza e limiti. Va lanciato sempre prima di pubblicare.

Servono Python 3.11 e i pacchetti in `strumenti/requisiti.txt`.

**Aggiungere uno strato:** le descrizioni stanno in [strati.toml](strumenti/strati.toml). Basta copiare un blocco simile e cambiare i testi, senza toccare il codice.

**Aggiungere misure ricevute:** un comando controlla il file e lo mette sulla mappa.

```
python strumenti/aggiungi_misure.py misure.csv --fonte "Nome dell'ente, anno" --licenza "CC BY 4.0"
```

Lo strato compare prima solo in locale. Con `--pubblico` entra nella versione in rete. Aggiungendo `?pubblico` all'indirizzo locale si vede il sito come appare a tutti.

## Licenze

- **Codice:** MIT, vedi [LICENSE](LICENSE).
- **Dati:** la licenza è scritta accanto a ogni strato e riassunta in [LICENZE.md](dati/LICENZE.md).
- **Mappa:** MapLibre GL JS, BSD a 3 clausole.

Per citare il progetto c'è il file [CITATION.cff](CITATION.cff).
