#!/bin/sh
# render.sh <board.kicad_pcb> <out.png> [layers]  -- quick 2D preview
# Needs cairosvg in the python given by $PY (default: python3).
set -e
L=${3:-F.Cu,B.Cu,F.SilkS,Edge.Cuts}
kicad-cli pcb export svg --layers "$L" --exclude-drawing-sheet --page-size-mode 2 \
    -o "${2%.png}.svg" "$1" >/dev/null
${PY:-python3} -c "
import cairosvg, sys
cairosvg.svg2png(url=sys.argv[1], write_to=sys.argv[2],
                 output_width=int(sys.argv[3]), background_color='white')
" "${2%.png}.svg" "$2" "${WIDTH:-1800}"
