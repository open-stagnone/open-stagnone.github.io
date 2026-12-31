# Open Stagnone

Piattaforma open source per l'analisi e il monitoraggio dello Stagnone di Marsala, per la protezione degli ecosistemi e la valorizzazione della biodiversità.

**[Apri la mappa](https://open-stagnone.github.io/)**

![Open Stagnone: la sezione Analisi, con la temperatura della laguna dal 1984 e la mappa di luglio e agosto](grafica/schermata.jpg)

<sub>Satellite: Open Stagnone, contiene dati Copernicus Sentinel modificati 2026. Temperatura: Landsat, U.S. Geological Survey, elaborazione Open Stagnone.</sub>

## Che cosa ci trovi

- **Analisi.** La temperatura superficiale dell'acqua dal 2013, da oltre duecento passaggi Landsat 8 e 9 in tutte le stagioni, aggiornata ogni settimana: per settore, per singola cella da 90 metri o come mappa dei mesi scelti, in laguna e nel mare fra Birgi e Capo Lilibeo. Ogni serie dice che cosa è normale in quel periodo dell'anno, quanto gli anni si scostano e se c'è una tendenza, con il suo intervallo. Con Landsat 5 e 7, dopo aver corretto i loro errori, la serie torna fino al 1984. Si scarica in CSV e in NetCDF. Accanto ci sono le misure fatte in acqua: sale, temperatura e ossigeno in sei punti, mese per mese nel 2024, con il confronto con il satellite e con il 2005–2006. Il ricambio, calcolato da un modello: da quanti giorni l'acqua è in laguna e quanto sale ha, mese per mese e in ogni punto, le correnti ora per ora con tre venti, e che cosa cambierebbe aprendo un passaggio. Poi la profondità di tutta la laguna e del mare vicino a riva, stimata dal satellite: quanta acqua contiene ogni settore e quanto la stima si avvicina alle misure del laser, passaggio per passaggio. Infine la riva, estate per estate dal 1984: Punta d'Alga, la lingua di sabbia che chiude la laguna a sud, e la costa esterna da Birgi a Capo Lilibeo.
- **Strati** da accendere e interrogare, elencati qui sotto. Ognuno ha una scheda breve (variabile, dato, periodo, campione, risoluzione, incertezza, verifica) e una descrizione completa da aprire. Toccando la mappa si leggono il valore, la sua incertezza e le coordinate.
- **Specie d'acqua.** Pesci, invertebrati, alghe, piante sommerse e uccelli acquatici nelle banche dati aperte, e i quadrati della laguna dove mancano osservazioni.
- **Quattro percorsi** a tappe su quello che è noto: Posidonia, temperatura, ricambio d'acqua, habitat e specie. Ogni fatto ha la sua fonte.
- **Tre sfondi.** Il satellite dell'estate 2026, il fondale ricavato dalla foto aerea dell'autunno 2013, dove si vedono gli atolli uno per uno, e una mappa chiara. La mappa dice sempre quale immagine stai guardando e da dove viene.
- **Dati da scaricare**, con l'indirizzo pronto da incollare in QGIS, la citazione pronta da copiare e una tabella che dice con quali misure indipendenti è stato confrontato ogni prodotto e quanto sbaglia. L'elenco completo è in [catalogo.csv](dati/catalogo.csv).

| Strato | Che cosa mostra | Fonte | Affidabilità |
|---|---|---|---|
| Sea Surface Temperature | La temperatura tipica in superficie, dalla laguna a Favignana, Levanzo e Trapani: mattina, pomeriggio e notte d'estate, mattina d'inverno | Landsat 8 e 9, dal 2013; ECOSTRESS, 2023–2026 | Validato la mattina, esplorativo il resto |
| Water Age | Da quanti giorni l'acqua non tocca il mare aperto | Modello Open Stagnone, 2024 | Esplorativo, con la fascia fra le ipotesi |
| Depth-Averaged Currents | Le correnti ora per ora con brezza, maestrale e scirocco | Modello Open Stagnone, tre giorni del 2024 | Esplorativo |
| In Situ Water Quality | Sale, temperatura, ossigeno e pH in sei punti, ogni mese | ARPA Sicilia, 2024 | Ufficiale |
| Sediment Resuspension | L'acqua torbida dopo il vento forte, un giorno per vento, e un giorno limpido | Sentinel-2, 2019, 2020 e 2023 | Immagini da guardare, non una misura |
| Satellite-Derived Bathymetry | La profondità della laguna, del mare vicino a riva e del largo fino a 25 metri, con Favignana e Levanzo | Sentinel-2 tarato su ICESat-2 e sui rilievi di EMODnet, 2019–2026 | Esplorativo: errore medio 13 cm in laguna, 22 cm vicino a riva, 1,3 m al largo |
| Lidar Bathymetry | La profondità lungo le tracce del laser, in laguna e fuori fino alle Egadi, e le linee dei passaggi | ICESat-2, NASA, dal 2018 | Validato, 8 cm fra date diverse in laguna, 16 fuori |
| Shoreline Change | La riva dal 1984: Punta d'Alga e la costa esterna da Birgi a Capo Lilibeo | Landsat 5, 7, 8 e 9, Sentinel-2 | Validato a Punta d'Alga, esplorativo sulla costa esterna |
| Benthic and Coastal Habitats | Habitat della direttiva europea e praterie di Posidonia | Regione Siciliana; ISPRA, attraverso EMODnet | Ufficiale |
| Species Occurrences | Specie d'acqua osservate, per quadrato | GBIF, solo licenze CC0 e CC BY | Collaborativo: dipende da chi osserva |
| Analysis Sectors | Le zone delle serie e delle tabelle | Open Stagnone | Riferimento |
| Protected Areas | Riserva con zone A e B, siti Natura 2000 | Regione Siciliana; Agenzia europea dell'ambiente | Ufficiale |
| Saltworks and Channels | Vasche delle saline, canali | OpenStreetMap | Collaborativo |

I nomi degli strati sono quelli inglesi che si usano negli articoli; accanto c'è sempre, in italiano, che cosa si vede.

**Validato** vuol dire confrontato con misure indipendenti; **esplorativo**, utile per capire e confrontare ma non per progettare; **ufficiale**, dato di un ente pubblico riportato com'è; **collaborativo**, raccolto da molte persone senza un piano di rilievo.

Delle specie mostriamo elenchi e conteggi, mai le posizioni esatte, per non disturbare nidi e popolazioni fragili.

## Come contribuire

Basta anche una sola misura, se è documentata.

1. Compila la [scheda dei dati](contributi/scheda_dati.md).
2. Per le misure usa il [modello pronto](contributi/modello_misure.csv).
3. Apri una [nuova segnalazione](https://github.com/open-stagnone/open-stagnone.github.io/issues/new/choose) e allega i file che possono essere pubblici subito.

La paternità del dato resta tua ed è sempre visibile accanto allo strato. Le segnalazioni su GitHub si leggono da tutti, allegati compresi. Se i dati si possono pubblicare solo più avanti, o solo aggregati, descrivili e basta: il file lo aggiungi quando è pronto, o già aggregato.

Mancano soprattutto: sonde fisse sul fondo che registrino temperatura, sale e ossigeno giorno e notte, correnti e livelli alle bocche, misure di profondità in acqua per controllare la mappa, mappe recenti della Posidonia, campionamenti sott'acqua.

## Usarlo sul proprio computer

È un sito statico: niente server, niente registrazioni, niente chiavi.

Scarica la cartella e fai doppio clic su `avvia.cmd` (serve solo Python). Su Mac o Linux: `python3 strumenti/avvia.py`.

Senza connessione restano visibili il satellite, il fondale, i nomi, tutti gli strati, i percorsi e le specie. Dalla rete arrivano soltanto la foto aerea da vicino e lo sfondo chiaro.

## Com'è fatto

| Cartella | Contenuto |
|---|---|
| `js/` | Il codice, in moduli piccoli: mappa, strati, analisi, ricambio, correnti, griglia, acqua, profili, riva, calcoli, grafici, percorsi, specie, dati |
| `dati/` | Strati, serie di temperatura, correnti e ricambio, misure in acqua, profondità, riva, foto, tessere del satellite e del fondale, cataloghi |
| `grafica/` | Carattere, icone, immagini |
| `strumenti/` | Gli script che scaricano, preparano e controllano i dati |
| `strumenti/modello/` | Il modello delle correnti, con le sue prove e la sua guida |
| `strumenti/storica/` | La serie di temperatura dal 1984 al 2021, con le sue prove e la sua guida |

**Le serie di temperatura.** Di ogni passaggio Landsat 8 o 9 si tengono i pixel d'acqua senza nubi, ombre e cirri, ad almeno 100 metri dalla riva, e si mediano in celle da 90 metri, vicine alla risoluzione vera del sensore termico. Un passaggio entra se si vede almeno il 70% della laguna. Si scartano le singole celle troppo fredde rispetto al loro scarto abituale, che sono bordi di nube, e i passaggi in cui mare e laguna sono insieme molto più freddi del solito, che sono nubi sottili. Il caldo eccezionale invece resta: nessuna nube scalda la misura. Il valore di un settore è la mediana delle celle ad almeno 200 metri dalla riva: più vicino, di giorno, la terra calda può alzare la misura di qualche decimo di grado.

**I settori della laguna.** Dalla versione 0.22 vengono dai dati e non da linee dritte: si parte da celle di 50 metri con la profondità dal satellite e l'età dell'acqua d'estate, si uniscono a due a due le zone vicine più simili (metodo di Ward) e se ne tengono cinque. Il confine fra Centro e Bacino sud cade da solo sulla barriera di Posidonia. La temperatura non entra nel calcolo e fa da giudice: la parte delle sue differenze che sta fra un settore e l'altro passa da 39 a 65% d'inverno, da 28 a 53% di notte, da 31 a 35% la mattina d'estate e da 50 a 49% il pomeriggio. Rifacendo tutto 48 volte, con altri mesi e con gli errori dei dati, la Soglia sud è la zona meno stabile: un punto ci resta nel 56% dei casi. Le serie della laguna intera e del mare non sono cambiate; quelle dei settori non si confrontano con i file scaricati prima. Nella serie dal 1984 la correzione dell'ora resta quella tarata sui cinque settori vecchi, cella per cella. Il codice è in [ricava_settori.py](strumenti/ricava_settori.py).

Le soglie contro le nubi sono state calcolate una volta sui passaggi dal 2013 al 2026 e stanno ferme in [soglie_temperatura.json](strumenti/soglie_temperatura.json): così ogni passaggio si giudica da solo, e aggiungerne uno non cambia quelli già pubblicati. Un velo sottile può sfuggire e abbassare la misura di un paio di gradi. I casi accertati, con confronti nell'infrarosso e con Sentinel-3, sono in [esclusioni_temperatura.csv](strumenti/esclusioni_temperatura.csv); il [registro dei passaggi](dati/temperatura/passaggi.csv) li elenca tutti, usati e scartati, con il motivo.

Il valore tipico di ogni giorno dell'anno è una curva con due armoniche; gli anni si confrontano sugli scarti da quella curva, così non conta in che giorni è passato il satellite. La tendenza è una retta sugli scarti, con un intervallo al 95% ottenuto ricampionando gli anni interi. Il satellite misura la pelle dell'acqua, con un'incertezza dichiarata di circa 3 °C per pixel: le differenze nello stesso passaggio sono più sicure dei valori assoluti. Contro le sonde calate in acqua da ARPA nel 2024, in sei punti, Landsat legge in media 0,5 °C in meno. Mese per mese la differenza tipica è di 1,5 °C: di quelle misure si conosce il mese e non il giorno. Il codice è in [prepara_temperatura.py](strumenti/prepara_temperatura.py) e in [calcoli.js](js/calcoli.js).

**La serie dal 1984.** I 390 passaggi di Landsat 5 e 7 usano le stesse celle e le stesse soglie, ma non si possono unire agli altri così come sono: verrebbe un riscaldamento di 0,8 °C per decennio, quasi tre volte quello vero. Il termometro di riferimento è una [serie europea del mare](https://doi.org/10.1038/s41597-024-03147-w) che non usa Landsat, letta in cinque mari: Marsala, Palermo, Catania, Ancona e Maiorca. Rispetto a Landsat 8 e 9, Landsat 5 legge 2,2 °C in meno dal gennaio 1988 all'ottobre 1999, da 0,4 a 1,0 negli altri anni; Landsat 7 0,3 in meno. Fra il 1999 e il 2002 lo stesso errore era stato visto con le [boe del lago Tahoe](https://doi.org/10.1109/TGRS.2004.839092); per gli anni prima la causa non è nota. Tolti questi scarti e portato tutto alla stessa ora, fra il 1984 e il 2026 la laguna si è scaldata di 0,28 °C per decennio (intervallo al 95%: da 0,14 a 0,41, compresa l'incertezza della taratura), d'estate di 0,53. Un bilancio di calore che non usa satelliti, solo aria, sole, vento e umidità di ERA5, dà 0,33 negli stessi giorni. Gli ultimi anni pesano: fermandosi al 2019 si avrebbe 0,16. Il codice e tutte le prove sono in [strumenti/storica](strumenti/storica/LEGGIMI.md). Questi file sono fermi: il lavoro automatico non li tocca.

**Le zone di mare.** Fino alla 0.24 erano quattro riquadri tracciati da noi, che coprivano meno di metà del mare vicino e lasciavano fuori la Bocca Sud. Dalla 0.25 sono cinque, vengono dai dati e arrivano alle Egadi. Di ogni punto si guarda di quanto si scosta dalla mediana del mare in inverno, primavera, estate e autunno, da 220 passaggi di Landsat 8 e 9, e si uniscono a due a due i pezzi vicini più simili (metodo di Ward). Rifacendo tutto 24 volte con gli anni ripescati a caso, resta in una zona soltanto l'acqua che ci torna almeno una volta su due. Giudicano i 390 passaggi di Landsat 5 e 7, che non hanno deciso niente: le zone spiegano l'85% delle loro differenze fra un posto e l'altro. Il codice è in [ricava_mare.py](strumenti/ricava_mare.py) e in [zone_mare.py](strumenti/zone_mare.py).

Il Mare delle Egadi è il riferimento lontano: segue la serie della NOAA, che non usa Landsat, con mezzo grado di differenza tipica. La lingua fredda davanti a Isola Lunga, fra luglio e agosto, sta di solito 1,5 °C sotto, in tutte le estati misurate dal 1984 e senza una tendenza. È più fredda quando nei tre giorni prima ha soffiato maestrale (correlazione −0,40, intervallo al 95% da −0,54 a −0,28, su 127 passaggi fra maggio e settembre dal 2016): fa pensare ad acqua profonda che risale, ma non lo dimostra. Quando è più forte, la Soglia sud tende a essere più fresca del resto della laguna (0,37, da 0,26 a 0,48).

Se un passaggio è buono lo decidono sempre la laguna e il riquadro davanti a Isola Lunga, che resta nella colonna `mare_c`: i valori della laguna, cella per cella e settore per settore, non sono cambiati. In Analisi si possono toccare tutte: celle da 90 metri in laguna e fino a tre chilometri dalla costa, quadrati da 270 più al largo, fino alle Egadi, dove l'acqua è uniforme. Dal 1984 il mare si è scaldato di 0,16–0,22 °C per decennio secondo la zona, contro 0,28 della laguna, ma che si scaldi meno con questi dati non si può affermare: se si lascia a ogni satellite un suo scarto anche fra laguna e mare, la differenza con le Egadi passa da 0,10 a 0,03 (da −0,10 a 0,16), quella con la lingua fredda da 0,12 a −0,01. Per lo stesso motivo non pubblichiamo una mappa del riscaldamento punto per punto. La prova è in [scarto_libero.py](strumenti/storica/scarto_libero.py). Fuori dalla laguna non ci sono misure in acqua con cui controllare questi numeri.

**Le schede di metodo.** Ogni prodotto ha la sua, in PDF: dati, formule, esempi svolti su punti scelti con una regola, controlli e limiti. Sono otto: [temperatura](dati/metodi/temperatura.pdf), [batimetria dal satellite](dati/metodi/batimetria.pdf), [laser](dati/metodi/laser.pdf), [correnti ed età dell'acqua](dati/metodi/correnti.pdf), [misure in acqua](dati/metodi/misure.pdf), [riva](dati/metodi/riva.pdf), [immagini dopo il vento](dati/metodi/vento.pdf) e [specie](dati/metodi/specie.pdf). Si aprono anche dal pulsante "Metodo" di ogni strato. Le stampa [schede_metodo.py](strumenti/schede_metodo.py) con i numeri dei file del sito; gli esempi li preparano [esempio_batimetria.py](strumenti/esempio_batimetria.py), [esempio_temperatura.py](strumenti/esempio_temperatura.py), [esempi.py](strumenti/modello/esempi.py) ed [esempi_schede.py](strumenti/esempi_schede.py).

**Le mappe di temperatura.** In ogni passaggio si toglie il valore mediano della laguna, così giorni diversi diventano confrontabili; poi, per ogni punto, si prende la mediana di tutti i passaggi e alla fine si rimette la temperatura tipica della laguna. Il risultato dice quanti gradi ha *di solito* l'acqua, non quanti ne aveva un giorno preciso. Dalla 0.16 il riferimento è lo stesso per la laguna e per il mare, e la mappa è una sola: prima erano due, e alla Bocca Sud restava un buco, perché i 100 metri esclusi dalla riva si toglievano anche lungo la linea che chiude la laguna, dove riva non ce n'è. I valori della laguna non sono cambiati. Dalla 0.17 le mappe arrivano a Favignana, Levanzo e Trapani, con gli stessi passaggi: nella zona di prima sono rimaste identiche. La serie nel tempo e i settori restano invece vicino alla laguna.

Ogni punto porta la sua incertezza, mezza ampiezza dell'intervallo al 95% della differenza dalla laguna: è la seconda banda dei GeoTIFF e si legge toccando la mappa. In laguna vale di solito 0,1 °C con i 59 passaggi di Landsat del mattino e circa 0,5 con la ventina di ECOSTRESS. Lo stesso conto fatto per zone intere dice che cosa si può affermare: di mattina e di pomeriggio dietro la Bocca Nord l'acqua è più calda e a sud più fresca; di notte nessuna zona si distingue dalle altre. Il codice è in [mappe_termiche.py](strumenti/mappe_termiche.py); i passaggi di ECOSTRESS li scarica [scarica_ecostress.py](strumenti/scarica_ecostress.py).

**Le misure in acqua.** ARPA Sicilia pubblica le misure delle sonde nella [relazione sulle acque di transizione](https://www.arpa.sicilia.it/disponibile-il-report-di-monitoraggio-della-acque-di-transizione-dati-2024/), dentro le figure: qui sono trascritte in [arpa_2024.csv](dati/acqua/arpa_2024.csv), 72 righe, e la media del sale torna con quella scritta da ARPA, 41,54. I valori del 2023 sono solo in un grafico senza numeri e non ci sono. Le misure del 2005–2006 vengono dalla [caratterizzazione della Regione Siciliana](https://www.regione.sicilia.it/system/files/2021-07/allegato%20ii_transizioni.pdf) e sono in [regione_2005_2006.csv](dati/acqua/regione_2005_2006.csv), con i nutrienti; i refusi corretti sono scritti nella colonna nota. Una delle vecchie stazioni cade a 29 metri da una di oggi, in mezzo agli atolli: lì le due serie si confrontano. Il codice è in [prepara_acqua.py](strumenti/prepara_acqua.py).

**Il modello delle correnti.** Da quanti giorni l'acqua è in laguna non lo misura nessuno strumento: si calcola. Il codice è in [strumenti/modello](strumenti/modello/LEGGIMI.md). Su celle di 50 metri, minuto per minuto, ricava livelli e correnti da marea, vento e attrito del fondo e sposta con l'acqua sale, calore ed età. Usa solo dati aperti: il nostro fondale, il fondale e i livelli misurati dall'[Università di Palermo](https://doi.org/10.5281/zenodo.25524111), il mareografo di Marettimo, il vento e la pioggia di Birgi, ECMWF, le boe Argo. Dentro la laguna sbaglia il livello di 1,2 centimetri in giorni mai usati per tararlo. Il sale calcolato per il 2024, confrontato con le 72 misure di ARPA, ha un errore di 1,5 psu e una correlazione di 0,90. Quelle misure sono servite anche a scartare le ipotesi che non reggono: scegliendo su metà dei mesi e provando sull'altra metà l'errore è 1,7. Di ipotesi ne restano 8, e ogni numero del sito porta la fascia fra la più bassa e la più alta. Formule, esempi svolti, prove e punti deboli sono nella [scheda di metodo](dati/metodi/correnti.pdf).

**Le profondità.** Il laser verde di ICESat-2 misura superficie e fondo lungo linee sottili. Dal prodotto ATL24 della NASA, versione 3, si tengono gli echi del fondo con fiducia di almeno 0,6 e codice di qualità normale. Gli altri codici vanno tolti: con l'acqua a specchio lo strumento vede due falsi fondi, sempre a 0,70 e 1,10 metri. Ogni punto è la mediana di almeno tre echi in 10 metri. Le profondità sono riferite al livello mediano dell'acqua in tutte le date, così giorni diversi si possono confrontare: dove le tracce si incrociano, la differenza tipica è di 8 centimetri. Dentro le praterie il laser può misurare la cima delle foglie. Il codice è in [scarica_icesat.py](strumenti/scarica_icesat.py), che chiede un account gratuito NASA Earthdata, e in [prepara_profondita.py](strumenti/prepara_profondita.py).

Fuori dalla laguna valgono le stesse regole e qualcuna in più, perché l'acqua è più profonda: si scartano i tratti con gli echi sparsi su più di un metro, quelli che non somigliano ai vicini e 110 falsi fondi, mezzo metro d'acqua in mare aperto dove il fondo sta molto più giù. Restano 2.378 tratti in 22 date, fino a 16 metri. Le linee sulla mappa mostrano le 76 date in cui il laser ha visto la superficie del mare: dove c'è la linea senza punti, il fondo non si è letto. Il codice è in [prepara_laser_fuori.py](strumenti/prepara_laser_fuori.py).

**La mappa della profondità.** Il laser misura solo lungo linee sottili; fra una e l'altra la profondità si stima dai colori di Sentinel-2. Di ogni giorno limpido si toglie la luce riflessa dalla superficie, che è quella rimasta nell'infrarosso a 1.600 nanometri, e si prende la mediana di 103 giorni fra maggio e ottobre, dal 2019 al 2026 (manca il 2022, che nel catalogo usato non c'è). Una regressione robusta sui logaritmi di cinque bande (B02 blu, B03 verde, B04 rosso, B05 red edge e B08 infrarosso vicino) dà i metri d'acqua, secondo il metodo di [Lyzenga, Malinas e Tanis, 2006](https://doi.org/10.1109/TGRS.2006.872909); i pesi li decide il laser. Il rapporto fra blu e verde, che si usa in mare, qui non basta: in laguna i due colori dicono più il tipo di fondo che la profondità. La luce della B05, red edge a 705 nanometri, si spegne invece in fretta: ogni metro d'acqua ne toglie più della metà.

L'errore si misura dove la taratura non ha guardato. Escludendo a turno zone di 2 chilometri è in media di 13 centimetri, e resta 13 escludendo un bacino intero; oltre i due metri sale a 20. Usando una metà dei giorni o l'altra la stima cambia in genere di 4 centimetri. Sotto il mezzo metro il laser non misura, quindi lì manca un controllo, e manca ancora un confronto con misure fatte in acqua. Il codice è in [scarica_sentinel_laguna.py](strumenti/scarica_sentinel_laguna.py) e in [prepara_batimetria.py](strumenti/prepara_batimetria.py): dallo scaricamento alla mappa servono pochi minuti.

**La profondità del mare vicino a riva.** Fuori dalla laguna, da Capo Lilibeo a Trapani, la ricetta cambia in quattro punti. L'orbita di Sentinel-2 usata in laguna si ferma davanti a Isola Lunga: qui serve l'altra, che ha più riflesso del sole. Il riflesso si toglie con la B11, letta ad almeno 40 metri dalla riva, e la foschia con il colore dell'acqua al largo, giorno per giorno. Alla retta sulle cinque bande si aggiunge una correzione liscia che dipende dai colori (regressione gaussiana), perché sabbia e prateria si alternano in pochi metri. E la mappa si ferma dove non torna più luce rossa dal fondo: più in là comincia la mappa al largo. Sono 13,1 chilometri quadrati, quasi tutti sotto i 4 metri. Alla Bocca Sud le due mappe facevano un gradino di 25 centimetri: lì vicino il laser dà ragione a quella del mare, che quindi entra in laguna per 400 metri e si raccorda poco a poco con l'altra.

In mare anche il laser va filtrato di più: si scartano i tratti con gli echi sparsi su più di un metro, che vengono dall'acqua torbida e non dal fondo, e quelli che non somigliano ai vicini lungo la traccia. Escludendo a turno zone di 2 chilometri l'errore medio è di 22 centimetri (RMSE 31, correlazione 0,92), escludendo passaggi interi del laser 19. Il laser stesso, dove due date si incrociano, differisce di 15. Le misure stanno quasi tutte fra mezzo metro e 3 metri e a sud di Capo Lilibeo sono pochissime. Abbiamo provato anche a separare praterie e sabbia: non lo pubblichiamo, perché le carte pubbliche con cui controllarlo non concordano fra loro. Il codice è in [scarica_batimetria_mare.py](strumenti/scarica_batimetria_mare.py) e in [prepara_batimetria_mare.py](strumenti/prepara_batimetria_mare.py).

**La profondità al largo, fino a 25 metri.** Oltre i 4 metri restano il blu e il verde, che cambiano sia con l'acqua sia con il fondo: la prateria è più scura dell'acqua profonda, la sabbia più chiara. Una formula che lega colore e profondità qui sembra buona e non lo è: sui rilievi sbaglia poco più di un metro, sulla sabbia attorno a Favignana dieci. Si usa quindi un modello dell'acqua (l'idea è di Lee e altri, 1999) che per ogni punto cerca insieme profondità, quota di sabbia e torbidità. I suoi dodici numeri sono gli stessi ovunque e si tarano su 19.090 quadrati di 100 metri che in [EMODnet](https://doi.org/10.12770/cf51df64-56f9-4a99-b1aa-36b8d7b743a1) vengono da un rilievo: Istituto Idrografico della Marina, CoNISMa e Università di Palermo. Dove i rilievi mancano EMODnet ripiega su GEBCO, che qui sbaglia di molti metri: quelle celle non si usano. Oltre i 5 metri si aggiunge la differenza media dai rilievi nei 500 metri attorno (fino alla 0.20 era un chilometro, e attorno a Favignana peggiorava la stima).

L'errore medio è di 1,3 metri fra 5 e 20 metri e di 2,4 fra 20 e 25, in riquadri di 3 chilometri esclusi a turno. Il laser, che non entra mai nella taratura, differisce in media di 77 centimetri su 311 tratti oltre i 3 metri; negli stessi punti EMODnet differisce di 2,5 metri, perché attorno alle isole è un ripiego. Oltre i 5 metri il laser vede quasi solo la sabbia: sulle praterie profonde manca un controllo indipendente. I confronti sono in [laser_largo.csv](dati/profondita/laser_largo.csv), il codice in [prepara_batimetria_largo.py](strumenti/prepara_batimetria_largo.py).

**La mappa completa.** Laguna, riva e largo si vedono insieme come una mappa sola, con le isobate ogni 5 metri; la scelta "Laguna e costa" mostra solo la laguna e il mare vicino a riva, con i colori distesi su 3 metri. In ogni punto vale la stima più precisa: vicino a riva, poi laguna, poi largo, dove i valori sono arrotondati a 5 centimetri. I tre pezzi si scaricano anche separati. Il codice è in [unisci_batimetria.py](strumenti/unisci_batimetria.py).

**I colori e il daltonismo.** Le scale sono state provate simulando protanopia, deuteranopia e tritanopia ([Machado e altri, 2009](https://doi.org/10.1109/TVCG.2009.113)). Temperatura, età dell'acqua, sale e specie si leggono già con i colori di sempre; effetti delle aperture, habitat e zone della riserva hanno colori scelti apposta. "Colorblind", il pulsante con l'occhio, cambia il resto: profondità e laser dal giallo al viola scuro (viridis, con la luminosità che cala sempre), anni della riva dal blu al giallo, giallo al posto del rosa nei grafici. È una serie sola per tutti e tre i tipi. I valori e i file non cambiano. La tabella dei colori è in [strati.toml](strumenti/strati.toml), il codice in [colori.js](js/colori.js).

**Il contrasto.** Le mappe di temperatura, età dell'acqua e profondità si aprono con una scala fissa, l'unica con cui due zone si confrontano a occhio. "Adatta alla zona" la tende sui valori inquadrati, scartando il 2% più basso e il 2% più alto, oppure la equalizza: un colore ogni tanto di celle. Cambiano solo i colori, non i valori né i file; la legenda lo scrive e mostra i nuovi numeri. Fa tutto il browser, in [contrasto.js](js/contrasto.js). Le immagini dopo il vento restano fuori: hanno la stessa scala proprio per confrontarle.

**La riva a Punta d'Alga.** Di ogni estate dal 1984 si prende la mediana dei giorni limpidi fra giugno e settembre: da Landsat fino al 2015, da Sentinel-2 dal 2016. La riva è dove l'infrarosso vicino passa una soglia, perché l'acqua lo assorbe e la sabbia lo riflette. La soglia di Sentinel-2 ritrova la riva tracciata sulla foto aerea del 3 luglio 2019; quella di Landsat dà la stessa riva di Sentinel-2 nelle undici estati in cui ci sono tutti e due, con 2 metri di differenza media. Lo spostamento si misura sulla riva verso il mare, in sette tagli da ovest a est.

Fra il 2005 e il 2026 la lingua di sabbia si è spostata di 315 metri verso il mare aperto. Il passo si è dimezzato: 20,5 metri all'anno fino al 2015 circa (intervallo al 95%: da 18,8 a 21,5), 10 dopo (da 9,3 a 10,9). Fra il 1990 e il 2002 la sua metà nord non emergeva: lo confermano la foto aerea del luglio 1997 e la linea di costa ISPRA tracciata su quella del 1999.

Il controllo più severo sono 21 immagini satellitari con dettagli di 2 metri, fra il 2003 e il 2026, misurate a parte: la differenza tipica è di 3 metri, la massima di 20, nel 2003. Fra il 2006 e il 2026 danno 295 metri contro 290, e lo stesso cambio di passo. Hanno licenza commerciale: qui ci sono solo le misure, in [controllo_2m.csv](dati/riva/controllo_2m.csv). Due foto aeree che non sono servite a scegliere le soglie danno una differenza media di 5 metri (ISPRA, 2005) e di 9 (Regione Siciliana, 2007-2008). Con soglie più basse o più alte lo spostamento resta fra 311 e 330 metri. La Bocca Nord, misurata allo stesso modo, è ferma. Il codice è in [scarica_riva.py](strumenti/scarica_riva.py) e in [prepara_riva.py](strumenti/prepara_riva.py).

**La riva esterna.** Da Birgi a Capo Lilibeo, un taglio attraverso la riva ogni 50 metri. La serie è tutta Landsat, così lo strumento non cambia a metà; Sentinel-2, dal 2016, serve da controllo. Qui una soglia uguale per tutti non andava bene: le spiagge scure o strette risultavano 10–13 metri più indietro delle foto aeree, e lo spostamento veniva gonfiato. La riva è quindi dove l'infrarosso vicino arriva a metà fra l'acqua e la spiaggia di quel punto. Lo scarto che in un'estate è uguale per tutti si misura sulla costa rocciosa, che non si muove, e si toglie. In ogni punto vale la mediana di sette tagli; lo spostamento è la differenza fra le ultime cinque estati e le prime cinque.

La regola per dire che la riva avanza o arretra è stata scritta prima di vedere i risultati: almeno 10 metri, una tendenza che si distingue da zero e lo stesso verso sulle foto aeree. Dieci chilometri su diciassette sono fermi. Si muove il lato mare di Isola Lunga, che ha circa 14 ettari di spiaggia in più del 1984–1988 (fra 12 e 18 secondo le estati): a nord-ovest un cordone di sabbia è sparito nel 2010 e poi si è riformato, più a sud la spiaggia avanza. Lo spostamento fra il 1999 e il 2019 differisce di solito di 3 metri da quello delle rive tracciate da ISPRA (correlazione 0,96); sulla costa rocciosa nove punti su dieci restano entro 4 metri. Nelle carte IGM attorno al 1950, che sulla costa rocciosa sbagliano fino a 20 metri, il cordone non c'è e la riva lì è circa 110 metri più indietro che nel 1984–1988. Il satellite non distingue la sabbia dalle foglie morte di Posidonia, e da dove arrivi la sabbia qui non è misurato. Il codice è in [scarica_costa.py](strumenti/scarica_costa.py) e in [prepara_costa.py](strumenti/prepara_costa.py).

**L'acqua dopo il vento forte.** Cinque immagini di Sentinel-2, una per vento, e un giorno limpido, tutte con la stessa scala di colori. Si disegna solo l'acqua, con una scala pensata per lei: con quella che serve per la terra la laguna sembra scura anche quando il fondo si vede. Il riflesso della superficie, letto nella B11, è stato tolto. L'area è quella delle mappe di temperatura, da Birgi a Capo Lilibeo: ogni immagine unisce le due tessere dello stesso passaggio che la coprono. Il giorno limpido, il 26 marzo 2023, è quello in cui il fondo si legge meglio fra 112 giorni sereni. I giorni sono in [burrasche.csv](strumenti/burrasche.csv), con il nome esatto dell'immagine; il vento è la media più alta di sei ore nei tre giorni prima, misurata all'aeroporto di Birgi. Sono immagini, non una misura: abbiamo provato a ricavarne la torbidità, e il calcolo riconosce i giorni più torbidi ma non supera tutte le prove fissate prima di cominciare, quindi non lo pubblichiamo. Il codice è in [prepara_burrasche.py](strumenti/prepara_burrasche.py).

**Le specie d'acqua.** Per gli uccelli valgono le famiglie che Wetlands International considera acquatiche nel censimento mondiale; per tutto il resto le specie che il registro [WoRMS](https://www.marinespecies.org) indica come marine o salmastre. Il codice è in [prepara_specie.py](strumenti/prepara_specie.py).

**Lo sfondo "Fondale".** La foto aerea regionale è un mosaico. Sulla laguna sono una trentina di scatti, presi il 13 ottobre, il 21 ottobre e il 5 dicembre 2013 con luci diverse (giorno e ora sono nei [grafici di volo della Regione](https://map.sitr.regione.sicilia.it/gis/rest/services/grafici_volo/ATA_2013/MapServer)): sull'acqua le giunture si vedono come macchie scure dai bordi netti. Lo script trova i confini fra uno scatto e l'altro, tiene le differenze fra punti vicini dentro ogni scatto, annulla quelle attraverso le giunture e ricostruisce l'immagine (equazione di Poisson). Poi pareggia luce e contrasto, toglie la grana e assegna i colori. Serve a guardare le forme, non a misurare i colori. Il codice è in [prepara_fondale.py](strumenti/prepara_fondale.py).

## La serie di temperatura si aggiorna da sola

[![Esito dell'ultimo aggiornamento](https://github.com/open-stagnone/open-stagnone.github.io/actions/workflows/temperatura.yml/badge.svg)](https://github.com/open-stagnone/open-stagnone.github.io/actions/workflows/temperatura.yml)

Ogni lunedì mattina GitHub lancia [aggiorna_temperatura.py](strumenti/aggiorna_temperatura.py), secondo le istruzioni in [temperatura.yml](.github/workflows/temperatura.yml):

1. cerca nell'archivio i passaggi Landsat usciti dall'ultima volta e scarica solo quelli;
2. li giudica con le stesse soglie di tutti gli altri e li aggiunge alla serie, o li segna nel registro come scartati;
3. se serve rifà la mappa della stagione, poi i cataloghi e i numeri citati nei testi;
4. lancia `controlla.py`. Se qualcosa non torna si ferma: il sito resta com'è e arriva un'email a chi gestisce il deposito.

I valori già pubblicati non cambiano, e il lavoro automatico può toccare soltanto i file della temperatura. Per lanciarlo a mano: **Actions**, **Temperatura**, **Run workflow**. Con "prova" rilegge gli ultimi quattro passaggi come se fossero nuovi, controlla che i valori tornino uguali e non pubblica niente.

**Togliere un passaggio sbagliato:** si aggiunge una riga a [esclusioni_temperatura.csv](strumenti/esclusioni_temperatura.csv), per tutto il passaggio o solo per il mare, con il motivo. Sparisce al prossimo aggiornamento.

Prima di modificare i file sul proprio computer conviene un `git pull`: nel frattempo può essere arrivato un aggiornamento.

## Aggiornare i dati

Gli script stanno in `strumenti/` e si lanciano in quest'ordine:

1. `scarica_landsat.py`, `scarica_ecostress.py`, `scarica_icesat.py`, `scarica_osm.py`, `scarica_biodiversita.py`, `scarica_posidonia.py`, `scarica_regione.py`, `scarica_sentinel.py`, `scarica_sentinel_laguna.py`, `scarica_batimetria_mare.py`, `scarica_riva.py` e `scarica_costa.py` prendono i dati aperti più recenti.
2. `prepara_vettori.py`, `prepara_temperatura.py`, `mappe_termiche.py`, `prepara_acqua.py`, `prepara_profondita.py`, `prepara_batimetria.py`, `prepara_batimetria_mare.py`, `prepara_batimetria_largo.py`, `unisci_batimetria.py`, `prepara_regione.py`, `prepara_posidonia.py`, `prepara_tutele.py`, `prepara_foto.py`, `prepara_specie.py`, `prepara_sfondo.py`, `crea_velo.py`, `prepara_fondale.py`, `prepara_riva.py`, `prepara_costa.py` e `prepara_burrasche.py` li elaborano.
3. `costruisci.py` rigenera le mappe e i cataloghi, `miniature.py` le anteprime.
4. `controlla.py` verifica che ogni strato, foto e tappa abbia fonte, licenza e file. Va lanciato sempre prima di pubblicare.

Servono Python 3.11 e i pacchetti in `strumenti/requisiti.txt`; solo per `scarica_icesat.py`, `scarica_ecostress.py` e `scarica_batimetria_mare.py` anche h5py, requests e un account gratuito NASA Earthdata. Le versioni esatte usate dal lavoro automatico sono in `strumenti/vincoli.txt`. La linea di costa sta ferma in `strumenti/costa.geojson` e, per il mare più lontano, in `strumenti/costa_larga.geojson`: si rifanno con `costa.py`.

**Aggiungere i passaggi nuovi alla serie di temperatura:** `aggiorna_temperatura.py` fa tutto in meno di un minuto. **Rifarla da capo:** `scarica_landsat.py`, `prepara_temperatura.py`, `mappe_termiche.py` e `costruisci.py`, circa tre minuti; il risultato è identico.

**Rifare il modello delle correnti:** si fa a parte, con la guida in [strumenti/modello](strumenti/modello/LEGGIMI.md). Servono un ambiente con numba e circa due ore. Il lavoro automatico del lunedì non lo tocca.

**Rifare la serie dal 1984:** anche questa si fa a parte, con la guida in [strumenti/storica](strumenti/storica/LEGGIMI.md). Serve circa mezz'ora, quasi tutta per scaricare.

**Aggiungere uno strato:** le descrizioni stanno in [strati.toml](strumenti/strati.toml). Basta copiare un blocco simile e cambiare i testi, senza toccare il codice.

**Aggiungere un percorso:** i testi e le viste stanno in [percorsi.toml](strumenti/percorsi.toml).

**Cambiare la foto di una specie:** si modifica la riga in [foto_specie.csv](strumenti/foto_specie.csv).

**Aggiungere misure ricevute:** un comando controlla il file e lo mette sulla mappa.

```
python strumenti/aggiungi_misure.py misure.csv --fonte "Nome dell'ente, anno" --licenza "CC BY 4.0"
```

Ogni grandezza in ogni unità diventa uno strato. Valori presi a profondità diverse nello stesso punto restano separati. Se lo stesso nome compare in due posti a più di 100 metri, il comando si ferma e lo dice. Lo strato nasce "da confermare"; dopo un controllo con altri dati si alza con `--stato`.

Lo strato compare prima solo in locale. Con `--pubblico` entra nella versione in rete. Aggiungendo `?pubblico` all'indirizzo locale si vede il sito come appare a tutti.

## Licenze

- **Codice:** MIT, vedi [LICENSE](LICENSE).
- **Dati e foto:** la licenza è scritta accanto a ogni voce e riassunta in [LICENZE.md](dati/LICENZE.md).
- **Mappa:** MapLibre GL JS, BSD a 3 clausole.
- **Carattere e icone:** Schibsted Grotesk (OFL 1.1) e Lucide (ISC).

Per citare il progetto c'è il file [CITATION.cff](CITATION.cff).
