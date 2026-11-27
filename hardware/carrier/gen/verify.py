#!/usr/bin/env python3
"""Independent check of the finished board against the intended wiring.

KiCad's DRC proves that the copper matches the nets stored in the board. This
script proves that those nets are the ones we want: the expected wiring is
written out again below, by hand, as a table (it deliberately does not import
design.py), and compared with what is in carrier.kicad_pcb.

    verify.py [board.kicad_pcb]      exit status 0 = everything matches
"""
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "carrier.kicad_pcb")

SLOTS = ["H", "T1", "T2", "T3", "T4"]
GPIOS = ["GP%d" % n for n in list(range(0, 16)) + [26, 27, 28, 29]]

# hub pin -> (target, target pin), through the target's series jumper
LINKS = {
    "GP0": ("T1", "GP15"), "GP1": ("T1", "GP13"), "GP2": ("T1", "GP14"), "GP3": ("T1", "GP12"),
    "GP4": ("T2", "GP15"), "GP5": ("T2", "GP13"), "GP6": ("T2", "GP14"), "GP7": ("T2", "GP12"),
    "GP8": ("T3", "GP15"), "GP9": ("T3", "GP13"), "GP10": ("T3", "GP14"), "GP11": ("T3", "GP12"),
    "GP12": ("T4", "GP15"), "GP13": ("T4", "GP13"), "GP14": ("T4", "GP14"), "GP15": ("T4", "GP12"),
}
# bus line -> (hub pin, pin on every target), each through a series jumper
BUS = {0: ("GP26", "GP8"), 1: ("GP27", "GP9"), 2: ("GP28", "GP10"), 3: ("GP29", "GP11")}
# auxiliary USB port: slot kind -> (D+, D-, pull-up enable)
AUX = {"H": ("GP28", "GP29", "GP27"), "T": ("GP0", "GP1", "GP2")}

# module pin positions, module frame (mm), from the Waveshare drawing
PIN_XY = {}
for i, n in enumerate(["5V", "GND", "3V3", "GP29", "GP28", "GP27", "GP26", "GP15", "GP14"]):
    PIN_XY[n] = (1.38, 1.59 + 2.54 * i)
for i in range(9):
    PIN_XY["GP%d" % i] = (16.62, 1.59 + 2.54 * i)
for i, n in enumerate(["GP13", "GP12", "GP11", "GP10", "GP9"]):
    PIN_XY[n] = (3.92 + 2.54 * i, 21.91)

errors = []


def check(cond, msg):
    if not cond:
        errors.append(msg)


def main():
    b = pcbnew.LoadBoard(BOARD)
    fps = {fp.GetReference(): fp for fp in b.GetFootprints()}

    def nets(ref, number=None):
        return sorted(set(p.GetNetname() for p in fps[ref].Pads()
                          if number is None or p.GetNumber() == number))

    def net(ref, number):
        n = nets(ref, number)
        check(len(n) == 1, "%s pad %s: expected one net, got %s" % (ref, number, n))
        return n[0]

    # ---- union-find over nets, joined by the bridged series jumpers ---------
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # (the BYP and RSTEN jumpers are open: not part of the wiring)
    jumpers = [r for r in fps if r.startswith("JP_")
               and not r.endswith(("_BYP", "_RSTEN"))]
    check(len(jumpers) == 36, "expected 36 series jumpers, found %d" % len(jumpers))
    for r in jumpers:
        a, c = net(r, "1"), net(r, "2")
        check(a != c, "%s has both pads on %s" % (r, a))
        parent[find(a)] = find(c)

    # ---- 1. module pins: geometry ------------------------------------------
    for s in SLOTS:
        fp = fps["U_" + s]
        o = fp.GetPosition()
        rot = round(fp.GetOrientationDegrees()) % 360
        for name, (x, y) in PIN_XY.items():
            vx, vy = {0: (x, y), 90: (y, -x), 180: (-x, -y), 270: (-y, x)}[rot]
            want = (pcbnew.ToMM(o.x) + vx, pcbnew.ToMM(o.y) + vy)
            hit = [p for p in fp.Pads() if p.GetNumber() == name
                   and abs(pcbnew.ToMM(p.GetPosition().x) - want[0]) < 1e-3
                   and abs(pcbnew.ToMM(p.GetPosition().y) - want[1]) < 1e-3]
            check(len(hit) == 1, "U_%s: no pad %s at its module position" % (s, name))
            check(len(nets("U_" + s, name)) == 1,
                  "U_%s: pin %s and its mirror hole are on different nets" % (s, name))
        check(len([p for p in fp.Pads()]) == 46, "U_%s: expected 23 pins + 23 mirror holes" % s)

    # ---- 2. signal wiring: the partition of all GPIO pins -------------------
    expected = []          # list of sets of (slot, pin) that must be together
    used = set()
    for hp, (t, tp) in LINKS.items():
        expected.append({("H", hp), (t, tp)})
    for i, (hp, tp) in BUS.items():
        expected.append({("H", hp)} | {(t, tp) for t in SLOTS[1:]})
    for g in expected:
        used |= g
    for s in SLOTS:
        for p in GPIOS:
            if (s, p) not in used:
                expected.append({(s, p)})     # free pin: connected to nothing else
    groups = {}
    for s in SLOTS:
        for p in GPIOS:
            groups.setdefault(find(net("U_" + s, p)), set()).add((s, p))
    got = sorted(sorted(g) for g in groups.values())
    want = sorted(sorted(g) for g in expected)
    for g in want:
        check(g in got, "missing connection group: %s" % g)
    for g in got:
        check(g in want, "unexpected connection group: %s" % g)

    # every link / bus pin of a target goes through exactly one jumper; hub
    # link pins are direct, hub bus pins have one
    for s in SLOTS:
        n_j = len([r for r in jumpers if r.startswith("JP_%s_" % s)])
        check(n_j == (4 if s == "H" else 8), "slot %s: %d jumpers" % (s, n_j))
    for i, (hp, tp) in BUS.items():
        check("BUS%d" % i in nets("JP_H_%s" % hp[2:]), "hub %s jumper is not on BUS%d" % (hp, i))
        check(net("J_BUS", str(i + 2)) == "BUS%d" % i, "J_BUS pin %d is not BUS%d" % (i + 2, i))
        check(set(nets("R_BUS%d" % i)) == {"BUS%d" % i, "H_3V3"}, "R_BUS%d wiring" % i)
    check(net("J_BUS", "1") == "GND" and net("J_BUS", "6") == "H_3V3", "J_BUS power pins")

    # ---- 3. power: nothing ties two modules' supplies together --------------
    for rail in ("5V", "3V3"):
        seen = [find(net("U_" + s, rail)) for s in SLOTS]
        check(len(set(seen)) == 5, "%s rails of different slots are joined" % rail)
        for s in SLOTS:
            check(net("U_" + s, rail) == "%s_%s" % (s, rail), "U_%s %s net" % (s, rail))
    check(all(net("U_" + s, "GND") == "GND" for s in SLOTS), "module grounds")
    check(net("J_5V", "1") == "5V_BUS" and net("J_5V", "2") == "GND", "5 V terminal")
    check(set(nets("C1")) == {"5V_BUS", "GND"}, "bulk capacitor")

    # ---- 4. auxiliary USB strip of every slot -------------------------------
    for s in SLOTS:
        dp, dm, pu = ["%s_%s" % (s, p) for p in AUX["H" if s == "H" else "T"]]
        u = "J_%s_USB" % s
        for pads, want_net in ((("A1", "A12", "B1", "B12", "S1"), "GND"),
                               (("A4", "A9", "B4", "B9"), s + "_AUXV"),
                               (("A6", "B6"), s + "_AUX_DP"), (("A7", "B7"), s + "_AUX_DM"),
                               (("A5",), s + "_CC1"), (("B5",), s + "_CC2"),
                               (("A8", "B8"), "")):
            for pn in pads:
                check(net(u, pn) == want_net, "%s pad %s: %s, expected %s" % (
                    u, pn, net(u, pn), want_net or "no net"))
        check(set(nets("R_%s_DP" % s)) == {s + "_AUX_DP", dp}, "R_%s_DP wiring" % s)
        check(set(nets("R_%s_DM" % s)) == {s + "_AUX_DM", dm}, "R_%s_DM wiring" % s)
        check(set(nets("R_%s_PU" % s)) == {dp, pu}, "R_%s_PU wiring" % s)
        check(set(nets("R_%s_CC1" % s)) == {s + "_CC1", "GND"}, "R_%s_CC1 wiring" % s)
        check(set(nets("R_%s_CC2" % s)) == {s + "_CC2", "GND"}, "R_%s_CC2 wiring" % s)
        # breakout header: VBUS, D-, D+, GND, with VBUS on pin 1
        check([net("J_%s_AUX" % s, str(i)) for i in (1, 2, 3, 4)]
              == [s + "_AUXV", s + "_AUX_DM", s + "_AUX_DP", "GND"], "J_%s_AUX order" % s)
        # selector: 5V | AUX | BUS | 5V | DIO in a row, diode from DIO (anode) to BUS.
        # On targets the AUX pin feeds the switch input, on the hub the port.
        aux_in = s + ("_AUXV" if s == "H" else "_AUXIN")
        check([net("J_%s_PWR" % s, str(i)) for i in (1, 2, 3, 4, 5)]
              == [s + "_5V", aux_in, "5V_BUS", s + "_5V", s + "_SRC"],
              "J_%s_PWR order" % s)
        if s != "H":
            # VBUS switch: P-MOSFET source on the selector side, drain on the
            # port; N-MOSFET pulls its gate down when GP3 is high
            g = s + "_SWG"
            check([net("Q_%s_SW" % s, p) for p in "123"] == [g, aux_in, s + "_AUXV"],
                  "Q_%s_SW pins (G, S, D)" % s)
            check([net("Q_%s_EN" % s, p) for p in "123"] == [s + "_GP3", "GND", g],
                  "Q_%s_EN pins (G, S, D)" % s)
            check(set(nets("R_%s_SWG" % s)) == {g, aux_in}, "R_%s_SWG wiring" % s)
            check(set(nets("R_%s_EN" % s)) == {s + "_GP3", "GND"}, "R_%s_EN wiring" % s)
            check(set(nets("JP_%s_BYP" % s)) == {aux_in, s + "_AUXV"}, "JP_%s_BYP wiring" % s)
            for ref, val in (("Q_%s_SW", "AO3401A"), ("Q_%s_EN", "2N7002")):
                check(fps[ref % s].GetValue() == val, "%s is not %s" % (ref % s, val))
        check(net("D_" + s, "1") == "5V_BUS" and net("D_" + s, "2") == s + "_SRC",
              "D_%s orientation (pad 1 = cathode must be on 5V_BUS)" % s)

    # ---- 5. hub-controlled reset of each target ------------------------------
    # hub link line +0 (the one that meets target GP15) -> RSTEN -> 2N7002 gate
    for hp, (t, tp) in LINKS.items():
        if tp != "GP15":
            continue
        g, run = t + "_RSTG", t + "_RUN"
        check(set(nets("JP_%s_RSTEN" % t)) == {"H_" + hp, g},
              "JP_%s_RSTEN must join H_%s to the gate" % (t, hp))
        check([net("Q_%s_RST" % t, p) for p in "123"] == [g, "GND", run],
              "Q_%s_RST pins (G, S, D)" % t)
        check(fps["Q_%s_RST" % t].GetValue() == "2N7002", "Q_%s_RST is not 2N7002" % t)
        check(set(nets("R_%s_RST" % t)) == {g, "GND"}, "R_%s_RST wiring" % t)
        check(net("J_%s_RUN" % t, "1") == run, "J_%s_RUN pad" % t)

    # ---- 6. prototyping area: GND rail, 3V3 rail, free holes ---------------
    for p in fps["PROTO"].Pads():
        n, want = p.GetNumber(), ""
        if n.startswith("G"):
            want = "GND"
        elif n.startswith("V"):
            want = "H_3V3"
        check(p.GetNetname() == want, "PROTO pad %s on %r, expected %r" % (
            n, p.GetNetname(), want))

    # ---- 7. board outline ----------------------------------------------------
    bb = b.GetBoardEdgesBoundingBox()
    w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
    check(w <= 100.2 and h <= 100.2, "board is %.1f x %.1f mm (> 100 x 100)" % (w, h))

    if errors:
        print("FAILED: %d problem(s)" % len(errors))
        for e in errors:
            print(" -", e)
        return 1
    print("OK: 5 slots, %d link wires, 4 bus lines, 36 jumpers, 5 aux USB ports, "
          "4 VBUS switches, 4 reset drivers, proto area; "
          "board %.1f x %.1f mm" % (len(LINKS), w, h))
    return 0


if __name__ == "__main__":
    sys.exit(main())
