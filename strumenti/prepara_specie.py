"""Le specie d'acqua: elenco, mesi di osservazione e quante ne risultano in ogni quadrato di 500 metri della laguna.

Che cosa conta come specie d'acqua:
- gli uccelli delle famiglie che Wetlands International considera acquatiche nel censimento mondiale;
- pesci, invertebrati, alghe, piante sommerse e microrganismi che il registro WoRMS indica come marini o salmastri.
Le piante delle rive e gli animali di terra restano fuori, cosi' come le specie e le osservazioni risultate estranee allo
Stagnone nell'audit scientifico (vedi audit_specie.md).

Solo osservazioni con licenza CC0 o CC BY, cosi' tutto il materiale resta riutilizzabile. Le posizioni esatte non si
pubblicano mai: nel sito arrivano soltanto elenchi e conteggi.
"""

import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box

from prepara_temperatura import confini

QUI = Path(__file__).resolve().parent
DATI = QUI.parent / "dati"
LAVORO = QUI / "_lavoro"
MEMORIA = LAVORO / "nomi.json"
REGISTRO = LAVORO / "worms.json"
CELLA = 500
# Protocollo del censimento mondiale degli uccelli acquatici (IWC), Wetlands International.
FAMIGLIE_ACQUATICHE = set(
    """Gaviidae Podicipedidae Pelecanidae Phalacrocoracidae Anhingidae Ardeidae Scopidae Ciconiidae Balaenicipitidae
    Threskiornithidae Phoenicopteridae Anhimidae Anatidae Gruidae Aramidae Rallidae Heliornithidae Eurypygidae Jacanidae
    Rostratulidae Dromadidae Haematopodidae Ibidorhynchidae Recurvirostridae Burhinidae Glareolidae Charadriidae
    Scolopacidae Pedionomidae Thinocoridae Laridae Sternidae Rynchopidae""".split()
)
PIANTE_SOMMERSE = {"Posidoniaceae", "Cymodoceaceae", "Zosteraceae", "Ruppiaceae"}

# Specie escluse dall'audit scientifico (vedi audit_specie.md):
# - Olindias malayensis: medusa indo-pacifica con nome segnalato come ambiguo da GBIF;
# - Antalis vulgaris, Fustiaria rubescens: esemplari da Trieste (Friuli-Venezia Giulia) georeferenziati per errore nello Stagnone;
# - Cairina moschata: anatra domestica sudamericana sfuggita da allevamento;
# - Epinephelus aeneus, Aidablennius sphynx: catture/esemplari in mare aperto o costa rocciosa di Marsala, fuori laguna;
# - Pelagia noctiluca, Carybdea marsupialis, Chrysaora hysoscella, Cotylorhiza tuberculata: avvistamenti in mare aperto al largo di Capo Lilibeo/Marsala;
# - Hydrocoloeus minutus: unica segnalazione GBIF centrata sul centro urbano/porto di Marsala (L3062304).
DUBBIE = {
    "Olindias malayensis",
    "Antalis vulgaris",
    "Fustiaria rubescens",
    "Cairina moschata",
    "Epinephelus aeneus",
    "Aidablennius sphynx",
    "Pelagia noctiluca",
    "Carybdea marsupialis",
    "Chrysaora hysoscella",
    "Cotylorhiza tuberculata",
    "Hydrocoloeus minutus",
}

# Singole osservazioni GBIF non riferibili allo Stagnone su specie per il resto confermate:
# - 2570148816: Antalis inaequicostata di Trieste;
# - 2249894692, 2250042253, 3348261185, 3350962196: Columbella rustica della costa esterna di Marsala;
# - 207874315: Microlipophrys dalmatinus con centroide generico Marsala (1966);
# - hotspot eBird del centro urbano/porto di Marsala (> 1 km a sud della laguna: L3062304, L28876455, L8886408, L4715666, L7561733, L33687372).
RECORD_ESCLUSI = {
    2570148816,
    2249894692,
    2250042253,
    3348261185,
    3350962196,
    207874315,
    5664209683,
    5570379676,
    5451437116,
    5627463011,
    2163003244,
    1746109279,
    1746109343,
    1185774174,
    1185774177,
    1185774184,
    1185774188,
    1185774203,
}

# Nomi inglesi verificati (IOC / BirdLife / FishBase / WoRMS). Stringa vuota dove non esiste un nome comune inglese affermato.
NOMI_EN = {
    "Actitis hypoleucos": "Common Sandpiper",
    "Anas acuta": "Northern Pintail",
    "Anas crecca": "Eurasian Teal",
    "Anas platyrhynchos": "Mallard",
    "Antalis inaequicostata": "",
    "Aphanius fasciatus": "Mediterranean toothcarp",
    "Ardea alba": "Great Egret",
    "Ardea cinerea": "Grey Heron",
    "Ardea purpurea": "Purple Heron",
    "Arenaria interpres": "Ruddy Turnstone",
    "Atherina boyeri": "Big-scale sand smelt",
    "Aythya ferina": "Common Pochard",
    "Bothus podas": "Wide-eyed flounder",
    "Brachidontes pharaonis": "Pharaoh mussel",
    "Bubulcus ibis": "Western Cattle Egret",
    "Buglossidium luteum": "Solenette",
    "Burhinus oedicnemus": "Eurasian Stone-curlew",
    "Calidris alpina": "Dunlin",
    "Calidris canutus": "Red Knot",
    "Calidris ferruginea": "Curlew Sandpiper",
    "Calidris minuta": "Little Stint",
    "Calidris pugnax": "Ruff",
    "Calidris temminckii": "Temminck's Stint",
    "Callinectes sapidus": "Atlantic blue crab",
    "Callionymus pusillus": "Sailfin dragonet",
    "Chaetoceros brevis": "",
    "Charadrius alexandrinus": "Kentish Plover",
    "Charadrius hiaticula": "Common Ringed Plover",
    "Chelidonichthys lucerna": "Tub gurnard",
    "Chelon auratus": "Golden grey mullet",
    "Chelon labrosus": "Thicklip grey mullet",
    "Chelon ramada": "Thinlip grey mullet",
    "Chelon saliens": "Leaping mullet",
    "Chlidonias hybrida": "Whiskered Tern",
    "Chlidonias leucopterus": "White-winged Tern",
    "Chlidonias niger": "Black Tern",
    "Chroicocephalus genei": "Slender-billed Gull",
    "Chroicocephalus ridibundus": "Black-headed Gull",
    "Ciconia ciconia": "White Stork",
    "Clibanarius erythropus": "",
    "Columbella rustica": "Rustic dove shell",
    "Conus ventricosus": "",
    "Dicentrarchus labrax": "European seabass",
    "Diogenes pugilator": "Small hermit crab",
    "Diplodus annularis": "Annular seabream",
    "Diplodus puntazzo": "Sharpsnout seabream",
    "Diplodus sargus": "White seabream",
    "Diplodus vulgaris": "Common two-banded seabream",
    "Ebria tripartita": "",
    "Ecrobia ventrosa": "Spire snail",
    "Egretta garzetta": "Little Egret",
    "Engraulis encrasicolus": "European anchovy",
    "Fabrea salina": "",
    "Fulica atra": "Eurasian Coot",
    "Gallinago gallinago": "Common Snipe",
    "Gallinula chloropus": "Common Moorhen",
    "Gelochelidon nilotica": "Gull-billed Tern",
    "Geodia cydonium": "",
    "Gibbula ardens": "",
    "Gilvossius candidus": "",
    "Glareola pratincola": "Collared Pratincole",
    "Gobius bucchichi": "Bucchich's goby",
    "Gobius niger": "Black goby",
    "Grus grus": "Common Crane",
    "Haematopus ostralegus": "Eurasian Oystercatcher",
    "Himantopus himantopus": "Black-winged Stilt",
    "Homalogastra setosa": "",
    "Hydroprogne caspia": "Caspian Tern",
    "Ichthyaetus melanocephalus": "Mediterranean Gull",
    "Jakoba libera": "",
    "Labrus viridis": "Green wrasse",
    "Larus fuscus": "Lesser Black-backed Gull",
    "Larus michahellis": "Yellow-legged Gull",
    "Limosa lapponica": "Bar-tailed Godwit",
    "Liocarcinus vernalis": "Grey swimming crab",
    "Lithognathus mormyrus": "Sand steenbras",
    "Lymnocryptes minimus": "Jack Snipe",
    "Mareca penelope": "Eurasian Wigeon",
    "Mareca strepera": "Gadwall",
    "Melita palmata": "",
    "Mergus serrator": "Red-breasted Merganser",
    "Methanohalobium evestigatum": "",
    "Microdeutopus gryllotalpa": "",
    "Microlipophrys adriaticus": "Adriatic blenny",
    "Microlipophrys dalmatinus": "Dalmatian blenny",
    "Mugil cephalus": "Flathead grey mullet",
    "Mullus barbatus": "Red mullet",
    "Mullus surmuletus": "Striped red mullet",
    "Numenius arquata": "Eurasian Curlew",
    "Numenius phaeopus": "Whimbrel",
    "Nycticorax nycticorax": "Black-crowned Night Heron",
    "Opeatogenys gracilis": "Graceful clingfish",
    "Orchestia mediterranea": "",
    "Orchestia montagui": "",
    "Pagellus erythrinus": "Common pandora",
    "Palaemon elegans": "Rockpool prawn",
    "Parablennius sanguinolentus": "Rusty blenny",
    "Parhyale aquilina": "",
    "Parhyale plumicornis": "",
    "Phalacrocorax carbo": "Great Cormorant",
    "Phoenicopterus roseus": "Greater Flamingo",
    "Phorcus articulatus": "",
    "Pirenella conica": "",
    "Platalea leucorodia": "Eurasian Spoonbill",
    "Plegadis falcinellus": "Glossy Ibis",
    "Pluvialis apricaria": "European Golden Plover",
    "Pluvialis squatarola": "Grey Plover",
    "Podiceps cristatus": "Great Crested Grebe",
    "Podiceps nigricollis": "Black-necked Grebe",
    "Pomatoschistus marmoratus": "Marbled goby",
    "Pomatoschistus tortonesei": "Tortonese's goby",
    "Pusia ebenus": "",
    "Recurvirostra avosetta": "Pied Avocet",
    "Ruditapes decussatus": "Grooved carpet shell",
    "Ruppia cirrhosa": "Spiral tasselweed",
    "Salaria basilisca": "Basilisk blenny",
    "Salaria pavo": "Peacock blenny",
    "Sardina pilchardus": "European pilchard",
    "Sarpa salpa": "Salema",
    "Scophthalmus maximus": "Turbot",
    "Scophthalmus rhombus": "Brill",
    "Socarnes filicornis": "",
    "Solea solea": "Common sole",
    "Sparus aurata": "Gilthead seabream",
    "Spatula clypeata": "Northern Shoveler",
    "Spatula querquedula": "Garganey",
    "Speziorchestia stephenseni": "",
    "Sprattus sprattus": "European sprat",
    "Stephos marsalensis": "",
    "Sterna hirundo": "Common Tern",
    "Sternula albifrons": "Little Tern",
    "Steromphala adriatica": "",
    "Symphodus cinereus": "Grey wrasse",
    "Synapturichthys kleinii": "Klein's sole",
    "Syngnathus abaster": "Black-striped pipefish",
    "Syngnathus acus": "Greater pipefish",
    "Syngnathus typhle": "Broadnosed pipefish",
    "Tachybaptus ruficollis": "Little Grebe",
    "Tadorna tadorna": "Common Shelduck",
    "Talitrus platycheles": "",
    "Thalasseus sandvicensis": "Sandwich Tern",
    "Trachinotus ovatus": "Pompano",
    "Trachinus draco": "Greater weever",
    "Trigla lyra": "Piper gurnard",
    "Tringa erythropus": "Spotted Redshank",
    "Tringa glareola": "Wood Sandpiper",
    "Tringa nebularia": "Common Greenshank",
    "Tringa ochropus": "Green Sandpiper",
    "Tringa totanus": "Common Redshank",
    "Tritia corniculum": "",
    "Vanellus vanellus": "Northern Lapwing",
}

FONTI_DATASET = {
    "4fa7b334-ce0d-4e88-aaae-2e0c138d049e": (
        "eBird – Osservazioni nello Stagnone di Marsala",
        "eBird – Stagnone di Marsala observations",
        "https://doi.org/10.15468/aomfnb",
    ),
    "50c9509d-22c7-4a22-a47d-8c48425ef4a7": (
        "iNaturalist – Osservazioni validate nello Stagnone di Marsala",
        "iNaturalist Research-grade Observations (Stagnone di Marsala)",
        "https://doi.org/10.15468/ab3s5x",
    ),
    "7007c647-848f-4e1a-9577-f6965378e98b": (
        "NABU|naturgucker – Osservazioni nello Stagnone di Marsala",
        "NABU|naturgucker (Stagnone di Marsala)",
        "https://doi.org/10.15468/uc1apo",
    ),
    "42357731-677b-4f86-ba79-6ab5367e89ef": (
        "Birda – Osservazioni nello Stagnone di Marsala",
        "Birda – Global Observation Dataset (Stagnone di Marsala)",
        "https://doi.org/10.15468/6kud7x",
    ),
    "59af8c53-b22b-40d1-8db5-9e7421d3936c": (
        "Battiata et al. (2026) – Inventario ittiofauna Sicilia (Univ. Palermo, Stagnone di Marsala)",
        "Battiata et al. (2026) – Sicilian Ichthyofauna Inventory (Univ. of Palermo, Stagnone di Marsala)",
        "https://doi.org/10.15468/jqrkgu",
    ),
    "c1386f11-41a6-4b3f-9012-415acb19b0ab": (
        "Barsanti et al. (2026) – Censimento malacofauna marina italiana (campioni ENEA Laguna dello Stagnone)",
        "Barsanti et al. (2026) – Census of Marine Malacofauna of the Italian Coasts (ENEA Stagnone Lagoon)",
        "https://doi.org/10.17882/105381",
    ),
    "821cc27a-e3bb-4bc5-ac34-89ada2450eb2": (
        "Smithsonian NMNH – Esemplari dello Stagnone di Marsala (Manning & Froglia, 1985)",
        "Smithsonian NMNH – Stagnone di Marsala specimens (Manning & Froglia, 1985)",
        "https://doi.org/10.15468/hnhrg3",
    ),
    "da450c94-538b-4161-9ff2-65da5c2990e1": (
        "Ocean Sampling Day (OSD) 2018 – Sequenziamento 18S rRNA nello Stagnone di Marsala",
        "Ocean Sampling Day (OSD) 2018 – 18S rRNA amplicon sequencing (Stagnone di Marsala)",
        "https://doi.org/10.15468/hrtf4u",
    ),
    "a483e473-c1fc-4037-b126-03e6dc425d1e": (
        "Ocean Sampling Day (OSD) 2018 – Sequenziamento 16S rRNA nello Stagnone di Marsala",
        "Ocean Sampling Day (OSD) 2018 – 16S rRNA amplicon sequencing (Stagnone di Marsala)",
        "https://doi.org/10.15468/wxk3cn",
    ),
    "d8cd16ba-bb74-4420-821e-083f2bac17c2": (
        "INSDC – Sequenze molecolari da campioni dello Stagnone di Marsala",
        "INSDC Sequences – Molecular vouchers from Stagnone di Marsala",
        "https://doi.org/10.15468/sbmztx",
    ),
    "040c5662-da76-4782-a48e-cdea1892d14c": (
        "iBOL – Codici a barre genetici da campioni dello Stagnone di Marsala",
        "International Barcode of Life (iBOL) – Stagnone di Marsala vouchers",
        "https://doi.org/10.15468/inygc6",
    ),
    "7e380070-f762-11e1-a439-00145eb45e9a": (
        "NHM Londra – Località tipo Stagnone di Marsala (Costanzo, Campolmi & Zagami, 2000)",
        "NHM London – Type locality Stagnone di Marsala (Costanzo, Campolmi & Zagami, 2000)",
        "https://doi.org/10.5519/qd.0qqpoxhr",
    ),
    "2f7c33b3-ea7a-40ac-a3b7-bace96f978f7": (
        "WoRMS – Località tipo nello Stagnone di Marsala",
        "WoRMS – Type locality distributions (Stagnone di Marsala)",
        "https://doi.org/10.15468/nmcdsv",
    ),
    "c0cf5371-3d0a-465c-8cf0-a91fd39140b8": (
        "Natural History Museum Rotterdam – Esemplare fra Birgi Novo e Torre San Teodoro (2010)",
        "Natural History Museum Rotterdam – Specimen between Birgi Novo and Torre San Teodoro (2010)",
        "https://doi.org/10.15468/kwqaay",
    ),
    "7a34d427-6866-46d2-a710-3be45507885a": (
        "Naturhistorisches Museum Mainz – Esemplare da Salina Infersa (2010)",
        "Naturhistorisches Museum Mainz – Specimen from Salina Infersa (2010)",
        "https://doi.org/10.15468/aaknqu",
    ),
}

# Fonti integrative specifiche per specie/gruppi (letteratura peer-reviewed, ARPA, Natura 2000, voucher).
FONTI_EXTRA = {
    "Aphanius fasciatus": [
        (
            "ARPA Sicilia – Monitoraggio acque di transizione nello Stagnone di Marsala",
            "ARPA Sicilia – Transitional waters monitoring in Stagnone di Marsala",
            "https://www.arpa.sicilia.it/disponibile-il-report-di-monitoraggio-della-acque-di-transizione-dati-2024/",
        )
    ],
    "Atherina boyeri": [
        (
            "ARPA Sicilia – Monitoraggio acque di transizione nello Stagnone di Marsala",
            "ARPA Sicilia – Transitional waters monitoring in Stagnone di Marsala",
            "https://www.arpa.sicilia.it/disponibile-il-report-di-monitoraggio-della-acque-di-transizione-dati-2024/",
        )
    ],
    "Diplodus annularis": [
        (
            "ARPA Sicilia – Monitoraggio acque di transizione nello Stagnone di Marsala",
            "ARPA Sicilia – Transitional waters monitoring in Stagnone di Marsala",
            "https://www.arpa.sicilia.it/disponibile-il-report-di-monitoraggio-della-acque-di-transizione-dati-2024/",
        )
    ],
    "Diplodus vulgaris": [
        (
            "ARPA Sicilia – Monitoraggio acque di transizione nello Stagnone di Marsala",
            "ARPA Sicilia – Transitional waters monitoring in Stagnone di Marsala",
            "https://www.arpa.sicilia.it/disponibile-il-report-di-monitoraggio-della-acque-di-transizione-dati-2024/",
        )
    ],
    "Gobius bucchichi": [
        (
            "ARPA Sicilia – Monitoraggio acque di transizione nello Stagnone di Marsala",
            "ARPA Sicilia – Transitional waters monitoring in Stagnone di Marsala",
            "https://www.arpa.sicilia.it/disponibile-il-report-di-monitoraggio-della-acque-di-transizione-dati-2024/",
        )
    ],
    "Syngnathus abaster": [
        (
            "ARPA Sicilia – Monitoraggio acque di transizione nello Stagnone di Marsala",
            "ARPA Sicilia – Transitional waters monitoring in Stagnone di Marsala",
            "https://www.arpa.sicilia.it/disponibile-il-report-di-monitoraggio-della-acque-di-transizione-dati-2024/",
        ),
        (
            "Rete Natura 2000 – ZSC ITA010026 Fondali dell'Isola dello Stagnone",
            "Natura 2000 – SAC ITA010026 Stagnone di Marsala Seabed",
            "https://natura2000.eea.europa.eu/Natura2000/SDF.aspx?site=ITA010026",
        ),
    ],
    "Syngnathus acus": [
        (
            "ARPA Sicilia – Monitoraggio acque di transizione nello Stagnone di Marsala",
            "ARPA Sicilia – Transitional waters monitoring in Stagnone di Marsala",
            "https://www.arpa.sicilia.it/disponibile-il-report-di-monitoraggio-della-acque-di-transizione-dati-2024/",
        )
    ],
    "Syngnathus typhle": [
        (
            "ARPA Sicilia – Monitoraggio acque di transizione nello Stagnone di Marsala",
            "ARPA Sicilia – Transitional waters monitoring in Stagnone di Marsala",
            "https://www.arpa.sicilia.it/disponibile-il-report-di-monitoraggio-della-acque-di-transizione-dati-2024/",
        )
    ],
    "Opeatogenys gracilis": [
        (
            "Rete Natura 2000 – ZSC ITA010026 Fondali dell'Isola dello Stagnone",
            "Natura 2000 – SAC ITA010026 Stagnone di Marsala Seabed",
            "https://natura2000.eea.europa.eu/Natura2000/SDF.aspx?site=ITA010026",
        )
    ],
    "Pomatoschistus tortonesei": [
        (
            "Rete Natura 2000 – ZSC ITA010026 Fondali dell'Isola dello Stagnone",
            "Natura 2000 – SAC ITA010026 Stagnone di Marsala Seabed",
            "https://natura2000.eea.europa.eu/Natura2000/SDF.aspx?site=ITA010026",
        )
    ],
    "Callinectes sapidus": [
        (
            "iNaturalist – Osservazione 174833176 nello Stagnone di Marsala (2023)",
            "iNaturalist – Observation 174833176 in Stagnone di Marsala (2023)",
            "https://www.inaturalist.org/observations/174833176",
        )
    ],
    "Stephos marsalensis": [
        (
            "WoRMS – Località tipo Stagnone di Marsala (Costanzo et al., 2000)",
            "WoRMS – Type locality Stagnone di Marsala (Costanzo et al., 2000)",
            "https://www.marinespecies.org/aphia.php?p=taxdetails&id=237964",
        )
    ],
    "Geodia cydonium": [
        (
            "WoRMS – Scheda distribuzione Stagnone di Marsala",
            "WoRMS – Stagnone di Marsala distribution record",
            "https://www.marinespecies.org/aphia.php?p=distribution&id=851785",
        )
    ],
    "Ruppia cirrhosa": [
        (
            "ENA – Sequenza ON527178 da Stagnone di Marsala (Bossaer et al., 2022)",
            "ENA – Sequence ON527178 from Stagnone di Marsala (Bossaer et al., 2022)",
            "https://www.ebi.ac.uk/ena/browser/view/ON527178",
        )
    ],
    "Orchestia mediterranea": [
        (
            "ENA – Sequenza COI KR827689 da Stagnone di Marsala (Iaciofano, 2016)",
            "ENA – COI sequence KR827689 from Stagnone di Marsala (Iaciofano, 2016)",
            "https://www.ebi.ac.uk/ena/browser/view/KR827689",
        )
    ],
    "Orchestia montagui": [
        (
            "ENA – Sequenza COI KR827690 da Stagnone di Marsala (Iaciofano, 2016)",
            "ENA – COI sequence KR827690 from Stagnone di Marsala (Iaciofano, 2016)",
            "https://www.ebi.ac.uk/ena/browser/view/KR827690",
        )
    ],
    "Speziorchestia stephenseni": [
        (
            "ENA – Sequenza COI KR827687 da Stagnone di Marsala (Iaciofano, 2016)",
            "ENA – COI sequence KR827687 from Stagnone di Marsala (Iaciofano, 2016)",
            "https://www.ebi.ac.uk/ena/browser/view/KR827687",
        )
    ],
    "Parhyale aquilina": [
        (
            "ENA – Sequenza COI KU565877 da Stagnone di Marsala (Iaciofano, 2017)",
            "ENA – COI sequence KU565877 from Stagnone di Marsala (Iaciofano, 2017)",
            "https://www.ebi.ac.uk/ena/browser/view/KU565877",
        )
    ],
    "Parhyale plumicornis": [
        (
            "Lo Brutto & Iaciofano (2018) – Revisione tassonomica, ZooKeys 754: 47–62",
            "Lo Brutto & Iaciofano (2018) – Taxonomic revision, ZooKeys 754: 47–62",
            "https://doi.org/10.3897/zookeys.754.22884",
        )
    ],
    "Ecrobia ventrosa": [
        (
            "BOLD – Voucher UGSB 3038 da Stagnone di Marsala (GBMNC27114-20)",
            "BOLD – Voucher UGSB 3038 from Stagnone di Marsala (GBMNC27114-20)",
            "https://portal.boldsystems.org/record/GBMNC27114-20",
        )
    ],
}

NATURA2000_UCCELLI = (
    "Rete Natura 2000 – ZPS ITA010028 Stagnone di Marsala e Saline di Trapani",
    "Natura 2000 – SPA ITA010028 Stagnone di Marsala and Trapani Salt Pans",
    "https://natura2000.eea.europa.eu/Natura2000/SDF.aspx?site=ITA010028",
)


def chiedi(indirizzo):
    richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "static-map-builder/1.0"})
    risposta = urllib.request.urlopen(richiesta, timeout=25).read()
    return json.loads(risposta) if risposta else None


def gruppo(riga):
    """Il gruppo di una specie d'acqua, oppure niente se e' di terra, se sta solo con le radici o se e' esclusa dall'audit."""
    if int(riga["key"]) in RECORD_ESCLUSI:
        return None
    if riga["class"] == "Aves":
        return "Uccelli acquatici" if riga.family in FAMIGLIE_ACQUATICHE else None
    if riga.kingdom == "Plantae":
        if riga.family in PIANTE_SOMMERSE:
            return "Piante sommerse"
        return "Alghe" if riga.phylum in ("Chlorophyta", "Rhodophyta") else None
    if riga.kingdom == "Animalia":
        if riga["class"] in ("Mammalia", "Squamata", "Reptilia", "Amphibia", "Insecta"):
            return None
        gruppi = {
            "Chordata": "Pesci",
            "Mollusca": "Molluschi",
            "Arthropoda": "Crostacei",
            "Cnidaria": "Meduse e spugne",
            "Porifera": "Meduse e spugne",
        }
        return gruppi.get(riga.phylum, "Altri invertebrati")
    return "Alghe" if riga.phylum == "Ochrophyta" else "Microrganismi"


def ambienti(nomi):
    """Per ogni nome, il numero nel registro WoRMS se la specie e' marina o salmastra."""
    noti = json.loads(REGISTRO.read_text(encoding="utf-8")) if REGISTRO.exists() else {}
    mancano = [n for n in nomi if n not in noti]

    def cerca(blocco):
        voci = [("scientificnames[]", n) for n in blocco] + [("like", "false"), ("marine_only", "false")]
        indirizzo = "https://www.marinespecies.org/rest/AphiaRecordsByMatchNames?" + urllib.parse.urlencode(
            voci
        )
        return dict(zip(blocco, chiedi(indirizzo) or [[]] * len(blocco)))

    with ThreadPoolExecutor(4) as insieme:
        for trovati in insieme.map(cerca, [mancano[i : i + 25] for i in range(0, len(mancano), 25)]):
            for nome, schede in trovati.items():
                scheda = next(
                    (s for s in schede if s.get("status") == "accepted"), schede[0] if schede else {}
                )
                acqua = scheda.get("isMarine") or scheda.get("isBrackish")
                noti[nome] = (scheda.get("valid_AphiaID") or scheda.get("AphiaID")) if acqua else None
    REGISTRO.write_text(json.dumps(noti, ensure_ascii=False), encoding="utf-8")
    return noti


def nomi_italiani(specie):
    """Dove GBIF ha nomi dialettali, stranieri o con errori vale nomi_italiani.csv; un nome vuoto lascia quello latino."""
    noti = json.loads(MEMORIA.read_text(encoding="utf-8")) if MEMORIA.exists() else {}
    corretti = dict(pd.read_csv(QUI / "nomi_italiani.csv", keep_default_na=False).itertuples(index=False))

    def cerca(chiave):
        if str(int(chiave)) in noti:
            return noti[str(int(chiave))]
        try:
            voci = chiedi(f"https://api.gbif.org/v1/species/{int(chiave)}/vernacularNames?limit=200")[
                "results"
            ]
        except OSError:
            return ""
        voci = [v["vernacularName"] for v in voci if v.get("language") == "ita"]
        if not voci:
            return ""
        scelto = min(set(voci), key=lambda v: (-voci.count(v), len(v), v)).strip()
        return scelto[:1].upper() + scelto[1:].lower().replace("d'italia", "d'Italia")

    with ThreadPoolExecutor(12) as insieme:
        trovati = list(insieme.map(cerca, specie.chiave))
    memoria = {str(int(k)): v for k, v in zip(specie.chiave, trovati) if v}
    MEMORIA.write_text(json.dumps(memoria, ensure_ascii=False), encoding="utf-8")
    return [corretti.get(latino, nome) for latino, nome in zip(specie.species, trovati)]


def costruisci_fonti(specie_df, osservazioni, titoli_dataset):
    """Costruisce la lista di fonti verificate sullo Stagnone per ciascuna specie."""
    ds_per_specie = osservazioni.groupby("species")["datasetKey"].apply(lambda s: list(dict.fromkeys(s))).to_dict()
    risultati = []
    for r in specie_df.itertuples():
        voci = []
        visti_url = set()
        for dk in ds_per_specie.get(r.species, []):
            if dk in FONTI_DATASET:
                tit_it, tit_en, url = FONTI_DATASET[dk]
            else:
                tit_it, url, _ = titoli_dataset[dk]
                tit_en = tit_it
            if url not in visti_url:
                voci.append({"titolo": tit_it, "titolo_en": tit_en, "url": url})
                visti_url.add(url)
        for tit_it, tit_en, url in FONTI_EXTRA.get(r.species, []):
            if url not in visti_url:
                voci.append({"titolo": tit_it, "titolo_en": tit_en, "url": url})
                visti_url.add(url)
        if r.gruppo == "Uccelli acquatici" and NATURA2000_UCCELLI[2] not in visti_url:
            voci.append(
                {
                    "titolo": NATURA2000_UCCELLI[0],
                    "titolo_en": NATURA2000_UCCELLI[1],
                    "url": NATURA2000_UCCELLI[2],
                }
            )
        assert voci, f"{r.species}: nessuna fonte documentata"
        risultati.append(voci)
    return risultati


def salva_fonti(osservazioni):
    def fonte(chiave):
        try:
            r = chiedi(f"https://api.gbif.org/v1/dataset/{chiave}")
        except OSError:
            return "", f"https://www.gbif.org/dataset/{chiave}", ""
        doi = f"https://doi.org/{r['doi']}" if r.get("doi") else f"https://www.gbif.org/dataset/{chiave}"
        return r.get("title", ""), doi, r.get("citation", {}).get("text", "")

    def licenze(valori):
        return " e ".join(sorted({"CC0" if "zero" in v else "CC BY 4.0" for v in valori}))

    raccolte = osservazioni.groupby("datasetKey").agg(
        osservazioni=("key", "size"), licenza=("license", licenze)
    )
    raccolte = raccolte.reset_index().sort_values("osservazioni", ascending=False)
    with ThreadPoolExecutor(12) as insieme:
        raccolte[["raccolta", "collegamento", "citazione"]] = list(insieme.map(fonte, raccolte.datasetKey))
    colonne = ["raccolta", "osservazioni", "licenza", "collegamento", "citazione"]
    raccolte[colonne].to_csv(DATI / "fonti_specie.csv", index=False, encoding="utf-8", lineterminator="\n")
    print("raccolte citate", len(raccolte), "| senza titolo", int((raccolte.raccolta == "").sum()))
    return {r.datasetKey: (r.raccolta, r.collegamento, r.citazione) for r in raccolte.itertuples()}


def salva_specie(osservazioni, registro, titoli_dataset):
    specie = osservazioni.groupby("species").agg(
        chiave=("speciesKey", "first"),
        gruppo=("gruppo", "first"),
        n=("key", "size"),
        ultimo=("year", "max"),
        iucn=("iucnRedListCategory", "first"),
    )
    specie = specie.reset_index()
    specie["nome"] = nomi_italiani(specie)
    mancanti_en = [s for s in specie.species if s not in NOMI_EN]
    assert not mancanti_en, f"Mancano nomi inglesi per: {mancanti_en}"
    specie["nome_en"] = [NOMI_EN[s] for s in specie.species]
    specie["fonti"] = costruisci_fonti(specie, osservazioni, titoli_dataset)
    specie = specie.sort_values(["n", "species"], ascending=[False, True])
    conto = osservazioni.dropna(subset="month").groupby(["species", "month"]).size()
    crediti = DATI / "foto" / "crediti.json"
    foto = json.loads(crediti.read_text(encoding="utf-8")) if crediti.exists() else {}
    elenco = []
    for r in specie.itertuples():
        mesi = [int(conto.get((r.species, m), 0)) for m in range(1, 13)]
        elenco.append(
            {
                "nome": r.nome,
                "nome_en": r.nome_en,
                "latino": r.species,
                "gruppo": r.gruppo,
                "n": int(r.n),
                "ultimo": int(r.ultimo) if r.ultimo == r.ultimo else None,
                "iucn": r.iucn if isinstance(r.iucn, str) and r.iucn != "NE" else "",
                "gbif": int(r.chiave),
                "worms": registro.get(r.species),
                "mesi": mesi if any(mesi) else None,
                "foto": foto.get(r.species),
                "fonti": r.fonti,
            }
        )
    testo = json.dumps(elenco, ensure_ascii=False, separators=(",", ":"))
    (DATI / "specie.json").write_text(testo, encoding="utf-8")
    colonne = {
        "nome": "nome_italiano",
        "nome_en": "nome_inglese",
        "latino": "nome_scientifico",
        "gruppo": "gruppo",
        "n": "osservazioni",
        "ultimo": "ultimo_anno",
        "iucn": "lista_rossa_iucn",
        "gbif": "chiave_gbif",
        "worms": "aphia_id",
        "fonti": "fonti",
    }
    tabella = pd.DataFrame(elenco)[list(colonne)].rename(columns=colonne)
    tabella["fonti"] = [
        " ; ".join(f"{f['titolo']} ({f['url']})" for f in s["fonti"]) for s in elenco
    ]
    tabella = tabella.astype({"ultimo_anno": "Int64", "aphia_id": "Int64"})
    tabella.to_csv(DATI / "specie.csv", index=False, encoding="utf-8", lineterminator="\n")
    print("specie", len(elenco), "| con nome italiano", sum(bool(s["nome"]) for s in elenco), end=" | ")
    print("con foto", sum(bool(s["foto"]) for s in elenco), "|", specie.gruppo.value_counts().to_dict())


def salva_celle(osservazioni):
    """Tutti i quadrati che toccano la laguna o le saline, anche quelli senza osservazioni, ritagliati sull'acqua."""
    punti = gpd.points_from_xy(osservazioni.decimalLongitude, osservazioni.decimalLatitude)
    g = gpd.GeoDataFrame(osservazioni, geometry=punti, crs=4326).to_crs(32633)
    g = g[~(g.coordinateUncertaintyInMeters > 1000)]
    g = g.assign(
        i=np.floor(g.geometry.x / CELLA).astype(int),
        j=np.floor(g.geometry.y / CELLA).astype(int),
        uccello=g.gruppo == "Uccelli acquatici",
    )
    acqua = confini()[0]["laguna"].union(
        gpd.read_file(DATI / "saline.geojson").to_crs(32633).geometry.buffer(8).union_all().buffer(-8)
    )
    x0, y0, x1, y1 = (int(v // CELLA) for v in acqua.bounds)
    righe = []
    for i in range(x0, x1 + 1):
        for j in range(y0, y1 + 1):
            forma = box(i * CELLA, j * CELLA, (i + 1) * CELLA, (j + 1) * CELLA).intersection(acqua)
            if forma.area < 0.04 * CELLA**2:
                continue
            q = g[(g.i == i) & (g.j == j)]
            anno = q.year.max()
            righe.append(
                {
                    "sommerse": int(q[~q.uccello].species.nunique()),
                    "uccelli": int(q[q.uccello].species.nunique()),
                    "osservazioni": len(q),
                    "ultimo": int(anno) if anno == anno else None,
                    "geometry": forma.simplify(3),
                }
            )
    celle = gpd.GeoDataFrame(righe, crs=32633).to_crs(4326)
    celle.geometry = celle.geometry.set_precision(1e-6)
    (DATI / "specie_celle.geojson").unlink(missing_ok=True)
    celle.to_file(DATI / "specie_celle.geojson", driver="GeoJSON")
    print(
        f"quadrati {len(celle)}, senza osservazioni {int((celle.osservazioni == 0).sum())},",
        f"con specie sommerse {int((celle.sommerse > 0).sum())}, con uccelli {int((celle.uccelli > 0).sum())}",
    )


def main():
    d = pd.read_csv(LAVORO / "gbif.csv.gz")
    libere = d[d.license.str.contains("zero|/by/", na=False) & d.species.notna()].copy()
    libere["gruppo"] = libere.apply(gruppo, axis=1)
    acqua = libere[libere.gruppo.notna() & ~libere.species.isin(DUBBIE)]
    registro = ambienti(sorted(acqua.species.unique()))
    marine = acqua.species.map(registro).notna()
    acqua = acqua[marine | (acqua.gruppo == "Uccelli acquatici") | (acqua.gruppo == "Piante sommerse")]
    uccelli = (acqua.gruppo == "Uccelli acquatici").mean()
    print(
        f"osservazioni libere {len(libere)} su {len(d)}, di specie d'acqua {len(acqua)}, uccelli {uccelli:.2%}"
    )
    titoli_dataset = salva_fonti(acqua)
    salva_specie(acqua, registro, titoli_dataset)
    salva_celle(acqua)


if __name__ == "__main__":
    main()
