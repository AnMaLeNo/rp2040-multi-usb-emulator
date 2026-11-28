# Stick ("barrette"): everything is generated from gen/design.py + gen/build.py.
#
#   make finish     rebuild stick.kicad_pcb from the design and the routing
#                   kept in build/stick.ses (seconds): after a silkscreen change
#   make reroute    autoroute again (1 to 5 minutes), after any copper change
#   make check      DRC + wiring check on stick.kicad_pcb and on the panel
#   make panel      4 sticks side by side with V-cuts -> stick-panel.kicad_pcb
#   make fab        Gerbers in fab/, pictures and 1:1 template in docs/
#   make            reroute + finish + panel + check + fab
#
# Needs KiCad 9 (kicad-cli, python3 pcbnew), Java and the Freerouting jar.
# The router is not fully reproducible: if 'reroute' leaves DRC errors, run
# it again (or keep the build/stick.ses that is in git).

PY ?= python3

all: reroute finish panel check fab

gen:
	$(PY) gen/build.py gen

reroute: gen
	$(PY) gen/build.py dsn
	PASSES=100 gen/route.sh

finish: gen
	$(PY) gen/build.py finish

panel:
	$(PY) gen/panel.py 4
	cp stick.kicad_pro stick-panel.kicad_pro

check:
	kicad-cli pcb drc --format json --exit-code-violations -o build/drc.json stick.kicad_pcb
	$(PY) gen/drc_summary.py build/drc.json
	$(PY) gen/verify.py stick.kicad_pcb
	kicad-cli pcb drc --format json --exit-code-violations -o build/drc-panel.json stick-panel.kicad_pcb
	$(PY) gen/drc_summary.py build/drc-panel.json

fab:
	gen/fab.sh

.PHONY: all gen reroute finish panel check fab
