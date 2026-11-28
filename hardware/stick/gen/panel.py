#!/usr/bin/env python3
"""panel.py N -- N sticks side by side, separated by V-cuts, -> stick-panel.kicad_pcb

The sticks butt against each other (zero gap): JLCPCB scores both faces
along the shared edges and the boards snap apart by hand. Left whole, the
panel is also N sticks already lined up, their edge rows 2.54 mm apart.

V-cut lines go straight across the whole panel. They are drawn on
Cmts.User (KiCad would call T-junctions in Edge.Cuts a malformed outline)
and fab.sh plots that layer into the outline Gerber, which is where JLCPCB
wants them; say "V-cut along the internal vertical lines" in the order
remark. Copies get their own net names (S2_..., S3_...) so that KiCad's DRC
does not try to connect them to each other.
"""
import os
import sys

import pcbnew
from pcbnew import FromMM, VECTOR2I

sys.path.insert(0, os.path.dirname(__file__))
import design as D  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OX, OY = 60.0, 50.0

n = int(sys.argv[1]) if len(sys.argv) > 1 else 4
src = os.path.join(ROOT, "stick.kicad_pcb")
out = os.path.join(ROOT, "stick-panel.kicad_pcb")
b = pcbnew.LoadBoard(src)

tracks = [t for t in b.GetTracks()]
drawings = [d for d in b.GetDrawings()]
originals = list(b.GetFootprints()) + tracks + list(b.Zones()) + \
    [d for d in drawings if d.GetLayer() != pcbnew.Edge_Cuts]
# outline of the single stick goes; the panel outline replaces it
for d in drawings:
    if d.GetLayer() == pcbnew.Edge_Cuts:
        b.Remove(d)
netmap = {}


def net_for(i, net):
    if net is None or net.GetNetCode() == 0:
        return None
    key = (i, net.GetNetname())
    if key not in netmap:
        ni = pcbnew.NETINFO_ITEM(b, "S%d_%s" % (i + 1, net.GetNetname()))
        b.Add(ni)
        netmap[key] = ni
    return netmap[key]


for i in range(1, n):
    off = VECTOR2I(FromMM(i * D.BOARD_W), 0)
    for item in originals:
        dup = item.Duplicate()
        b.Add(dup)
        dup.Move(off)
        if isinstance(dup, pcbnew.FOOTPRINT):
            dup.SetReference("%s_%d" % (item.GetReference(), i + 1))
            for p in dup.Pads():
                nn = net_for(i, p.GetNet())
                if nn:
                    p.SetNet(nn)
        elif hasattr(dup, "SetNet") and hasattr(item, "GetNet"):
            nn = net_for(i, item.GetNet())
            if nn:
                dup.SetNet(nn)


def line(a, e, layer=pcbnew.Edge_Cuts):
    s = pcbnew.PCB_SHAPE(b)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(VECTOR2I(FromMM(OX + a[0]), FromMM(OY + a[1])))
    s.SetEnd(VECTOR2I(FromMM(OX + e[0]), FromMM(OY + e[1])))
    s.SetLayer(layer)
    s.SetWidth(FromMM(0.1))
    b.Add(s)


W, H = n * D.BOARD_W, D.BOARD_H
for a, e in [((0, 0), (W, 0)), ((W, 0), (W, H)), ((W, H), (0, H)), ((0, H), (0, 0))]:
    line(a, e)
for i in range(1, n):          # V-cuts: full height, edge to edge
    line((i * D.BOARD_W, 0), (i * D.BOARD_W, H), pcbnew.Cmts_User)

pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(out, b)
print("panel: %d sticks, %.2f x %.2f mm -> %s" % (n, W, H, out))
