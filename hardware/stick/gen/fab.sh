#!/bin/sh
# fab.sh -- fabrication files for JLCPCB
#   fab/stick-gerbers.zip         one stick: the one to order, "Single PCB",
#                                 quantity 20 (delivered cut apart)
#   fab/stick-panel-gerbers.zip   option: 4 sticks on one 91.4 x 99.7 mm
#                                 panel with V-cuts, to snap apart by hand
#   docs/render-*.png             pictures; docs/gabarit-1-1.pdf 1:1 print
set -e
cd "$(dirname "$0")/.."
mkdir -p fab docs

gerbers() {   # board name
    G=fab/$2
    rm -rf "$G" "fab/$2.zip"
    mkdir -p "$G"
    kicad-cli pcb export gerbers -o "$G/" \
        --layers "F.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask" \
        --subtract-soldermask "$1" >/dev/null
    # the outline, with the V-cut lines (Cmts.User) on the same layer
    kicad-cli pcb export gerbers -o "$G/" --layers "Edge.Cuts" \
        --common-layers "Cmts.User" "$1" >/dev/null
    kicad-cli pcb export drill -o "$G/" --format excellon --drill-origin absolute \
        --excellon-units mm --excellon-zeros-format decimal --excellon-separate-th \
        --generate-map --map-format gerberx2 "$1" >/dev/null
    rm -f "$G"/*.gbrjob
    (cd "$G" && zip -q -X "../$2.zip" ./*)
}
gerbers stick-panel.kicad_pcb stick-panel-gerbers
gerbers stick.kicad_pcb stick-gerbers

for side in top bottom; do
    kicad-cli pcb render --side $side --width 900 --height 3000 --quality basic \
        --background opaque -o docs/render-$side.png stick.kicad_pcb >/dev/null
done
kicad-cli pcb render --side top --width 2000 --height 2200 --quality basic \
    --background opaque -o docs/render-panel.png stick-panel.kicad_pcb >/dev/null
kicad-cli pcb export pdf --mode-single --black-and-white --drill-shape-opt 2 \
    --layers "F.Mask,F.SilkS,Edge.Cuts" -o docs/gabarit-1-1.pdf stick.kicad_pcb >/dev/null
ls -la fab docs
