# Barrette RP2040 × 2

Une petite carte longue, 22,86 × 99,70 mm, pour deux RP2040-Zero : A en haut, B en bas, retourné. Tout est symétrique : ce que A peut faire à B, B peut le faire à A (se parler, se redémarrer, se reprogrammer). Elle est conçue pour être commandée **nue**. On n'y soude que des pièces traversantes : barrettes de broches, cavaliers et, en option, deux optocoupleurs avec leurs résistances.

20 barrettes, soit 40 emplacements de modules, coûtent environ 10 $ port compris, livrées déjà découpées une à une (voir [Prix](#prix)). Les barrettes se relient ensuite entre elles par les bords, avec de simples cavaliers.

![dessus](docs/render-top.png) ![dessous](docs/render-bottom.png)

## Ce qu'il y a sur la barrette, de haut en bas

| Zone | Rôle |
|---|---|
| Module A | Le module se plante sur des barrettes femelles. Chaque broche a un trou « miroir » juste à côté, côté extérieur, pour y brancher un fil Dupont pendant que le module est en place. |
| Sous le module A | Emplacement d'un optocoupleur (PC817, boîtier DIP-4) et de sa résistance (1 kΩ) : B peut redémarrer A. |
| RUN A, B7>A | Pastille RUN A : un fil à souder vers le bouton RESET du module A. Cavalier B7>A : branche GP7 de B sur l'optocoupleur. |
| S0…S3 | Bus partagé : un cavalier entre la colonne A et la colonne S met GP26…29 de A sur la ligne S0…S3, de même pour B à droite. |
| 5V A\|VB\|B | Rail 5 V partagé VB, voir [Alimentation](#alimentation). |
| Bords gauche et droit | Les mêmes lignes GND, S0…S3, VB, GND, à 1,27 mm du bord, pour relier deux barrettes posées côte à côte. |
| LIEN A-B | Le damier : GP0…15 de A et de B (détails ci-dessous). |
| 3V3, rangée libre, G | Petite zone de prototypage : un rail 3,3 V, une rangée de trous libres, un rail de masse. |
| A7>B, RUN B | Le même dispositif de redémarrage, dans l'autre sens. |
| Sous le module B, module B | L'optocoupleur qui redémarre B, puis le module B. |

### Le damier de liaison A-B

GP0 à GP15 des deux modules sont rangés en damier. Chaque carré de 4 trous porte le numéro de sa paire n (0, 2, 4…14) :

```
A n     B n          cavaliers horizontaux : A n - B n  et  A n+1 - B n+1   (direct)
B n+1   A n+1        cavaliers verticaux   : A n - B n+1 et  B n - A n+1    (croisé)
```

- **Direct** relie chaque broche à la même broche de l'autre module : pratique pour le SPI, l'I2C, ou une broche qu'on recopie.
- **Croisé** échange les deux broches de la paire, donc TX et RX : GP0/1, 4/5, 8/9 et 12/13 sont des paires TX/RX d'UART. Un cavalier vertical sur chacune des deux colonnes du carré 0 fait une liaison série A↔B qui marche avec le même firmware des deux côtés.
- Sans cavalier, rien n'est relié. Chaque trou du damier sert alors de sortie pour un fil Dupont.
- Où qu'on pose un cavalier dans le damier, il relie toujours une broche de A à une broche de B, jamais deux broches du même module. On peut donc aussi relier deux carrés voisins sans risque.
- Pour un câblage quelconque (GP3 de A vers GP11 de B…), on retire les cavaliers et on tire un fil Dupont entre les deux trous.

GP26…29 n'ont pas de carré : ils passent par le bus. Deux cavaliers, A26–S0 puis S0–B26, relient GP26 de A à GP26 de B.

**Règle de placement, vérifiée par `gen/verify.py`** : sur toute la barrette, aucune position où tient un cavalier ne relie une alimentation (5V, 3V3, VB) à une broche GPIO. Des rangées vides séparent les blocs pour cela.

## Se reprogrammer l'un l'autre

Le RP2040-Zero ne sort ni SWD, ni RUN, ni BOOT sur ses broches. La méthode est donc logicielle, avec un petit coup de pouce matériel :

1. On flashe une fois chaque module par USB avec un **chargeur série** (par exemple [rp2040-serial-bootloader](https://github.com/usedbytes/rp2040-serial-bootloader)) suivi de l'application.
2. A et B se parlent en UART sur le carré 0 en croisé (GP0 = TX, GP1 = RX).
3. Pour reprogrammer B, A lui envoie une commande « redémarre dans le chargeur ». Si B est planté, A tire RUN de B à la masse par l'optocoupleur (GP7 de A, cavalier A7>B) en maintenant sa ligne TX basse. Le chargeur de B voit ce niveau bas au démarrage et reste en attente du nouveau firmware.
4. C'est symétrique : B fait la même chose à A avec son GP7.

Au-delà de deux modules, les barrettes se parlent par le bus S0…S3. Un module peut faire suivre une commande à son voisin, de proche en proche. Le seul cas qui demande une main humaine est un chargeur lui-même effacé : il faut alors appuyer sur BOOT et rebrancher en USB.

### Câbler le redémarrage (option)

- **Optocoupleur** : un PC817 en DIP-4 standard (rangées espacées de 7,62 mm, broches au pas de 2,54 mm), placé sous le module. Ce sont les tiens : des Sharp PC817, déjà utilisés dans [pc-power-controller](https://github.com/AnMaLeNo/pc-power-controller) pour « appuyer » sur le bouton d'alimentation d'un PC : ici, c'est le bouton RESET du module. Le point gravé sur le boîtier repère la broche 1 (anode de la LED) ; il va du côté de la pastille carrée, où la sérigraphie dessine l'encoche.
- **Résistance** : 1 kΩ, entre 330 Ω et 1 kΩ, en 1/4 W classique, pattes pliées au pas de 7,62 mm.
- **Pastille RUN** : un fil fin depuis le bouton RESET du module, côté qui n'est pas relié à la masse (vérifie au multimètre : c'est la patte qui n'est pas reliée à GND).
- **Cavalier A7>B** (ou B7>A) : sans lui, GP7 reste libre pour autre chose.
- Soude l'optocoupleur et la résistance **avant** les barrettes femelles : ils sont cachés sous le module. Le module, monté sur barrettes femelles, est à 11 mm au-dessus de la carte, et l'optocoupleur fait 4,5 mm de haut.

L'isolation de l'optocoupleur a une raison : si l'autre module est débranché, rien ne tire RUN vers le bas. Une liaison directe GPIO→RUN bloquerait le module tant que l'autre n'est pas alimenté.

## Relier plusieurs barrettes

- On les pose côte à côte, toutes dans le même sens (A en haut). Les rangées de bord GND, S0…S3, VB, GND d'une barrette et de sa voisine sont alors à 2,54 mm l'une de l'autre, et un cavalier les relie.
- Ne mets des cavaliers entre barrettes que sur ces rangées marquées. Plus haut et plus bas, les trous de bord sont les miroirs des modules, et deux barrettes voisines y présentent des broches différentes (par exemple GP0 de l'une en face du 5V de l'autre).
- Avec deux barrettes, tu as quatre modules qui partagent le bus. Chacun peut parler à tous, et chaque paire A/B peut se redémarrer.

## Alimentation

- **Par défaut**, chaque module est alimenté par son propre câble USB-C. Rien à faire.
- **VB** est le 5 V partagé, sur les bords et dans la rangée « 5V A|VB|B ». Un cavalier A–VB relie le 5 V de A au bus. Attention, la broche 5V du RP2040-Zero est le VBUS de son USB, sans diode. Ne relie jamais au bus deux modules branchés chacun sur un PC. Pour alimenter un module débranché depuis le bus, mets une diode Schottky (1N5819) à la place du cavalier, cathode côté module alimenté.
- **Rail 3V3 du proto** : un cavalier à gauche (A) ou à droite (B) choisit le régulateur qui l'alimente. Jamais les deux.
- **Masse** commune à toute la barrette, et entre barrettes par les rangées de bord.

## Ce que ça ne fait pas

- Pas de second port USB intégré. Pour un USB de plus par module (PIO-USB, en hôte ou en périphérique), on relie deux broches consécutives, par exemple GP14/GP15, plus 5V et GND, à un connecteur USB-A en module avec des fils Dupont. La zone de prototypage peut accueillir les résistances de 22 Ω conseillées.
- Pas de bouton BOOT commandé à distance : seulement RUN.
- Le RP2040 est en USB « Full Speed » (12 Mbit/s) : suffisant pour clavier, souris, manette ou petite clé USB, pas pour un disque rapide.

## Pièces à acheter (par barrette)

| Pièce | Quantité | Remarque |
|---|---|---|
| Barrette femelle 1×9, 2,54 mm | 4 | 2 par module |
| Barrette femelle 1×5 | 2 | rangée du bas de chaque module |
| Barrettes mâles sécables | ~60 broches | damier, bus, bords, proto, selon l'usage |
| Cavaliers 2,54 mm | une dizaine | |
| PC817 DIP-4 + résistance 1 kΩ | 0 à 2 | redémarrage croisé |
| Fil fin | 2 × 5 cm | RUN |

Rien n'est soudé par JLCPCB : pas de frais d'assemblage.

## Prix

Devis relevés le 2026-11-28 sur jlcpcb.com (compte déconnecté, rien mis au panier). Paramètres : FR-4, 2 couches, 1,6 mm.

**Choix retenu : 20 barrettes livrées séparées.** JLCPCB les découpe une à une à la fraise, il n'y a rien à casser. Les bords sont nets et ébavurés : deux barrettes se posent bord à bord sans retouche.

| Commande | Prix |
|---|---|
| **20 barrettes séparées** (`fab/stick-gerbers.zip`, « Single PCB », quantité 20), finition OSP ou HASL | **8,90 $** (4,00 $ frais d'ingénierie + 4,40 $ carte + 0,50 $ ébavurage) |
| 10 barrettes séparées | 5,20 $ |
| 5 barrettes séparées | 4,10 $ |
| Pour comparer : 5 plaques de 4 barrettes en V-cut (20 barrettes), OSP / HASL | 8,40 $ / 9,70 $ |
| Port « Global Standard Direct Line », France, 10 à 12 jours ouvrés | 1,50 $ (promotion, prix barré 7,67 $) |
| **Total, 20 barrettes séparées** | **10,40 $** |

L'offre promotionnelle de JLCPCB vaut pour 5 ou 10 cartes d'au plus 100 × 100 mm, chacune étant un seul circuit : la barrette en profite (ligne « Special Offer » du devis : 4,00 $ pour 5, 5,00 $ pour 10). Au-delà, et pour toute plaque « Panel by Customer », le prix redevient normal (frais d'ingénierie + carte). Pour démarrer, 5 ou 10 barrettes (10 à 20 modules) suffisent largement.

La plaque V-cut ne fait gagner que 0,50 $ en OSP, et coûte plus cher en HASL. En échange, il faudrait casser 15 lignes de découpe à la main, avec des pastilles à 0,5 mm du trait. Elle n'a d'intérêt que pour garder quatre barrettes soudées ensemble : voir [Plaque V-cut](#plaque-v-cut-option).

Le prix « appli bureau » (JLCONE) annoncé est de 2 $ plus bas. Les coupons du compte (6 $ sur les PCB) n'ont pas été appliqués : le compte était déconnecté au moment du devis.

OSP ou HASL : au même prix, prends **HASL**. Il se soude plus facilement au fer et se conserve mieux avant soudure.

## Commander

1. Sur jlcpcb.com, envoie `fab/stick-gerbers.zip`. La taille détectée doit être 99,7 × 22,86 mm.
2. Laisse Delivery Format sur « **Single PCB** » et choisis PCB Qty **20**.
3. Choisis la finition HASL(with lead). Garde le reste par défaut.

Le cuivre est à au moins 0,4 mm du bord. Pour un bord fraisé, JLCPCB demande 0,2 mm.

### Plaque V-cut (option)

`fab/stick-panel-gerbers.zip` met 4 barrettes côte à côte avec des V-cuts : « Panel by Customer », Column 4, Row 1, remarque `V-cut along the 3 internal vertical lines of the outline layer (4 identical boards).` Les lignes traversent toute la plaque, sans écart entre les barrettes, et le cuivre reste à au moins 0,4 mm de chaque ligne (pastilles de bord à 0,52 mm), comme le demande JLCPCB. Pour séparer les barrettes : avant toute soudure, poser la ligne sur le bord d'une table ou dans un étau, le long de la mâchoire, puis plier d'un coup net, une ligne à la fois en commençant par celle du milieu.

## Fichiers

- `stick.kicad_pcb` : une barrette. `stick-panel.kicad_pcb` : la plaque de 4 (option).
- `fab/stick-gerbers.zip` est celui à commander (20 barrettes séparées). `fab/stick-panel-gerbers.zip` contient la plaque V-cut.
- `docs/gabarit-1-1.pdf` : à imprimer à 100 % pour poser un module dessus et vérifier les trous.
- `gen/design.py` décrit tout : grille, broches, trous, nets. `gen/build.py` dessine la carte, Freerouting la route, et `gen/verify.py` la contrôle. `gen/panel.py` fait la plaque, `gen/fab.sh` les fichiers.
- Pour tout refaire : `make` (KiCad 9, Java, Freerouting). Pour un simple changement de sérigraphie : `make finish panel check fab`.

## Vérifications

- DRC KiCad : 0 violation et 0 connexion manquante, sur la barrette comme sur la plaque. Règles calées sur JLCPCB : 0,11 mm entre pistes (minimum JLCPCB 0,10 mm), pistes de 0,15 mm, 0,25 mm entre trous de vias (minimum 0,2 mm), cuivre à 0,4 mm du bord (assez pour un bord fraisé comme pour un V-cut).
- `gen/verify.py` refait la liste de chaque trou et de chaque broche à partir de `design.py` et la compare à la carte. Il contrôle aussi le damier et l'absence de position de cavalier alimentation↔GPIO. Il a été testé en modifiant volontairement des nets.
- Non vérifié physiquement : la carte n'est pas encore fabriquée. Avant de commander, imprime le gabarit et pose un module dessus.
