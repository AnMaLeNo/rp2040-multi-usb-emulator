# Carrier board: everything is generated from gen/design.py + gen/build.py.
#
#   make finish     rebuild carrier.kicad_pcb from the design and the routing
#                   kept in build/carrier.ses (a few seconds): the thing to
#                   run after a silkscreen or text change
#   make reroute    autoroute again (about 4 minutes), needed after any change
#                   to placement or to the hand-written copper
#   make check      DRC + wiring check on carrier.kicad_pcb
#   make fab        fabrication files in fab/, pictures and template in docs/
#   make            reroute + finish + check + fab
#
# Needs KiCad 9 (kicad-cli, python3 pcbnew), plus Java and the Freerouting
# jar for 'reroute' (path in gen/route.sh).

PY ?= python3

all: reroute finish check fab

gen:
	$(PY) gen/build.py gen

reroute: gen
	$(PY) gen/build.py dsn
	gen/route.sh

finish: gen
	$(PY) gen/build.py finish

check:
	kicad-cli pcb drc --format json --exit-code-violations -o build/drc.json carrier.kicad_pcb
	$(PY) gen/drc_summary.py build/drc.json
	$(PY) gen/verify.py carrier.kicad_pcb

fab:
	gen/fab.sh

.PHONY: all gen reroute finish check fab
