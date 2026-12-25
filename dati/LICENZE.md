# Licenze dei dati

| File | Licenza | Come citare |
|---|---|---|
| `temperatura_landsat_scarto.*` | CC BY 4.0 | Open Stagnone, da dati Landsat 8 e 9 per gentile concessione di U.S. Geological Survey |
| `temperatura_ecostress_*_scarto.*` | CC BY 4.0 | Open Stagnone, da dati ECOSTRESS, NASA LP DAAC |
| `geotiff/satellite_estate_2026.tif`, `sfondo/9` … `sfondo/13` | CC BY 4.0 | Open Stagnone. Contiene dati Copernicus Sentinel modificati, 2026 |
| `fondale/*`, `geotiff/fondale_2013.tif` | CC BY 4.0 | Open Stagnone, dalla foto aerea 2012-2013 della Regione Siciliana (CC BY 4.0), con gli scatti ricuciti, la luce pareggiata e il contrasto aumentato. A Bocca Sud, dove il volo non ha dati, contiene dati Copernicus Sentinel modificati, 2026 |
| `habitat.geojson`, `riserva.geojson` | CC BY 4.0 | Regione Siciliana, Osservatorio regionale biodiversità ([licenza d'uso](https://www.sitr.regione.sicilia.it/licenza-duso/)). Geometrie semplificate, voci riunite in classi |
| `praterie.geojson` | CC BY 4.0 | ISPRA, attraverso EMODnet Seabed Habitats (2025), Seagrass cover in European waters. Contiene informazioni raccolte da più organizzazioni |
| `specie.csv`, `specie.json`, `specie_celle.geojson` | CC BY 4.0 | Open Stagnone, da osservazioni GBIF. Le 35 raccolte da citare sono in `fonti_specie.csv` |
| `foto/*.webp` | Diversa per ogni foto | Autore, licenza e pagina di origine sono in `foto/crediti.json`. Le foto sono ridotte e ritagliate; quelle CC BY-SA restano sotto la loro licenza |
| `natura2000.geojson`, `balneazione.geojson` | CC BY 4.0 | Agenzia europea dell'ambiente (EEA), attraverso EMODnet Human Activities |
| `saline`, `isole`, `canali`, `siti_storici`, `toponimi` | ODbL 1.0 | © OpenStreetMap contributors |
| `ingressi.geojson` | CC BY 4.0 | Open Stagnone. Misure delle bocche da Ingrassia, Nasello e Ciraolo, 2024 |
| `miniature/*` | Quella dello strato | La fonte dello strato |
| `contributi/*` | Quella scelta da chi offre i dati | La fonte scritta accanto allo strato |

## Sfondi della mappa

- **Satellite:** immagine di Open Stagnone dell'estate 2026, da dati Copernicus Sentinel modificati. Lontano dalla laguna compare EOxCloudless (https://cloudless.eox.at) di EOX IT Services GmbH, contiene dati Copernicus Sentinel modificati, 2016, CC BY 4.0. Le versioni dal 2018 in poi vietano l'uso commerciale: non sostituirla senza controllare.
- **Foto aerea:** ortofoto 2012-2013 della Regione Siciliana, CC BY 4.0 ([scheda](https://www.sitr.regione.sicilia.it/geoportale/it/metadata/details/608)). Il sito la legge dal servizio pubblico della Regione, senza copiarla. `sfondo/maschera.png` dice dove il volo ha dati.
- **Fondale:** la stessa foto, elaborata da Open Stagnone e tenuta in `fondale/`. A Bocca Sud il volo non ha dati: lì ci sono i colori della nostra immagine Sentinel-2. La riva segue la costa di OpenStreetMap (© OpenStreetMap contributors). Da qui vengono anche le immagini degli atolli e di Mozia in `grafica/`.
- **Mappa:** OpenFreeMap, © OpenMapTiles, dati © OpenStreetMap contributors.

## Grafica

- **Carattere:** Schibsted Grotesk, SIL Open Font License 1.1. I glifi della mappa sono generati dallo stesso carattere con `strumenti/crea_glifi.html`.
- **Icone:** Lucide, licenza ISC.
- **Foto del percorso "Chi vive qui":** la stessa della scheda del fenicottero rosa, con i crediti in `foto/crediti.json`.
