#!/usr/bin/env python3
"""Summarise a kicad-cli DRC JSON report: drc_summary.py report.json [n]"""
import collections
import json
import sys

d = json.load(open(sys.argv[1]))
n = int(sys.argv[2]) if len(sys.argv) > 2 else 15
viol, unc = d.get("violations", []), d.get("unconnected_items", [])
print("violations: %d, unconnected: %d" % (len(viol), len(unc)))
for (t, sev), k in collections.Counter(
        (v["type"], v["severity"]) for v in viol).most_common():
    print("  %4d  %-8s %s" % (k, sev, t))
for v in viol[:n]:
    print(" -", v["type"], "|", v["description"], "|",
          "; ".join("%s @(%.2f,%.2f)" % (i["description"], i["pos"]["x"], i["pos"]["y"])
                    for i in v["items"]))
for u in unc[:n]:
    print(" ~ unconnected:", "; ".join(
        "%s @(%.2f,%.2f)" % (i["description"], i["pos"]["x"], i["pos"]["y"])
        for i in u["items"]))
