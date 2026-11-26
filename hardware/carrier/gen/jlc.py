#!/usr/bin/env python3
"""jlc.py -- BOM and placement files in JLCPCB's assembly format.

    jlc.py fab/positions.csv fab/jlcpcb-bom.csv fab/jlcpcb-cpl.csv

What gets assembled: the parts of the five auxiliary USB ports (USB-C
receptacle, its five resistors, the Schottky diode) and the bulk capacitor.
Left out on purpose:
  - R_H_PU: on the hub it would tie BUS1 and BUS2 together (see README);
  - R_BUS0..3: optional I2C pull-ups;
  - everything through-hole (headers, terminal block), soldered by hand.
"""
import csv
import math
import sys

# value -> (comment, footprint as JLCPCB names it, LCSC part number)
PARTS = {
    "22R": ("22R 1% 0603", "0603", "C23345"),
    "5k1": ("5.1k 1% 0603", "0603", "C23186"),
    "1k5": ("1.5k 1% 0603", "0603", "C22843"),
    "B5819W (Schottky 1A)": ("B5819W", "SOD-123", "C8598"),
    "10u (option)": ("10uF 25V X5R 0805", "0805", "C15850"),
    "USB-C 16P (HRO TYPE-C-31-M-12)": ("TYPE-C-31-M-12", "USB-C-SMD_TYPE-C-31-M-12", "C165948"),
}
SKIP = {"R_H_PU"}

# Corrections so that a part lands on its pads in JLCPCB's placement preview:
# rotation to add to KiCad's angle, and a shift in the footprint's own frame
# (mm, y down as in KiCad). JLCPCB's model of the USB-C receptacle has its
# origin 1.45 mm closer to the mating face than KiCad's footprint.
ROT = {}
SHIFT = {"C165948": (0.0, -1.45)}

pos, bom, cpl = sys.argv[1:4]
rows = [r for r in csv.DictReader(open(pos))
        if r["Val"] in PARTS and r["Ref"] not in SKIP]
groups = {}
for r in rows:
    groups.setdefault(r["Val"], []).append(r["Ref"])
with open(bom, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
    for val, refs in groups.items():
        comment, fp, lcsc = PARTS[val]
        w.writerow([comment, ",".join(sorted(refs)), fp, lcsc])
with open(cpl, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for r in rows:
        lcsc = PARTS[r["Val"]][2]
        a = math.radians(float(r["Rot"]))
        sx, sy = SHIFT.get(lcsc, (0.0, 0.0))
        # footprint frame -> board (KiCad angles are counter-clockwise, y down);
        # the position file has y pointing up
        x = float(r["PosX"]) + sx * math.cos(a) + sy * math.sin(a)
        y = float(r["PosY"]) - (-sx * math.sin(a) + sy * math.cos(a))
        rot = (float(r["Rot"]) + ROT.get(lcsc, 0)) % 360
        w.writerow([r["Ref"], "%.4fmm" % x, "%.4fmm" % y, "Top", "%g" % rot])
print("%d parts in %d lines -> %s, %s" % (len(rows), len(groups), bom, cpl))
