# Carte porteuse pour 5 RP2040-Zero

Une carte 2 couches de 88 × 100 mm qui reçoit jusqu'à cinq modules RP2040-Zero : un **hub**, branché à la machine qui pilote (le MacBook), et quatre **cibles** (T1 à T4), branchées à la machine testée, qui se font passer pour les périphériques USB que le hub leur demande d'être.

![La carte vue de dessus](docs/render-top.png)

Tout fonctionne avec un seul module comme avec les cinq : un emplacement vide ne gêne pas les autres.

## Ce que la carte relie

| | Hub | Chaque cible | À quoi ça sert |
|---|---|---|---|
| **Liaison** (4 fils par cible) | T1 : GP0–3, T2 : GP4–7, T3 : GP8–11, T4 : GP12–15 | GP12–15 | Le canal rapide hub ↔ cible, un par cible, tous utilisables en même temps |
| **Bus** (4 fils communs) | GP26–29 | GP8–11 | Synchronisation, interruptions, I2C, dialogue entre cibles sans passer par le hub |
| **USB auxiliaire** | GP28 (D+), GP29 (D−), GP27 (pull-up) | GP0 (D+), GP1 (D−), GP2 (pull-up) | Un second port USB par module, émulé par PIO, hôte ou périphérique |
| **Libres** | aucune | GP3–7 et GP26–29 (dont les 4 entrées analogiques) | Ce que tu veux : elles sont sorties sur les trous miroir |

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
- **Le RP2040-Zero ne sort ni RUN, ni BOOT, ni SWD.** Le hub ne peut pas redémarrer de force une cible ni la reflasher par le matériel. Le premier flashage se fait par USB avec le bouton BOOT ; ensuite c'est au firmware de savoir se mettre à jour par la liaison ou de repasser en mode BOOTSEL sur commande.
- **Les masses sont communes.** Les deux ordinateurs sont reliés par leur masse à travers la carte, comme avec n'importe quel appareil USB non isolé.

## Les trous miroir

Chaque broche de chaque module a un second trou, relié à elle, 2,54 mm plus à l'extérieur. Module en place, tout reste accessible : sonde d'analyseur logique, fil volant, connecteur ajouté plus tard. Les 9 broches libres de chaque cible sortent par là.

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
- **Particularité du hub** : son port auxiliaire est sur les broches du bus. Sa résistance de 1,5 kΩ, une fois soudée, relie en permanence GP28 (BUS2) à GP27 (BUS1). Ne la soude que si le port auxiliaire du hub doit servir en périphérique, et dans ce cas n'utilise plus BUS1 à BUS3 (ou coupe les cavaliers du hub correspondants). En hôte, elle est inutile.
- La bibliothèque visée est Pico-PIO-USB. Elle demande une horloge système multiple de 12 MHz (120 MHz, pas les 125 MHz par défaut).

## Le sélecteur d'alimentation

**À lire avant de poser un cavalier.** Sur un RP2040-Zero, la broche 5V est reliée directement au VBUS de sa prise USB, sans diode. Relier les broches 5V de deux modules branchés à deux ordinateurs revient à relier les 5 V des deux ordinateurs.

Par défaut la carte ne relie donc **rien** : chaque module vit sur son propre câble USB, et c'est la configuration normale.

Pour les autres cas, chaque emplacement a un connecteur 5 broches, **5V · AUX · BUS · 5V · DIO**, sur lequel on pose des cavaliers ordinaires entre deux broches voisines :

| Cavalier | Effet | Quand |
|---|---|---|
| AUX–5V | le VBUS du port auxiliaire = le 5 V du module | port auxiliaire en hôte, alimenté par le module |
| AUX–BUS | le VBUS du port auxiliaire = le rail 5 V commun | port auxiliaire en hôte, alimenté par le rail |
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

Envoyer `fab/carrier-gerbers.zip` sur jlcpcb.com. Réglages : 2 couches, 88 × 100 mm, épaisseur 1,6 mm, quantité 5, le reste par défaut. Le tarif affiché par JLCPCB pour 5 cartes 2 couches jusqu'à 100 × 100 mm part de 2 $ hors port ; je n'ai pas fait de devis en ligne avec ce fichier, le prix exact s'affiche à l'envoi.

La carte est dessinée avec de la marge sur leurs limites : isolements de 0,2 mm et pistes de 0,2 mm, 0,15 mm sur quelques tronçons serrés (limite : 0,10 mm) ; vias de 0,6 mm percés à 0,3 mm ; plus petit trou 0,3 mm.

Choisir la finition **HASL** : le site propose OSP par défaut, au même prix, mais HASL se soude mieux à la main et c'est elle que demande l'assemblage économique.

### Faire poser les composants par JLCPCB

Pour recevoir les cartes avec les cinq ports USB auxiliaires déjà montés : activer « PCB Assembly » (type *Economic*, face du dessus), puis envoyer `fab/jlcpcb-bom.csv` et `fab/jlcpcb-cpl.csv`. À l'étape des composants, JLCPCB laisse quatre lignes décochées avec un avertissement (« multiple types of parts ») : il suffit de les cocher.

Ces deux fichiers couvrent, par carte : 5 connecteurs USB-C, 10 résistances de 5,1 kΩ, 10 de 22 Ω, 4 de 1,5 kΩ, 5 diodes et le condensateur. La 1,5 kΩ du hub est volontairement absente (voir plus haut), comme les pull-up du bus. Les barrettes et le bornier restent à souder à la main.

Devis relevé sur jlcpcb.com le 2026-11-26, pour 5 cartes, hors TVA :

| | Carte nue | Cartes assemblées |
|---|---|---|
| Circuits imprimés | 4,00 $ | 4,00 $ |
| Mise en route + pochoir | — | 9,79 $ |
| Composants | — | 5,61 $ |
| Supplément pour le connecteur USB-C (pièce « extended ») | — | 3,09 $ |
| Pose et refusion | — | 2,10 $ |
| **Total hors port** | **4,00 $** | **24,59 $** |
| Port le moins cher vers la France (10 à 12 jours ouvrés) | 7,53 $ | environ 13 $ (colis de 0,67 kg) |

Le placement a été contrôlé dans l'aperçu de JLCPCB : les connecteurs USB-C tombent sur leurs pastilles (leur modèle demande un décalage de 1,45 mm, appliqué par `gen/jlc.py`) et les diodes sont dans le bon sens.

`fab/bom.csv` et `fab/positions.csv` sont les mêmes informations au format KiCad, pour un autre assembleur.

## Avant de commander : une vérification à faire

L'empreinte du module vient du plan coté et du modèle 3D de Waveshare, recoupés avec trois empreintes KiCad publiques. Ton module est un clone : sur ta photo, les trous tombent bien au pas de 2,54 mm et la rangée du bas est bien alignée avec les coins, mais une photo ne donne pas le dixième de millimètre. Imprime `docs/gabarit-1-1.pdf` à 100 % (sans « ajuster à la page ») et pose un module avec ses barrettes dessus : toutes les broches doivent tomber au centre des cercles.

## Ce qui est vérifié, et ce qui ne l'est pas

Vérifié par `make check` sur le fichier livré :

- le contrôle des règles de KiCad : 0 violation, 0 connexion manquante ;
- `gen/verify.py`, qui relit la carte finie et la compare à une table de câblage écrite à part : les 16 fils de liaison, les 4 lignes de bus, les 36 cavaliers, les 5 ports auxiliaires, le sens des 5 diodes, et le fait qu'aucun 5 V ni 3,3 V de deux modules n'est relié.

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
