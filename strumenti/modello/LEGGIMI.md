# Il modello delle correnti dello Stagnone

Calcola come si muove l'acqua, da quanti giorni è in laguna e quanto sale ha. Usa soltanto dati aperti e gira su un computer normale: un anno in circa cinque minuti.

**Stato: esplorativo.** Serve a capire e a confrontare, non a progettare opere né a navigare.

## Che cosa calcola

- **Livelli e correnti**, minuto per minuto, su celle di 50 metri: acque basse mediate sulla verticale, con marea, vento e attrito del fondo. Ogni cella ricorda i 25 quadrati da 10 metri che contiene, così un canale stretto porta comunque la sua acqua.
- **Sale, temperatura, età e origine dell'acqua**, spostati con gli stessi volumi: acqua e sale si conservano.
- **L'età** è il tempo dall'ultimo contatto con il mare aperto, che comincia dove il fondo supera i quattro metri.

Non calcola le onde, il giro verticale dell'acqua sotto vento, gli scarichi e la pioggia che arriva da terra.

## Che cosa usa

| Ingrediente | Fonte |
|---|---|
| Fondale in laguna | Mappa di Open Stagnone, da Sentinel-2 e ICESat-2 |
| Fondale fuori, livelli, vento in laguna, galleggianti | [Università di Palermo, 2026](https://doi.org/10.5281/zenodo.25524111), CC BY 4.0 |
| Livello del mare | Mareografo di Marettimo, [IOC Sea Level Monitoring](https://doi.org/10.14284/482). Lo zero viene dai passaggi di ICESat-2 |
| Vento | Aeroporto di Birgi (NOAA ISD) ed ECMWF (Open-Meteo), uniti con i pesi che meglio rifanno il vento misurato in laguna |
| Pioggia | Misurata a Birgi. ECMWF da solo ne metterebbe il doppio |
| Sole, aria, umidità, temperatura del mare | ECMWF e Open-Meteo Marine |
| Sale del mare | 37,8: media delle boe [Argo](https://doi.org/10.17882/42182) attorno a Marsala nel 2024 |

## Quanto sbaglia

| Contro che cosa | Errore |
|---|---|
| Livello ad Altavilla Est, giorni della taratura (2-5 luglio 2025) | 1,2 cm |
| Livello ad Altavilla Est, giorni mai usati (6-9 luglio 2025) | 1,2 cm |
| Lo stesso, partendo dal solo mareografo di Marettimo | 2,4 cm |
| Sale, 72 misure di ARPA nel 2024, fra 37 e 51 psu | 1,5 psu, in media 0,4; correlazione 0,90 |
| Lo stesso, scegliendo le ipotesi su metà dei mesi e provando sull'altra metà | 1,7 psu |
| Temperatura, le stesse 72 misure | 1,0 °C, in media 0,0 |
| 35 galleggianti GPS, 8 e 9 luglio 2025 | Metà entro 210 metri. Con il solo vento, senza correnti: 230 |

Le misure di sale di ARPA sono servite a scartare le ipotesi che non reggono, quindi non sono una prova del tutto indipendente. Di ognuna si conosce il mese e non il giorno.

## Le ipotesi

Ogni numero pubblicato porta una fascia: è il risultato più basso e più alto fra le ipotesi che reggono insieme livelli e sale.

| Ipotesi | Errore sul sale, psu | Giorni nel settore Centro, luglio e agosto 2024 |
|---|---|---|
| **Riferimento:** attrito uguale ovunque, Bocca Nord bassa come nella misura pubblicata (30 cm) | 1,5 | 40 |
| Attrito che cresce un poco nei bassifondi, Bocca Nord della mappa da satellite (45 cm) | 1,7 | 43 |
| Attrito uguale ovunque, Bocca Nord della mappa da satellite | 1,9 | 29 |
| Attrito che cresce molto nei bassifondi | 1,7 | 40 |
| Fondale di Palermo ovunque | 1,6 | 38 |
| Mare un centimetro più basso a sud che a nord | 1,6 | 37 |
| Mescolamento tre volte più forte | 1,8 | 30 |
| Evaporazione più bassa | 1,6 | 43 |

Scartate, perché sbagliano il sale di oltre 2 psu: mare un centimetro più alto a sud (2,1); vento solo da ECMWF (2,1); bocca Nord bassa insieme all'attrito che cresce nei bassifondi (4,3).

## Come si lancia

```
pip install -r requisiti.txt
python zenodo.py          # i pochi file che servono dal pacchetto di Palermo, 2 MB su 579
python forzanti.py        # vento, pioggia, meteo, livello e temperatura del mare
python fondale.py && python fondale.py palermo
python prepara.py         # mette in ordine i dati scaricati
python prove_note.py      # undici prove con soluzione nota: si ferma se una non torna
python livelli.py 8       # taratura dell'attrito sui livelli misurati; poi anche "8 medi" e "8 soglia"
python prove.py ipotesi 8 # il 2024 intero, una volta per ipotesi
python confronto.py       # contro il sale di ARPA e la temperatura: dice quali ipotesi reggono
python prove.py interventi 8
python verifiche.py livelli base && python verifiche.py galleggianti base
python giorni.py          # correnti ora per ora di brezza, maestrale e scirocco
python esporta.py         # scrive dati/correnti e i GeoTIFF
python esempi.py          # gli esempi svolti della scheda di metodo, dati/metodi/correnti.json
```

`ingressi/` e `risultati/` si creano da soli e non stanno nel repository.
