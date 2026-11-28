PYTHON ?= python3
KICAD_CLI ?= kicad-cli

.PHONY: all gen check render fab clean

all: gen check render

gen:
	$(PYTHON) gen/generate_pcb.py

check:
	$(PYTHON) gen/verify.py

render:
	$(PYTHON) gen/render_svg.py

fab: omnistick.kicad_pcb omnistick-panel-4up.kicad_pcb
	@if ! command -v $(KICAD_CLI) >/dev/null 2>&1; then \
		echo "Erreur: $(KICAD_CLI) introuvable. Installer KiCad 9 CLI ou exporter les Gerbers via KiCad GUI."; \
		exit 1; \
	fi
	@mkdir -p fab/single fab/panel-4up
	$(KICAD_CLI) pcb export gerbers --layers F.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts -o fab/single omnistick.kicad_pcb
	$(KICAD_CLI) pcb export drill -o fab/single omnistick.kicad_pcb
	$(KICAD_CLI) pcb export gerbers --layers F.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts -o fab/panel-4up omnistick-panel-4up.kicad_pcb
	$(KICAD_CLI) pcb export drill -o fab/panel-4up omnistick-panel-4up.kicad_pcb
	(cd fab/single && zip -q -r ../omnistick-single-gerbers.zip .)
	(cd fab/panel-4up && zip -q -r ../omnistick-panel-4up-gerbers.zip .)
	@echo "Archives JLCPCB prêtes dans fab/."

clean:
	rm -rf fab/single fab/panel-4up fab/*.zip
