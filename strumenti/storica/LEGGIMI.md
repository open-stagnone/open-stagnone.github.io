# La temperatura della laguna dal 1984

Porta i passaggi di Landsat 5 e 7 sulla stessa scala e alla stessa ora di Landsat 8 e 9, così la serie comincia nel 1984 invece che nel 2013. Usa soltanto dati aperti.

**Stato: esplorativo.** La tendenza regge a tutte le prove che abbiamo fatto, ma dipende da una correzione grande, spiegata qui sotto.

## Il risultato

Fra il 1984 e il 2026, su 610 passaggi, la laguna si è scaldata di **0,28 °C per decennio** (intervallo al 95%: da 0,14 a 0,41).

| Che cosa | °C per decennio | Intervallo al 95% |
|---|---|---|
| Laguna, tutto l'anno | +0,28 | da 0,14 a 0,41 |
| Laguna, da giugno ad agosto | +0,53 | da 0,34 a 0,71 |
| Laguna, da settembre a novembre | +0,17 | da −0,05 a 0,36 |
| Laguna, da dicembre a febbraio | +0,15 | da −0,18 a 0,53 |
| Laguna, da marzo a maggio | +0,06 | da −0,20 a 0,31 |
| Mare delle Egadi, tutto l'anno | +0,22 | da 0,09 a 0,34 |
| Lingua fredda, tutto l'anno | +0,18 | da 0,07 a 0,28 |
| Laguna meno Mare delle Egadi (vedi sotto: non regge alla prova più severa) | +0,10 | da 0,03 a 0,16 |
| Bilancio di calore senza satelliti, stessi giorni | +0,33 | da 0,19 a 0,47 |

Il bilancio di calore è un testimone indipendente: calcola quanto si sarebbe scaldata una colonna d'acqua profonda come la laguna, solo con aria, sole, vento e umidità di ERA5. Non entra in nessuna correzione.

## L'errore di Landsat 5

I satelliti non leggono gli stessi gradi. Il termometro di riferimento è la [serie europea del mare](https://doi.org/10.1038/s41597-024-03147-w) (ESA SST CCI), che non usa Landsat. Il confronto si fa in cinque punti di mare: davanti a Marsala, Palermo, Catania, Ancona e Maiorca. Questi sono gli scarti da Landsat 8 e 9:

| Satellite e periodo | Scarto, °C | Passaggi usati |
|---|---|---|
| Landsat 5, 1984–1987 | −0,70 ± 0,10 | 34 |
| Landsat 5, 1988–1999 | −2,19 ± 0,08 | 101 |
| Landsat 5, 1999–2002 | −1,03 ± 0,11 | 11 |
| Landsat 5, 2003–2011 | −0,39 ± 0,08 | 49 |
| Landsat 7 | −0,34 ± 0,06 | 195 |

Le date dei cambi, 6 gennaio 1988 e 12 ottobre 1999, sono quelle che spiegano meglio i cinque mari. Il calo dopo il 1999 è lo stesso misurato con le [boe del lago Tahoe](https://doi.org/10.1109/TGRS.2004.839092). Per gli anni fra il 1988 e il 1999 non abbiamo trovato l'errore descritto altrove, e la causa non è nota. Si vede anche ripartendo dalla radiazione misurata dal satellite, quindi non viene solo dalla correzione dell'atmosfera.

**Unendo i satelliti così come sono si otterrebbe +0,8 °C per decennio: quasi tre volte il valore corretto.**

## Le prove di tenuta

Ogni riga cambia una scelta sola.

| Prova | Tutto l'anno | Estate |
|---|---|---|
| Riferimento | 0,28 | 0,53 |
| Scarto dei satelliti uguale in ogni stagione | 0,30 | 0,58 |
| Taratura con i soli quattro mari lontani | 0,32 | 0,59 |
| Taratura con il solo mare di Marsala | 0,27 | 0,49 |
| Taratura sulla serie NOAA invece di quella europea | 0,33 | 0,57 |
| Senza correggere l'ora | 0,34 | 0,59 |
| Con il doppio della correzione dell'ora | 0,23 | 0,47 |
| Senza Landsat 5 del 1988–1999 | 0,33 | 0,63 |
| Senza Landsat 5 del 1984–1987 | 0,27 | 0,50 |
| Senza Landsat 7 | 0,32 | 0,57 |
| Altro metodo per l'atmosfera ([Ermida et al., 2020](https://doi.org/10.3390/rs12091471)) | 0,24 | 0,46 |
| Fino al 2023 | 0,23 | 0,49 |
| Fino al 2019 | 0,16 | 0,38 |
| Dal 1990 | 0,30 | 0,52 |
| Dal 2000 | 0,37 | 0,64 |
| Un valore per anno, pendenza di Theil e Sen | 0,33 | |

Il metodo conta poco, gli anni scelti contano di più: gli ultimi sono stati molto caldi.

### La prova più severa

La taratura toglie a ogni satellite lo stesso scarto in laguna e in mare. Ma se un satellite vede fra laguna e mare un contrasto un po' diverso dagli altri, per l'ora di passaggio o per il sensore, quel salto diventa una tendenza finta. Lasciando a ogni satellite uno scarto suo anche fra laguna e mare, la tendenza si legge solo dentro la vita di ciascuno e negli anni in cui due passano insieme:

| | Come sopra | Con lo scarto libero |
|---|---|---|
| Laguna meno fascia costiera | +0,10 (da 0,03 a 0,17) | +0,07 (da −0,04 a 0,20) |
| Laguna meno mare a nord | +0,15 (da 0,06 a 0,23) | +0,09 (da −0,03 a 0,23) |
| Laguna meno lingua fredda | +0,12 (da 0,03 a 0,21) | −0,01 (da −0,16 a 0,15) |
| Laguna meno Mare delle Egadi | +0,10 (da 0,03 a 0,16) | +0,03 (da −0,10 a 0,16) |

La stessa prova rifà anche la tendenza della laguna: quella tarata del mare più la differenza libera. Con il Mare delle Egadi viene +0,24 (da 0,07 a 0,40), con la lingua fredda +0,16 (da −0,01 a 0,36), con il riquadro davanti a Isola Lunga, usato fino alla 0.24, +0,14 (da −0,03 a 0,31).

Quindi non si può dire che il mare si scaldi meno della laguna, e la tendenza della laguna letta solo dai satelliti è meno sicura di quanto dica il primo intervallo. A sostenere il valore più alto resta il bilancio di calore, che dai satelliti non dipende. Il codice è in `scarto_libero.py` e usa soltanto le tabelle pubblicate.

## Come si fa

1. Di ogni passaggio di qualità migliore sulla traccia 190/034 si prendono le stesse celle da 90 metri, con le stesse distanze dalla riva e le stesse soglie contro le nubi della serie dal 2013: 418 buoni su 751.
2. Si tolgono 13 passaggi arrivati più di un'ora e dieci prima di Landsat 8 e 9, e 15 in cui il mare è oltre 2,5 gradi più freddo di quanto dice la serie europea: è un velo di nubi. Ne restano 390.
3. Si aggiunge il calore che manca per arrivare alle 9:50 UTC, da zero a mezzo grado, con la curva del mattino del [modello delle correnti](../modello/LEGGIMI.md), mese per mese e settore per settore.
4. Si toglie lo scarto della tabella. Con la stagione cambia di tre decimi in più o in meno, allo stesso modo per tutti i satelliti vecchi.
5. La tendenza è una retta sugli scarti dal ciclo dell'anno. L'intervallo ripesca gli anni interi e, ogni volta, anche la taratura.

I valori di Landsat 8 e 9 non cambiano. Il sensore di Landsat 5 vedeva quadrati di 120 metri invece di 100, ma vicino a riva non legge più caldo degli altri.

## Come si lancia

Servono i pacchetti di `strumenti/requisiti.txt`; solo per `bilancio.py` anche numba. In tutto circa mezz'ora, quasi tutta per scaricare.

```
python scarica.py          # i ritagli di Landsat 5 e 7, 105 MB
python mare.py             # il mare davanti a Marsala, serie europea e NOAA
python aria.py             # aria, sole, vento, umidità e vapore da ERA5
python leggi.py            # le celle, con le soglie della serie dal 2013
python ore.py              # l'ora di passaggio e il mare di quel giorno
python bilancio.py         # il testimone senza satelliti
python altri_mari.py 5 && python altri_mari.py 789
python serie.py            # taratura, serie corretta e tendenze
python radianza.py && python ricalcolo.py   # solo per la prova con l'altro metodo
python tenuta.py           # le prove della tabella
python scarto_libero.py    # la prova più severa, dalle tabelle pubblicate
python esporta.py          # scrive dati/temperatura
```

`mattino.csv` viene dal modello delle correnti e si rifà con `mattino.py`. `ingressi/` e `risultati/` si creano da soli e non stanno nel repository.

## Fonti

Landsat 5, 7, 8 e 9, U.S. Geological Survey, dall'archivio Microsoft Planetary Computer. ESA SST CCI versione 3, dal CEDA. CoralTemp, NOAA Coral Reef Watch, dal server PacIOOS. ERA5, Copernicus ed ECMWF, attraverso Open-Meteo.
