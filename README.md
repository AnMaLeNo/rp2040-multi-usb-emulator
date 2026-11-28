# rp2040-multi-usb-emulator

Émuler plusieurs périphériques USB à la fois avec des RP2040-Zero, pilotés depuis une autre machine : un module « hub » branché à l'ordinateur qui commande, et jusqu'à quatre modules « cibles » branchés à l'ordinateur testé (qui peut être le même), chacun se faisant passer pour le clavier, la manette, la clé USB… qu'on lui demande d'être. L'objectif : qu'un programme, ou un agent IA, puisse tester du logiciel USB sans personne pour brancher et débrancher.

## Où en est le projet

- [`hardware/carrier/`](hardware/carrier/README.md) — la carte porteuse qui relie les cinq modules. Dessinée, contrôlée, fichiers de fabrication prêts ; pas encore fabriquée.
- [`hardware/stick/`](hardware/stick/README.md) — la « barrette » : deux modules symétriques sur une carte étroite, sans composant CMS, à relier entre elles par les bords ; 20 barrettes livrées déjà découpées pour environ 10 $ port compris. Dessinée, contrôlée, fichiers prêts ; pas encore fabriquée.
- Firmware du hub et des cibles : à écrire.
