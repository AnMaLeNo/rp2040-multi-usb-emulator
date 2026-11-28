# OmniStick v1.0 — PCB Modulaire Symétrique & Chaînable pour 2 × RP2040-Zero

**OmniStick** est un PCB nu **tout-en-un, réversible à 180°, soudable à la main** au format **`25.0 × 100.0 mm`**, panélisé par **4 cartes côte à côte** sur un panneau **`100.0 × 100.0 mm` (V-Cut)** afin de rentrer dans le tarif promotionnel JLCPCB 100×100 mm (soit **20 cartes par commande de 5 panneaux**).

Conçu autour de **deux modules RP2040-Zero tête-bêche (`MOD_A` et `MOD_B`, USB-C vers l'extérieur)**, d'un **moat d'isolation galvanique central de `5.2 mm` (`y = 47.4..52.6 mm`)**, d'un **bus latéral `1×7` au pas `2.54 mm`** sur les quatre bords (`J_LA`, `J_RA`, `J_LB`, `J_RB`) formant une grille **`2×7` exacte (`2.54 mm`)** entre deux cartes voisines, et de **deux zones de prototypage `5×3` (`PROTO_A`, `PROTO_B`)**.

---

## Aperçus générés directement depuis les `.kicad_pcb`

| Face Dessus (`F.Cu`) | Face Dessous (`B.Cu`, miroir) | Panneau JLCPCB 4-up (`100 × 100 mm`) |
| :---: | :---: | :---: |
| ![Top Render](docs/render-top.svg) | ![Bottom Render](docs/render-bottom.svg) | ![Panel 4-up](docs/render-panel-4up.svg) |

> Un gabarit papier à l'échelle exacte 1:1 est disponible dans [`docs/gabarit-1-1.svg`](docs/gabarit-1-1.svg) pour vérifier physiquement le placement de deux RP2040-Zero et de 4 optocoupleurs DIP-4 avant fabrication.

---

## 1. Architecture symétrique & deux modes sur le même PCB nu

Les deux moitiés **Zone A (`MOD_A`, haut)** et **Zone B (`MOD_B`, bas)** sont symétriques par rotation de 180° autour du centre `(12.5, 50.0)`. Chaque RP2040-Zero peut contrôler, réinitialiser (`RUN`) et reflasher l'autre via `BOOTSEL`/`SWD`/UART ou SPI/PIO selon le mode choisi au montage :

### Mode A — Direct Haute Vitesse (0 optocoupleur)
- **Composants à souder** : 4 × résistances `1206` **`220 Ω`** sur `B.Cu` (`R_HS0..R_HS3`) + cavalier/pont sur **`JP_GND`** (relie `GND_A` et `GND_B`) + éventuellement **`JP_5V`** (partage du bus `5V_BUS` si alimentation commune). **Ne pas souder `U1..U4` ni les composants d'optocoupleur.**
- **Signaux reliés directement entre A et B** :
  - `R_HS0` : `A_GP15 ↔ B_GP12`
  - `R_HS1` : `A_GP12 ↔ B_GP15`
  - `R_HS2` : `A_GP13 ↔ B_GP13`
  - `R_HS3` : `A_GP14 ↔ B_GP14`
- **Protocoles possibles** : `SPI1` matériel bidirectionnel 10–20 MHz (`SCK/MOSI/MISO/CS` selon quel côté est maître), UART PIO rapide, bus parallèle 4 bits PIO, ou émulation/contrôle SWD/UART entre `A` et `B`.

### Mode B — Isolation Galvanique Totale (Mac ↔ Windows, mesures isolées)
- **Composants à souder** : 4 × optocoupleurs **DIP-4 `PC817`** (`U1..U4`) traversant le moat central + les résistances `1206` de polarisation/pull-up côté dessus (`F.Cu`) + condensateurs `100 nF` (`C_A`, `C_B`). **Laisser `R_HS0..3`, `JP_GND` et `JP_5V` ouverts.**
- **Zéro connexion électrique entre `GND_A`, `5V_A`, `3V3_A` et `GND_B`, `5V_B`, `3V3_B`** : aucune boucle de masse ni fuite de courant entre deux machines (ex. MacBook Air d'un côté, PC Windows de l'autre).
- **Canaux isolés symétriques** :
  - `U1` (`UART0 A → B`) : `A_GP12` (`UART0 TX`) → LED via `R_LED1 (220 Ω)` / `R_TX1 (10 kΩ)` → phototransistor vers `B_GP13` (`UART0 RX`) + pull-up `R_PU1 (1 kΩ)`.
  - `U2` (`UART0 B → A`) : `B_GP12` (`UART0 TX`) → LED via `R_LED2 (220 Ω)` / `R_TX2 (10 kΩ)` → phototransistor vers `A_GP13` (`UART0 RX`) + pull-up `R_PU2 (1 kΩ)`.
  - `U3` (`Reset isolé A → B`) : `A_GP10` → `R_RST1 (470 Ω)` (`R_PD1 10 kΩ` pull-down) → phototransistor `U3.4` (`R_P1 100 Ω`) → `PAD_RUN_B` (fil volant court vers le test-pad `RUN` sous `MOD_B`, ou pour entrer en mode `BOOTSEL` via `RP2040` watchdog/ROM).
  - `U4` (`Reset isolé B → A`) : `B_GP10` → `R_RST2 (470 Ω)` (`R_PD2 10 kΩ` pull-down) → phototransistor `U4.4` (`R_P2 100 Ω`) → `PAD_RUN_A` (fil volant vers `RUN` de `MOD_A`).

### Détection matérielle d'identité A vs B (`GP11`)
- `R_ID_A` (`100 kΩ`) tire `A_GP11` vers **`GND_A` (`0`)**.
- `R_ID_B` (`100 kΩ`) tire `B_GP11` vers **`3V3_B` (`1`)**.
- Le même firmware compilé une seule fois sait automatiquement s'il s'exécute sur la moitié A (`0`) ou B (`1`).

---

## 2. Brochage complet & Connecteurs

### Slots RP2040-Zero (`MOD_A` & `MOD_B`) + Miroirs 2.54 mm
Chaque broche `P1..P23` du RP2040-Zero dispose d'un **pad miroir `M1..M23`** à exactement **`2.54 mm`** vers l'extérieur (trous `1.0 mm` compatibles headers droits/coudés, fils Dupont ou prototypage) :

| Broche | Nom RP2040 | Rôle sur OmniStick | Libre ? |
| :--- | :--- | :--- | :---: |
| `1..3` | `5V`, `GND`, `3V3` | Alimentation locale du domaine (`5V_A/B`, `GND_A/B`, `3V3_A/B`) | Domaine |
| `4..7` | `GP29..GP26` (`ADC3..0`) | **100 % libres** (reliés uniquement `P ↔ M` pour proto/capteurs analogiques) | Libre |
| `8` | `GP15` | Lien inter-MCU `R_HS0` (`A_GP15 ↔ B_GP12`) / `R_HS1` (`B_GP15 ↔ A_GP12`) | Inter-MCU |
| `9` | `GP14` | Lien inter-MCU `R_HS3` (`A_GP14 ↔ B_GP14`) | Inter-MCU |
| `10..13` | `GP0..GP3` | **100 % libres** (PIO-USB host/device auxiliaire, SWD, UART, PWM, NeoPixel…) | Libre |
| `14..17` | `GP4..GP7` | **Bus latéral modulaire `BUS0..BUS3`** (`SPI0` / `I2C0` / `UART1` / PIO 4 bits) vers `J_L` & `J_R` | Bus multi-cartes |
| `18` | `GP8` | **`CHAIN_IN`** sur `J_LA.7` / `J_LB.1` (+ `R_CH_A/B 10 kΩ` pull-up vers `3V3`) | Chaînage |
| `19` | `GP9` | **`CHAIN_OUT`** sur `J_RA.7` / `J_RB.1` | Chaînage |
| `20` | `GP10` | Commande Reset isolé (`U3` côté A, `U4` côté B) + libre si `R_RST`/`R_PD` absents | Reset / Libre |
| `21` | `GP11` | ID matériel (`A = GND` via `R_ID_A`, `B = 3V3` via `R_ID_B`) | ID / Libre |
| `22` | `GP12` | `UART0 TX` isolé (`U1`/`U2`) ou `R_HS` en mode direct | Inter-MCU |
| `23` | `GP13` | `UART0 RX` isolé (`U1`/`U2`) ou `R_HS2` en mode direct | Inter-MCU |

### Headers latéraux de chaînage (`J_LA`, `J_RA`, `J_LB`, `J_RB` — `1×7`, `x = 1.27 / 23.73 mm`)
Deux cartes placées bord-à-bord (y compris **avant séparation sur le panneau 4-up**) mettent leurs headers face à face au pas exact **`2 × 2.54 mm`** (`1.27 + 1.27 = 2.54 mm`), reliables par de simples **cavaliers 2.54 mm** :

| Rangée (haut → bas) | Zone A (`J_LA` gauche / `J_RA` droite) | Zone B (`J_LB` gauche / `J_RB` droite) |
| :---: | :--- | :--- |
| `1` | `5V_BUS_A` (`5VB`) | `B_GP8` (`CI`, gauche) / `B_GP9` (`CO`, droite) |
| `2` | `GND_A` | `B_GP7` (`BUS3`) |
| `3` | `A_GP4` (`BUS0`) | `B_GP6` (`BUS2`) |
| `4` | `A_GP5` (`BUS1`) | `B_GP5` (`BUS1`) |
| `5` | `A_GP6` (`BUS2`) | `B_GP4` (`BUS0`) |
| `6` | `A_GP7` (`BUS3`) | `GND_B` |
| `7` | `A_GP8` (`CI`, gauche) / `A_GP9` (`CO`, droite) | `5V_BUS_B` (`5VB`) |

> Chaque carte possède son propre daisy-chain d'auto-énumération (`CHAIN_OUT` → `CHAIN_IN` de la carte suivante) pour adresser automatiquement `Stick #1, #2, #3, #4…` dès le boot.

### Alimentation modulaire (`PWR_A`, `PWR_B`, `D1`, `D2`, `JP_5V`, `JP_GND`)
- **`PWR_A` / `PWR_B` (`1×3`)** : broches `[5V, 5V_BUS, DIO]`.
  - Cavalier `1–2` (`5V ↔ 5V_BUS`) : le MCU alimente directement le rail partagé `5V_BUS` (ou est alimenté par lui).
  - Cavalier `2–3` (`5V_BUS ↔ DIO`) : passe par la diode Schottky **`1N5819`** (`D1` / `D2`), permettant d'injecter du 5 V vers une carte esclave sans retour de courant vers l'USB hôte !
- **`PAD_RUN_A / B`** et **`PAD_3V3_A / B`** : pads dédiés à `y = 27.49` / `72.51` pour le reset matériel (`RUN`) et l'accès `3V3`.
- **`PROTO_A` & `PROTO_B` (`5 × 3` pastilles `2.54 mm`)** : matrice libre de 15 trous de chaque côté pour souder boutons, LEDs, capteurs I2C/ADC, résistances PULL-UP/DOWN, connecteurs JST ou MOSFETs.

---

## 3. Plus de 20 cas d'usage possibles avec ce même PCB

1. **KVM matériel Mac ↔ Windows isolé galvaniquement** : `MOD_A` sur Mac (CDC/WebUSB/socket), `MOD_B` sur PC Windows émulant clavier + souris + molette + raccourcis sans aucun partage de masse USB (`U1`/`U2` + `U3`/`U4`).
2. **Émulateur de périphériques complets (volant FFB, HOTAS, manette Xbox/Switch, tablette)** : `MOD_B` présente n'importe quel descripteur HID/USB ; `MOD_A` pilote ou rejoue les séquences depuis le Mac.
3. **Chaînage multi-hôtes 1 → 3+ PCs (4-up ou multi-cartes)** : 1 RP2040-Zero sur MacBook pilote **3 à 7 RP2040-Zero** reliés par cavaliers sur `BUS0..3` + `CHAIN_IN/OUT`, branchés chacun sur un PC Windows/Linux différent (ferme de test, multi-PC KVM, automatisation).
4. **Boucle autonome Agent IA (`flash → reset → test HID/USB → capture`)** : un agent connecté côté `MOD_A` peut réinitialiser/flasher `MOD_B` (`RUN` + commande UART/BOOTSEL ou mode direct `SWD/SPI`), vérifier sa ré-énumération USB et itérer automatiquement sur du firmware.
5. **Programmateur/Débogueur `Picoprobe` CMSIS-DAP intégré** : en mode direct ou via 2 fils `PROTO` vers `SWCLK/SWDIO` du slot voisin.
6. **Pont USB-UART bidirectionnel isolé (`U1`/`U2`)** : console série isolée entre un hôte de dev et une cible alimentation secteur / batterie / moteur.
7. **Passerelle SPI haute vitesse 10–20 MHz (`R_HS0..3`)** : streaming de trames ou émulation mémoire/bus entre deux RP2040 à latence sub-microseconde.
8. **Sniffer / Analyseur logique / Injecteur de fautes USB-PIO** : `GP0..3` libres sur les deux moitiés pour greffer du USB-Host / Device logiciel en PIO (`Pico-PIO-USB`) sur la zone `PROTO`.
9. **Simulateur de périphériques multiples sur un seul câble/hub** : plusieurs cartes chaînées sur `5V_BUS` partageant un bus I2C/SPI commun tout en présentant N périphériques USB distincts.
10. **Banc de test automatisé (HIL — Hardware-in-the-Loop)** : `MOD_A` pilote des entrées/ADC (`GP26..29`) ou PWM sur `MOD_B` via `PROTO_A/B` et mesure la réponse USB côté hôte.
11. **Clavier / Macro-pad programmable avec co-processeur** : gestion matrices touches sur `MOD_B` (`PROTO_B`) et logique macro/Bluetooth/serial sur `MOD_A`.
12. **Périphérique MIDI / Audio / DMX isolé** : isolation de boucle de masse (hum 50/60 Hz éliminé) grâce aux 4 optocoupleurs + `PROTO`.
13. **Adaptateur multi-bus (USB → SPI + I2C + UART + GPIO)** : jusqu'à 2 contrôleurs USB indépendants exposant `BUS0..3` à des capteurs soudés sur `PROTO_A/B`.
14. **Duplication / Miroir d'événements HID (1 source → N machines simultanées)** : diffuser les mêmes frappes clavier/souris vers 2–4 machines en parallèle via le bus latéral `J_LA/RA`.
15. **Passerelle réseau série / SLIP / RNDIS isolée** entre deux sous-réseaux air-gapped (uniquement UART optique `PC817` entre A et B).
16. **Sonde de tension / oscilloscope basse fréquence isolé** : `MOD_B` lit `GP26..29` (ADC 12-bit) sur une cible non référencée à la terre, et transmet les échantillons opto-isolés à `MOD_A`.
17. **Chargeur / Séquenceur d'alimentation multi-cartes** via `1N5819` (`PWR_A`/`PWR_B`) pour alimenter un banc de cartes esclaves sans alimenter leur port USB hôte amont.
18. **Micro-rack modulaire sur le panneau 4-up brut** : utiliser le panneau `100 × 100 mm` entier (sans même casser les V-cuts !) avec 8 RP2040-Zero déjà alignés en matrice `2×4` prêts pour cavaliers.
19. **Outil de fuzzing USB isolé** : injecter des descripteurs malformés sur une machine de test sans risquer l'alimentation USB de la machine hôte de pilotage.
20. **Carte pédagogique dual-MCU** : apprentissage PIO, SPI, I2C, opto-isolation et soudure SMD `1206` à moindre coût (~0.10–0.20 € par PCB).

---

## 4. Nomenclature (BOM) selon le mode de montage

### Base commune (pour 1 OmniStick)
| Réf | Composant | Qté | Notes soudure main |
| :--- | :--- | :---: | :--- |
| `MOD_A`, `MOD_B` | Module RP2040-Zero | 2 | À souder à plat (castellated) ou sur barrettes femelles 2.54 mm |
| `J_LA`, `J_RA`, `J_LB`, `J_RB` | Barrette mâle `1×7` pas `2.54 mm` | 4 | Optionnel selon chaînage voulu (cavaliers `2.54 mm`) |
| `R_ID_A`, `R_ID_B` | Résistance `1206` **`100 kΩ`** | 2 | Recommandé (détection auto `GP11 = 0` côté A, `1` côté B) |
| `C_A`, `C_B` | Condensateur `1206` **`100 nF`** | 2 | Découplage `3V3` local |

### Complément Mode Direct HS (sans optocoupleurs)
- `R_HS0..R_HS3` : **4 × `1206` `220 Ω`** sur `B.Cu` (ou simple fil/0 Ω si confiance totale).
- `JP_GND` : **cavalier 2.54 mm** (ou pont de soudure) fermé.

### Complément Mode Isolé Galvanique (`PC817`)
- `U1..U4` : **4 × `PC817` DIP-4** (ne pas souder `R_HS0..3`, laisser `JP_GND` & `JP_5V` ouverts).
- `R_LED1`, `R_LED2` : **2 × `1206` `220 Ω`**.
- `R_TX1`, `R_TX2`, `R_PD1`, `R_PD2`, `R_CH_A`, `R_CH_B` : **6 × `1206` `10 kΩ`**.
- `R_PU1`, `R_PU2` : **2 × `1206` `1 kΩ`**.
- `R_RST1`, `R_RST2` : **2 × `1206` `470 Ω`**.
- `R_P1`, `R_P2` : **2 × `1206` `100 Ω`** (+ fils courts vers `PAD_RUN_A/B` si reset matériel requis).
- `D1`, `D2` : **2 × diode Schottky `1N5819`** + `PWR_A/B` (`1×3`) si chaînage d'alimentation `5V_BUS` nécessaire.

---

## 5. Génération, vérification et commande JLCPCB

### Régénérer et vérifier localement
Depuis `hardware/omnistick/` :
```sh
make all      # génère les .kicad_pcb, exécute verify.py, génère les 4 SVG docs/
make check    # vérifie connectivité 100%, distances euclidiennes >= 0.15mm, moat et DFM
make fab      # exporte les archives Gerber+Drill dans fab/ (nécessite kicad-cli)
```

Résultats actuels de `python3 gen/verify.py` :
- **58 nets / 228 pads / 625 segments / 78 vias** : **100 % routés** (`0` erreur de connectivité).
- **Clearance minimale cuivre-à-cuivre** : **`0.151 mm`** (spécification JLCPCB 2 couches ≥ `0.15 mm`).
- **Marge bord & V-Cut** : **`0.495 mm`** (≥ `0.40 mm` requis pour V-Cut sans bavure).
- **Moat galvanique `y = 47.4..52.6 mm`** : **0 piste / 0 via / 0 plan** côté A ou B traversant la barrière centrale.

### Paramètres JLCPCB pour le panneau 4-up (`omnistick-panel-4up.kicad_pcb`)
- **Dimensions** : `100.0 × 100.0 mm`, **2 couches**, **FR-4 `1.6 mm`**, cuivre `1 oz`.
- **Panel by Customer** : **Yes**, `Column: 4`, `Row: 1`, **V-Cut uniquement** (pas d'onglets/mouse-bites, séparation nette à `x = 25, 50, 75 mm`, largeur unitaire `25 mm ≥ 15 mm` → pas de surcharge petite carte).
- **Quantité** : `5` panneaux = **20 PCB OmniStick** prêts à câbler.
