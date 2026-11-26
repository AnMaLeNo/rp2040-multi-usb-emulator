#!/usr/bin/env python3
"""bom.py board.kicad_pcb out.csv -- grouped bill of materials."""
import collections
import csv
import sys

import pcbnew

b = pcbnew.LoadBoard(sys.argv[1])
groups = collections.OrderedDict()
for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
    ref = fp.GetReference()
    # nothing to fit: bridged jumpers are plain copper, H1..H4 are holes
    if ref.startswith("JP_") or (ref[0] == "H" and ref[1:].isdigit()):
        continue
    key = (fp.GetValue(), str(fp.GetFPID().GetLibItemName()))
    groups.setdefault(key, []).append(ref)
with open(sys.argv[2], "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Qty", "Value", "Footprint", "References"])
    for (value, footprint), refs in groups.items():
        w.writerow([len(refs), value, footprint, " ".join(refs)])
print("wrote %s (%d lines)" % (sys.argv[2], len(groups)))
