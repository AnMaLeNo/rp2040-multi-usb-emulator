#!/usr/bin/env python3
"""verify.py stick.kicad_pcb -- check the finished board against the intent.

Independent of build.py: reads the board, finds every pad by position and
compares its net with what design.py asks for. Then checks the properties
the user relies on when placing jumper caps:
  - every pair of neighbouring holes in the link field is one A pin and one
    B pin (a cap can never join two pins of the same module);
  - no two neighbouring holes anywhere (where a cap fits) join a supply
    (5V, 3V3, VB) to a GPIO;
  - A and B are mirror images: each control/bus/field hole of A has its
    counterpart for B.
DRC (shorts, clearances, unconnected) is checked by kicad-cli, not here.
"""
import sys

import pcbnew

sys.path.insert(0, __import__("os").path.dirname(__file__))
import design as D  # noqa: E402

OX, OY = 60.0, 50.0
errors = []


def err(s):
    errors.append(s)


b = pcbnew.LoadBoard(sys.argv[1])
pads = {}
for fp in b.GetFootprints():
    for p in fp.Pads():
        x = round(pcbnew.ToMM(p.GetPosition().x) - OX, 3)
        y = round(pcbnew.ToMM(p.GetPosition().y) - OY, 3)
        if (x, y) in pads:
            err("two pads at %s" % ((x, y),))
        pads[(x, y)] = (p.GetNetname(), fp.GetReference(), p.GetNumber())


def at(c, k):
    return pads.get((round(D.X(c), 3), round(D.Y(k), 3)))


# 1. module pins and mirrors
for m, (ox, oy, rot) in D.SLOTS.items():
    for (name, x, y, mirror) in D.module_pads():
        px, py = (ox + x, oy + y) if rot == 0 else (ox - x, oy - y)
        got = pads.get((round(px, 3), round(py, 3)))
        want = D.pin_net(m, name)
        if not got or got[0] != want:
            err("module %s pin %s%s at (%.2f, %.2f): %s, want %s" % (
                m, name, " (mirror)" if mirror else "", px, py, got, want))

# 2. single holes
for (c, k, net, ref) in D.holes():
    got = at(c, k)
    if not got:
        err("no hole %s at c%d k%d" % (ref, c, k))
    elif got[0] != (net or ""):
        err("hole %s at c%d k%d: net %r, want %r" % (ref, c, k, got[0], net))

# 3. optocouplers and resistors under the modules
for m in ("A", "B"):
    for (kind, ref, (c, k), rot, nets) in D.opto_parts(m):
        fp = b.FindFootprintByReference(ref)
        if fp is None:
            err("missing %s" % ref)
            continue
        for p in fp.Pads():
            if p.GetNetname() != nets[p.GetNumber()]:
                err("%s pad %s: %s, want %s" % (ref, p.GetNumber(), p.GetNetname(),
                                                nets[p.GetNumber()]))
    # the opto's LED is fed through the cap from the OTHER module's GP7
    if at(*([D.CTRL_DRV_C, D.CTRL_K] if m == "A" else
            list(D.sym(D.CTRL_DRV_C, D.CTRL_K))))[0] != "%s_GP7" % D.other(m):
        err("control of %s not driven by %s GP7" % (m, D.other(m)))

# 4. link field: checkerboard A/B
for (n, c, k) in D.field_squares():
    for (dc, dk) in ((0, 0), (1, 0), (0, 1), (1, 1)):
        net = at(c + dc, k + dk)[0]
        want_side = "A" if (dc + dk) % 2 == 0 else "B"
        if not net.startswith(want_side + "_GP"):
            err("field c%d k%d: %s is not an %s pin" % (c + dc, k + dk, net, want_side))
    # straight caps join GPn to GPn, crossed caps GPn to GPn+1
    h1 = {at(c, k)[0][2:], at(c + 1, k)[0][2:]}
    h2 = {at(c, k + 1)[0][2:], at(c + 1, k + 1)[0][2:]}
    if h1 != {"GP%d" % n} or h2 != {"GP%d" % (n + 1)}:
        err("square %d: horizontal caps do not join equal pins" % n)

# 5. neighbours a cap can bridge: never a supply against a GPIO
SUPPLY = ("_5V", "_3V3", "VB", "P3V3")
grid = {}
for (x, y), v in pads.items():
    gx, gy = (x - 1.27) / D.PITCH, (y - 1.59) / D.PITCH
    if abs(gx - round(gx)) < 1e-3 and abs(gy - round(gy)) < 1e-3:
        grid[(round(gx), round(gy))] = v
risky = 0
for (c, k), (net, ref, _) in grid.items():
    for (dc, dk) in ((1, 0), (0, 1)):
        o = grid.get((c + dc, k + dk))
        if not o:
            continue
        nets = (net, o[0])
        sup = [n_ for n_ in nets if n_.endswith(SUPPLY) or n_ in ("VB", "P3V3")]
        gpio = [n_ for n_ in nets if "_GP" in n_]
        # (inside a module socket, neighbours are the module's own pins:
        # nobody puts a cap there)
        if sup and gpio and not (ref.startswith("U") and o[1].startswith("U")):
            err("cap position c%d k%d - c%d k%d joins %s and %s" % (
                c, k, c + dc, k + dk, nets[0], nets[1]))
            risky += 1

# 6. board size and outline
bb = b.GetBoardEdgesBoundingBox()
w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
if abs(w - D.BOARD_W) > 0.2 or abs(h - D.BOARD_H) > 0.2:
    err("board is %.2f x %.2f mm" % (w, h))

if errors:
    print("\n".join(errors))
    print("FAILED: %d problem(s)" % len(errors))
    sys.exit(1)
print("OK: 2 modules (%d pads each, pins + mirrors), %d field squares, %d holes, "
      "2 reset optocouplers, no supply next to a GPIO; board %.2f x %.2f mm"
      % (len(D.module_pads()), len(D.field_squares()), len(D.holes()), w, h))
