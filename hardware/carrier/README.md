# Carte porteuse pour 5 RP2040-Zero

Une carte 2 couches de 94 × 100 mm qui reçoit jusqu'à cinq modules RP2040-Zero : un **hub**, branché à la machine qui pilote (le MacBook), et quatre **cibles** (T1 à T4), branchées à la machine testée, qui se font passer pour les périphériques USB que le hub leur demande d'être.

![La carte vue de dessus](docs/render-top.png)

Tout fonctionne avec un seul module comme avec les cinq : un emplacement vide ne gêne pas les autres.

## Ce que la carte relie

| | Hub | Chaque cible | À quoi ça sert |
|---|---|---|---|
| **Liaison** (4 fils par cible) | T1 : GP0–3, T2 : GP4–7, T3 : GP8–11, T4 : GP12–15 | GP12–15 | Le canal rapide hub ↔ cible, un par cible, tous utilisables en même temps |
| **Bus** (4 fils communs) | GP26–29 | GP8–11 | Synchronisation, interruptions, I2C, dialogue entre cibles sans passer par le hub |
| **USB auxiliaire** | GP28 (D+), GP29 (D−), GP27 (pull-up) | GP0 (D+), GP1 (D−), GP2 (pull-up), GP3 (alimentation du port) | Un second port USB par module, émulé par PIO, hôte ou périphérique |
| **Libres** | aucune | GP4–7 et GP26–29 | Ce que tu veux : elles sont sorties sur les trous miroir, étiquetées |

## Toutes les broches du RP2040-Zero, une par une

Le module a 30 GPIO. Voici ce que chacune devient sur une cible :

| Broches | Sur la carte | Libérable ? |
|---|---|---|
| GP0, GP1 | D+ / D− du port USB auxiliaire | oui, si le port ne sert pas (rien n'est soudé sur ces lignes tant qu'on ne pose pas les résistances) |
| GP2 | pull-up 1,5 kΩ du port auxiliaire | oui, même condition |
| GP3 | interrupteur 5 V du port auxiliaire | oui, si l'interrupteur n'est pas monté |
| GP4–GP7 | **libres** | — UART1 sur GP4/5, I2C sur GP4/5 ou GP6/7, PWM partout |
| GP8–GP11 | bus commun BUS0–3 | oui, en coupant le cavalier en série |
| GP12–GP15 | liaison avec le hub (et reprogrammation, voir plus bas) | oui, en coupant le cavalier en série |
| GP16 | LED RGB du module (WS2812) | non, mais elle sert de voyant |
| GP17–GP25 | petites pastilles sous le module | non : inaccessibles avec des barrettes, il faudrait souder un fil fin dessous |
| GP26–GP29 | **libres** | — ce sont les 4 entrées analogiques (ADC0–3) |
| RUN, BOOT, SWD | sur les boutons et la puce seulement | non |

Sur le hub, les 20 broches accessibles sont prises (16 pour les liaisons, 4 pour le bus).

Le détail fil par fil de la liaison, pour la cible *n* (hub : broche 4*n*−4 + décalage) :

| Hub | Cible | SPI (hub maître, cible esclave) | UART de la cible |
|---|---|---|---|
| +0 | GP15 | MISO (SPI RX du hub ← SPI1 TX) | RTS |
| +1 | GP13 | CSn | RX |
| +2 | GP14 | SCK | CTS |
| +3 | GP12 | MOSI (SPI TX du hub → SPI1 RX) | TX |

Ce choix de broches fait que le **SPI matériel** marche des deux côtés sans PIO : SPI0 du hub sur les groupes GP0–3 et GP4–7, SPI1 sur GP8–11 et GP12–15, SPI1 esclave sur les cibles. Tout autre protocole (UART, 4 bits en parallèle, protocole maison) passe par PIO, qui accepte n'importe quelle broche.

Le bus va par paires I2C des deux côtés : BUS0/BUS1 = SDA/SCL (GP26/27 au hub, GP8/9 aux cibles), BUS2/BUS3 = SDA/SCL (GP28/29 et GP10/11).

## Pourquoi cette architecture, et ce qu'elle ne peut pas faire

- **Le plafond de vitesse est l'USB lui-même.** Le port USB d'un RP2040 est en Full Speed : 12 Mbit/s, soit environ 1 Mo/s utile, côté Mac comme côté machine testée. Une liaison SPI à 4 fils passe 10 à 20 Mbit/s par cible. Les 4 cibles réunies ne peuvent donc jamais recevoir plus que ce que le port USB du hub laisse entrer : ajouter des fils par cible n'apporterait rien.
- **Il n'y a pas de compromis vitesse / nombre de cibles à arbitrer**, donc pas besoin de variantes de carte ni d'emplacements décalés. Les broches d'un RP2040 se réaffectent par logiciel : un seul câblage, le plus riche, donne toutes les configurations. C'est ce qui remplace l'idée d'empreintes décalées de quelques millimètres — elle est faisable, mais elle ne ferait gagner que ce que le logiciel donne déjà sans rien débrancher.
- **Le hub a 20 broches, toutes prises** (16 pour les liaisons, 4 pour le bus). Son port USB auxiliaire partage donc GP27–29 avec BUS1–3 : on utilise l'un ou l'autre. BUS0 reste disponible dans les deux cas.
- **Le RP2040-Zero ne sort ni RUN, ni BOOT, ni SWD.** La reprogrammation des cibles par le hub passe donc par un chargeur logiciel, et le reset matériel par un fil soudé sur le bouton RESET (chapitre « Reprogrammer et redémarrer les cibles depuis le Mac »).
- **Les masses sont communes.** Les deux ordinateurs sont reliés par leur masse à travers la carte, comme avec n'importe quel appareil USB non isolé.

## Configurations possibles, des plus simples aux plus bizarres

Toutes passent par le firmware ; la colonne de droite dit ce qu'il faut côté matériel.

| Configuration | Ce que ça fait | Matériel |
|---|---|---|
| Émulateur multi-périphériques | Le Mac pilote le hub ; chaque cible se présente à la machine testée comme clavier, souris, manette, volant, clé USB, carte son, port série… | rien de plus |
| Tout sur le même ordinateur | Hub et cibles branchés à la même machine : elle se pilote elle-même | rien de plus |
| Jusqu'à 9 périphériques à la fois | Chaque cible présente deux périphériques, l'un par sa prise, l'autre par son port auxiliaire ; le hub en ajoute un sur le sien | port auxiliaire monté |
| Homme du milieu USB | Un vrai clavier (ou autre) branché sur le port auxiliaire d'une cible ; la cible le représente à la machine testée par sa propre prise. Le hub voit tout le trafic, peut le modifier, le retarder ou injecter des touches | port auxiliaire, cavalier AUX–5V, GP3 |
| Débrancher un vrai appareil par logiciel | L'interrupteur coupe et rétablit le 5 V du port auxiliaire : test de reconnexion, de coupure en pleine écriture… | interrupteur monté |
| Pont entre deux ordinateurs | T1 sur le PC A, T2 sur le PC B, reliées par le bus : transfert de fichiers, clavier et souris partagés | rien de plus |
| Lire une vraie clé USB ou un vrai clavier depuis le Mac | Une cible sans ordinateur, alimentée par la carte, sert d'hôte USB sur son port auxiliaire ; le hub relaie au Mac | cavaliers BUS–5V (cible) et 5V–DIO (hub) ou bornier |
| Carte réseau USB | Une cible se présente comme adaptateur Ethernet (CDC-NCM) : l'agent injecte et lit du trafic réseau sur la machine testée | rien de plus |
| Analyseur logique | Une cible flashée en analyseur logique (par exemple le projet LogicAnalyzer, ou sigrok-pico) mesure les signaux branchés sur ses broches libres, ou espionne le bus | barrettes mâles |
| Sonde de débogage | Une cible flashée en debugprobe programme et débogue un autre microcontrôleur câblé sur ses broches libres | barrettes mâles (firmware à recompiler pour ces broches) |
| Pont I2C / SPI / UART pour l'agent | Le hub pilote le connecteur BUS : capteurs, EEPROM, écran, autre carte | pull-up 2,2 kΩ pour l'I2C |
| Mesures analogiques | Les 4 entrées analogiques libres de chaque cible (GP26–29) mesurent des tensions | barrettes mâles, pont diviseur au-delà de 3,3 V |
| Usine à firmwares | Le Mac reprogramme et redémarre chaque cible à travers le hub, sans toucher au PC testé : un agent peut écrire un firmware, le flasher, le tester et recommencer | chargeur dans les cibles ; fil RUN et cavalier RST pour le reset matériel |
| Plusieurs cartes chaînées | Deux cartes reliées par leurs connecteurs BUS : 8 cibles, deux hubs | un câble 6 fils |

Ce qui reste impossible, quelle que soit la configuration :

- **L'USB rapide.** Le RP2040 est limité au Full Speed (12 Mbit/s). Un périphérique émulé ne dépasse pas environ 1 Mo/s, et un vrai périphérique branché en hôte doit accepter le Full ou le Low Speed (claviers, souris, manettes, la plupart des clés USB : oui ; webcams et disques rapides : non).
- **Déboguer une cible pas à pas depuis le hub** (SWD non sorti). La reprogrammation et le redémarrage, eux, sont possibles : voir le chapitre dédié.
- **Couper l'alimentation d'une cible** : elle vient de l'ordinateur testé, par son propre câble.

## Reprogrammer et redémarrer les cibles depuis le Mac

But : le hub est branché au Mac, les cibles à un PC Windows, et c'est depuis le Mac qu'on charge un nouveau programme dans n'importe quelle cible.

### Pourquoi il faut un chargeur à nous

Un RP2040 ne sait recevoir un programme de l'extérieur que de deux façons :
- par **USB**, en mode BOOTSEL (le lecteur RPI-RP2) : mais la prise USB d'une cible est branchée au PC testé, pas au hub ;
- par **SWD**, l'interface de débogage : mais le RP2040-Zero ne la sort sur aucune broche ni pastille.

On met donc dans chaque cible un petit **chargeur** (bootloader) au début de sa mémoire flash, qui reçoit le programme par la liaison avec le hub, l'écrit derrière lui et le lance. Le chemin devient :

```
Mac --USB--> hub --liaison (UART)--> chargeur de la cible --> flash de la cible --> redémarrage
```

La liaison s'utilise alors ainsi (cible *n*, hub : broche 4*n*−4 + décalage) :

| Ligne | Cible | Rôle pendant la reprogrammation |
|---|---|---|
| +3 | GP12 (UART0 TX) | données de la cible vers le hub |
| +1 | GP13 (UART0 RX) | données du hub vers la cible |
| +2 | GP14 | « reste dans le chargeur » : le hub la tient à 1 pendant le démarrage |
| +0 | GP15 | libre, ou commande du reset matériel (ci-dessous) |

À 3 Mbit/s (l'UART du RP2040 monte jusqu'à environ 7 Mbit/s), le transfert d'un programme courant de 100 à 300 Ko prend une seconde environ ; l'effacement et l'écriture de la flash ajoutent un temps du même ordre. Ce sont des estimations, pas des mesures.

### Les trois façons d'entrer dans le chargeur

1. **La cible répond** : le hub lui envoie une commande ; son programme écrit un mot dans un registre qui survit au redémarrage (le « scratch » du watchdog) et redémarre. Le chargeur voit le mot et attend le nouveau programme.
2. **La cible est plantée**, mais son programme a activé le watchdog (règle à imposer à tous les programmes de cible) : elle redémarre seule au bout de quelques centaines de millisecondes. Le hub tient la ligne +2 à 1, donc le chargeur reste en attente au lieu de relancer le programme planté.
3. **La cible est plantée sans watchdog** : le hub la redémarre par le matériel (paragraphe suivant).

Le chargeur ne lance le programme que si sa somme de contrôle est bonne : une mise à jour coupée en plein milieu laisse la cible dans le chargeur, prête à recommencer.

### Le reset matériel par le hub (optionnel, par cible)

La broche RUN du RP2040 (celle du bouton RESET) ne sort pas du module. Pour que le hub puisse vraiment redémarrer une cible :

1. Souder un fil fin (fil à wrapper, 30 AWG) entre le bouton **RESET** du module, côté RUN, et la pastille **RUN** de la carte, à côté du module. Le bouton a quatre pattes : deux sont reliées à la masse (vérifie au multimètre la continuité avec une broche G), les deux autres sont RUN.
2. Ponter à l'étain le cavalier **RST** (dans la marge, près du module).

La ligne +0 du hub commande alors un transistor 2N7002 qui met RUN à la masse : une impulsion, et la cible redémarre. Hub éteint ou ligne non pilotée : une résistance de 100 kΩ garde le transistor bloqué, la cible tourne normalement.

Contrepartie : la cible ne doit plus piloter GP15, sinon elle se redémarre elle-même. Coupe son cavalier GP15 si son programme risque de le faire. Le SPI matériel n'est alors plus possible avec cette cible ; l'UART et le PIO restent.

### Côté Mac

Deux interfaces sont possibles pour le firmware du hub ; la carte permet les deux :
- **glisser-déposer** : le hub se présente au Mac comme quatre lecteurs « T1 » à « T4 », et un fichier `.uf2` déposé sur l'un part dans la cible correspondante, comme sur un Pico en mode BOOTSEL ;
- **ligne de commande** pour les agents : `flash T3 programme.uf2`, `reset T3`, `bootsel T3`.

« Mettre une cible en boot » au sens du bouton BOOT se fait aussi par commande : le programme de la cible appelle `reset_usb_boot()` et elle apparaît comme lecteur RPI-RP2 sur le PC Windows. C'est utile pour un agent qui tourne sur ce PC, inutile pour flasher depuis le Mac.

### Ce qui existe déjà, et la seule manipulation manuelle

[rp2040-serial-bootloader](https://github.com/usedbytes/rp2040-serial-bootloader) (Brian Starkey) est un chargeur de ce type : 32 Ko au début de la flash, réception par UART, avec un outil d'envoi en Go. Il faut l'adapter aux broches de la liaison (UART0 sur GP12/GP13, entrée sur GP14) et écrire côté hub le relais USB ↔ UART. Les programmes des cibles se compilent alors pour démarrer juste après le chargeur.

Le chargeur lui-même s'installe une seule fois par module, par USB et le bouton BOOT, depuis n'importe quel ordinateur. Ensuite, tout passe par le Mac.

Ce qui reste impossible : déboguer une cible pas à pas depuis le hub (SWD), car il faudrait souder sur les pattes de la puce, au pas de 0,4 mm. Un module qui sort son SWD, comme le Raspberry Pi Pico, le permettrait.

## La zone de prototypage

9 × 5 trous au pas de 2,54 mm, juste sous le connecteur BUS : la rangée du haut est à la masse, celle du bas au 3,3 V du hub, et les 27 trous du milieu sont libres. Un capteur I2C, un écran ou un petit montage s'y soude et se relie au bus, ou aux connecteurs d'extension d'une cible, par quelques fils. Le régulateur du hub fournit 500 mA au total, hub compris.

## Les trous miroir : les connecteurs d'extension

Chaque broche de chaque module a un second trou, relié à elle, 2,54 mm plus à l'extérieur. **Soude-y une barrette mâle** et tu as, module en place, un connecteur pour fils Dupont, breadboard, sonde d'analyseur logique ou carte fille. Sur chaque cible, les deux colonnes sont étiquetées sur la carte, à l'extérieur, pour rester lisibles avec le module en place :

- **colonne du côté USB auxiliaire** (1 × 9) : `0 D+`, `1 D-`, `2 PU`, `3 VB`, puis 4, 5, 6, 7 (libres) et 8 (BUS0) ;
- **colonne de l'autre côté** (1 × 9) : 5V, G, 3V3, puis 29, 28, 27, 26 (libres, analogiques), 15 et 14 (liaison).

La seconde colonne donne donc d'un bloc l'alimentation et les quatre broches analogiques : c'est elle qu'on câble en premier pour un capteur ou un prototype. Une barrette mâle 1 × 9 coudée, soudée dans chacune, fait un connecteur qui ne gêne pas le module.

## Les 36 cavaliers en série

Sous chaque cible, une rangée de 8 petits cavaliers (4 pour la liaison, 4 pour le bus) ; 4 de plus sous le hub pour le bus. Ils sont **fermés d'origine** par un pont de cuivre : la carte nue fonctionne sans rien souder.

Chacun peut être coupé au cutter, et accepte alors une résistance 0603 à la place. Deux usages :

- **isoler** une broche du bus ou de la liaison pour l'utiliser à autre chose ;
- **protéger** les modules. Les cinq modules sont alimentés chacun par son ordinateur. Si l'un est éteint pendant qu'un autre pilote une ligne à 3,3 V, le courant entre dans le module éteint par ses broches. Une résistance de 330 Ω par ligne limite ce courant à environ 8 mA sans gêner un SPI à 10 MHz. Sans résistance, c'est au firmware de ne piloter une ligne que quand l'autre bout répond.

## Le port USB auxiliaire de chaque module

À côté de chaque module, une empreinte **USB-C** et, en parallèle, un connecteur **1×4** (V, D−, D+, G) pour brancher un autre type de prise (USB-A sur câble, petite carte d'adaptation). Rien n'est à souder tant qu'on ne s'en sert pas.

Composants par port (la rangée de cinq résistances est symétrique, on ne peut pas se tromper de sens) :

| Position, du côté V vers le côté G | Valeur | Rôle |
|---|---|---|
| 1 | 5,1 kΩ | CC1 vers la masse |
| 2 | 22 Ω | D− en série |
| 3 | 1,5 kΩ | pull-up de D+, commandé par une broche |
| 4 | 22 Ω | D+ en série |
| 5 | 5,1 kΩ | CC2 vers la masse |

- **En périphérique** : le firmware met la broche de pull-up à 3,3 V pour s'annoncer, la relâche pour simuler un débranchement.
- **En hôte** : la broche de pull-up reste en entrée, et il faut fournir le 5 V au périphérique branché (sélecteur ci-dessous). Avec une prise USB-C, un adaptateur USB-C vers USB-A femelle fait l'affaire.
- **Interrupteur d'alimentation (cibles T1–T4)** : sur les cibles, le 5 V choisi au sélecteur passe par un interrupteur (MOSFET AO3401A commandé par un 2N7002) avant d'arriver au port. **GP3 à 1 : le port est alimenté ; GP3 à 0 ou module absent : coupé.** Un agent peut donc débrancher et rebrancher un *vrai* périphérique (clavier, clé USB) par logiciel, sans toucher au câble. Si les quatre composants de l'interrupteur ne sont pas montés, ponte à l'étain le petit cavalier **BYP** (ouvert d'origine) : le port est alors alimenté en permanence. Le hub n'a pas d'interrupteur, faute de broche libre.
- **Particularité du hub** : son port auxiliaire est sur les broches du bus. Sa résistance de 1,5 kΩ, une fois soudée, relie en permanence GP28 (BUS2) à GP27 (BUS1). Ne la soude que si le port auxiliaire du hub doit servir en périphérique, et dans ce cas n'utilise plus BUS1 à BUS3 (ou coupe les cavaliers du hub correspondants). En hôte, elle est inutile.
- La bibliothèque visée est Pico-PIO-USB. Elle demande une horloge système multiple de 12 MHz (120 MHz, pas les 125 MHz par défaut).

## Le sélecteur d'alimentation

**À lire avant de poser un cavalier.** Sur un RP2040-Zero, la broche 5V est reliée directement au VBUS de sa prise USB, sans diode. Relier les broches 5V de deux modules branchés à deux ordinateurs revient à relier les 5 V des deux ordinateurs.

Par défaut la carte ne relie donc **rien** : chaque module vit sur son propre câble USB, et c'est la configuration normale.

Pour les autres cas, chaque emplacement a un connecteur 5 broches, **5V · AUX · BUS · 5V · DIO**, sur lequel on pose des cavaliers ordinaires entre deux broches voisines :

| Cavalier | Effet | Quand |
|---|---|---|
| AUX–5V | le port auxiliaire est alimenté par le 5 V du module (via l'interrupteur sur T1–T4) | port auxiliaire en hôte, alimenté par le module |
| AUX–BUS | le port auxiliaire est alimenté par le rail 5 V commun (via l'interrupteur sur T1–T4) | port auxiliaire en hôte, alimenté par le rail |
| 5V–DIO | le module alimente le rail commun **à travers une diode** | sûr même si plusieurs modules le font |
| BUS–5V | le module est relié au rail commun **sans diode** | module sans câble USB, ou dont la prise sert d'hôte |

Deux cavaliers peuvent cohabiter (par exemple 5V–DIO et AUX–BUS). Le rail commun arrive aussi sur le bornier à vis **5V / GND**, pour une alimentation externe. La diode est une Schottky B5819W (SOD-123), une par emplacement, à souder seulement si on utilise 5V–DIO.

La seule position dangereuse est **BUS–5V** : ne la mets que sur un module qui n'est pas lui-même branché à un ordinateur.

## Le connecteur BUS

Six broches au centre : GND, BUS0 à BUS3, et le 3,3 V du hub. Il sert à sortir le bus (analyseur logique, capteur I2C) et à **chaîner une deuxième carte** : JLCPCB en livre cinq. Les quatre emplacements de résistances au-dessus sont des pull-up optionnels (2,2 kΩ) pour l'I2C.

## Montage

1. Souder des barrettes mâles sous chaque module (2 × 9 broches et 1 × 5).
2. Sur la carte : soit souder les modules directement, soit souder des barrettes femelles pour les rendre amovibles. La rangée du bas d'un module est alignée avec la dernière broche de chaque colonne : une barrette 1 × 5 se loge exactement entre les deux colonnes.
3. Le repère : la pastille **carrée** de chaque emplacement est la broche 5V, et le rectangle « USB » de la sérigraphie indique le côté de la prise. Un module monté à l'envers met son 5 V sur une broche de données.
4. Le dessous du module porte des composants : il ne peut pas être plaqué contre la carte, les barrettes font l'entretoise.

## Commander chez JLCPCB

Envoyer `fab/carrier-gerbers.zip` sur jlcpcb.com. Réglages : 2 couches, 94 × 100 mm (détecté automatiquement), épaisseur 1,6 mm, quantité 5, le reste par défaut. Devis relevé le 2026-11-27 avec ce fichier : 4,00 $ les 5 cartes sur le site, 2,00 $ en commandant depuis leur application de bureau JLCONE (Mac ou Windows).

La carte est dessinée avec de la marge sur leurs limites : isolements de 0,2 mm et pistes de 0,2 mm, 0,15 mm sur quelques tronçons serrés (limite : 0,10 mm) ; vias de 0,6 mm percés à 0,3 mm ; plus petit trou 0,3 mm.

Choisir la finition **HASL** : le site propose OSP par défaut, au même prix, mais HASL se soude mieux à la main et c'est elle que demande l'assemblage économique.

### Faire poser les composants par JLCPCB

Activer « PCB Assembly » (type *Economic*, face du dessus), puis envoyer l'une des deux paires de fichiers :

- `fab/jlcpcb-all-bom.csv` + `fab/jlcpcb-all-cpl.csv` : tout, par carte 5 connecteurs USB-C, 36 résistances, 5 diodes, 12 MOSFET et le condensateur ;
- `fab/jlcpcb-sans-usbc-bom.csv` + `fab/jlcpcb-sans-usbc-cpl.csv` : la même chose sans les connecteurs USB-C, qui restent alors à souder soi-même (ou à remplacer par le connecteur 1 × 4).

À l'étape des composants, JLCPCB laisse quelques lignes décochées avec un avertissement (« multiple types of parts ») : il suffit de les cocher. La 1,5 kΩ du hub est volontairement absente (voir plus haut), comme les pull-up du bus. Les barrettes et le bornier restent à souder à la main dans tous les cas.

Devis réel de la v1.2 relevé sur jlcpcb.com le 2026-11-27, pour 5 cartes, hors TVA, connecté au compte. La colonne « sans USB-C » en est déduite ligne par ligne : on retire les 25 connecteurs (4,68 $), leur supplément « extended » et leurs 400 soudures.

| | Carte nue | Tout posé (réel) | Sans USB-C (déduit) |
|---|---|---|---|
| Circuits imprimés | 4,00 $ | 4,00 $ | 4,00 $ |
| Mise en route + pochoir + azote | — | 10,70 $ | 10,70 $ |
| Composants | — | 8,00 $ | 3,32 $ |
| Supplément USB-C (pièce « extended ») | — | 3,09 $ | — |
| Pose (soudures) | — | 1,70 $ | 1,02 $ |
| **Total hors port** | **4,00 $** | **27,49 $** | **≈ 19,04 $** |

L'essentiel du prix de l'assemblage est fixe (10,70 $). Les 54 petits composants de chaque carte coûtent ensemble moins de 5 $ pour les cinq cartes, pose comprise ; les 25 connecteurs USB-C ajoutent environ 8,40 $, soit 34 centimes par connecteur posé.

Port vers la France, relevé dans le panier pour les cartes assemblées (0,70 kg) : 13,97 $ (Global Standard Direct Line, 10 à 12 jours ouvrés), 21,28 $ (EuroPacket, 6 à 9 jours), 23,74 $ (FedEx, 3 à 5 jours), 26,84 $ (DHL, 2 à 4 jours). Carte nue (0,28 kg) : 7,53 $ au moins cher.

### Coupons

Relevé le 2026-11-27 sur le compte JLCPCB connecté dans le Chrome de la machine ([centre de coupons](https://jlcpcb.com/coupon-center), [guide des coupons](https://jlcpcb.com/help/article/new-customer-coupons)) :

- **Un seul coupon par commande.** Testé dans le panier : cocher le coupon assemblage décoche celui du port.
- Valables sur ce compte jusqu'au 2026-12-26 : **10 $ assemblage**, **6 $ circuits imprimés**, **10 $ sur un port de plus de 15 $**.
- Coupons assemblage du mois (9 $ et 6 $), à réclamer dans le centre de coupons : moins intéressants que le 10 $ nouveau client, puisqu'un seul coupon passe.
- 10 $ circuits + 10 $ assemblage « EasyEDA Design » : il faudrait des fichiers exportés depuis EasyEDA. Non tenté.
- Commander depuis l'application de bureau JLCONE fait passer les circuits de 4 $ à 2 $.

Ce que ça donne, hors TVA, avec le meilleur coupon et le port le moins cher :

| | Commande | Coupon | Port | Total |
|---|---|---|---|---|
| Tout posé | 27,49 $ | −10 $ (assemblage) | 13,97 $ | **≈ 31,50 $** |
| Sans USB-C | ≈ 19,04 $ | −10 $ (assemblage) | ≈ 13,97 $ | **≈ 23 $** |
| Carte nue | 4,00 $ | −6 $ max (circuits, plafonné au montant ?) | 7,53 $ | **entre 7,50 et 11,50 $** |

Pour la carte nue, je n'ai pas vérifié si un coupon de 6 $ sur une commande de 4 $ la rend gratuite. Moins 2 $ partout via JLCONE.

Le placement des pièces a été contrôlé dans l'aperçu de JLCPCB : les connecteurs USB-C tombent sur leurs pastilles (leur modèle demande un décalage de 1,45 mm), et les MOSFET SOT-23 demandent un demi-tour par rapport à KiCad (repère de la broche 1 du modèle face à la pastille 1). Les deux corrections sont appliquées par `gen/jlc.py`.

`fab/bom.csv` et `fab/positions.csv` sont les mêmes informations au format KiCad, pour un autre assembleur.

## Avant de commander : une vérification à faire

L'empreinte du module vient du plan coté et du modèle 3D de Waveshare, recoupés avec trois empreintes KiCad publiques. Ton module est un clone : sur ta photo, les trous tombent bien au pas de 2,54 mm et la rangée du bas est bien alignée avec les coins, mais une photo ne donne pas le dixième de millimètre. Imprime `docs/gabarit-1-1.pdf` à 100 % (sans « ajuster à la page ») et pose un module avec ses barrettes dessus : toutes les broches doivent tomber au centre des cercles.

## Ce qui est vérifié, et ce qui ne l'est pas

Vérifié par `make check` sur le fichier livré :

- le contrôle des règles de KiCad : 0 violation, 0 connexion manquante ;
- `gen/verify.py`, qui relit la carte finie et la compare à une table de câblage écrite à part : les 16 fils de liaison, les 4 lignes de bus, les 36 cavaliers, les 5 ports auxiliaires, les 4 interrupteurs et les 4 commandes de reset (broche par broche), les rails de la zone de prototypage, le sens des 5 diodes, et le fait qu'aucun 5 V ni 3,3 V de deux modules n'est relié.

Pas vérifié : rien n'a été fabriqué ni testé électriquement, et aucun firmware n'existe encore. Les débits annoncés sont ceux qu'on attend d'un SPI entre RP2040 sur 5 à 9 cm de piste, pas des mesures.

## Refaire la carte

La carte n'est pas dessinée à la main : `gen/design.py` contient la géométrie et le câblage, `gen/build.py` place tout et trace les zones délicates, Freerouting route le reste.

```
make finish   # reconstruire la carte à partir du routage conservé (quelques secondes)
make reroute  # relancer l'autorouteur, environ 4 minutes
make check    # DRC + contrôle du câblage
make fab      # fichiers de fabrication, rendus et gabarit
```

`make finish` suffit après un changement de texte ou de sérigraphie : il rejoue le routage enregistré dans `build/carrier.ses` et redonne exactement la même carte. Dès qu'on déplace un composant ou une piste tracée par script, il faut `make reroute` ; l'autorouteur ne redonne pas forcément le même tracé, d'où `make check` ensuite.

Il faut KiCad 9, et pour `reroute` Java et le `.jar` de Freerouting (chemin dans `gen/route.sh`). `carrier.kicad_pcb` s'ouvre aussi normalement dans KiCad pour une retouche à la main ; il n'y a pas de schéma, la table de câblage en tient lieu.

Le dessous de la carte : [docs/render-bottom.png](docs/render-bottom.png). La légende du sélecteur d'alimentation y est imprimée.
