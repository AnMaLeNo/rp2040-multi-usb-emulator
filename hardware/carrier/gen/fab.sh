#!/bin/sh
# fab.sh -- fabrication files for JLCPCB from carrier.kicad_pcb
#   fab/carrier-gerbers.zip          upload this one at jlcpcb.com
#   fab/bom.csv, fab/positions.csv   only needed for (optional) assembly
#   docs/render-*.png                pictures of the bare board
#   docs/gabarit-1-1.pdf             1:1 print to check a module against the holes
set -e
cd "$(dirname "$0")/.."
OUT=fab
G=$OUT/gerbers
rm -rf "$G" "$OUT/carrier-gerbers.zip"
mkdir -p "$G" docs
kicad-cli pcb export gerbers -o "$G/" \
    --layers "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts" \
    --subtract-soldermask carrier.kicad_pcb >/dev/null
kicad-cli pcb export drill -o "$G/" --format excellon --drill-origin absolute \
    --excellon-units mm --excellon-zeros-format decimal --excellon-separate-th \
    --generate-map --map-format gerberx2 carrier.kicad_pcb >/dev/null
rm -f "$G"/*.gbrjob
(cd "$G" && zip -q -X ../carrier-gerbers.zip ./*)
kicad-cli pcb export pos --format csv --units mm --side front --smd-only \
    -o "$OUT/positions.csv" carrier.kicad_pcb >/dev/null
python3 gen/bom.py carrier.kicad_pcb "$OUT/bom.csv"
# the same two, in the format JLCPCB's assembly service wants
rm -f "$OUT"/jlcpcb-*.csv
python3 gen/jlc.py "$OUT/positions.csv" "$OUT/jlcpcb-all"
python3 gen/jlc.py "$OUT/positions.csv" "$OUT/jlcpcb-sans-usbc" --no-usb

kicad-cli pcb render --side top --width 1760 --height 1860 --quality basic \
    --background opaque -o docs/render-top.png carrier.kicad_pcb >/dev/null
kicad-cli pcb render --side bottom --width 1760 --height 1860 --quality basic \
    --background opaque -o docs/render-bottom.png carrier.kicad_pcb >/dev/null
kicad-cli pcb export pdf --mode-single --black-and-white --drill-shape-opt 2 \
    --layers "F.Mask,F.SilkS,Edge.Cuts" -o docs/gabarit-1-1.pdf carrier.kicad_pcb >/dev/null
ls -la "$OUT" "$G" docs
