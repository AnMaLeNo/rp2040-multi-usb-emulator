#!/usr/bin/env python3
"""Generate the stick ("barrette") PCB with KiCad's pcbnew API.

    build.py gen      footprint library + unrouted board -> build/unrouted.kicad_pcb
    build.py dsn      export build/stick.dsn for the autorouter
    build.py finish   import build/stick.ses, pour ground, -> stick.kicad_pcb

Same pipeline as ../carrier (see notes there); run with the system python3.
"""
import json
import os
import re
import sys

import pcbnew
from pcbnew import FromMM, ToMM, VECTOR2I

import design as D

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, "build")
LIB = os.path.join(ROOT, "lib", "stick.pretty")
KLIB = "/usr/share/kicad/footprints"
PCB = os.path.join(ROOT, "stick.kicad_pcb")
UNROUTED = os.path.join(BUILD, "unrouted.kicad_pcb")
DSN = os.path.join(BUILD, "stick.dsn")
SES = os.path.join(BUILD, "stick.ses")
PRE = os.path.join(BUILD, "preroutes.json")

OX, OY = 60.0, 50.0
F, B = pcbnew.F_Cu, pcbnew.B_Cu
FS, BS = pcbnew.F_SilkS, pcbnew.B_SilkS


class Tf:
    """Rigid transform: origin + rotation (multiple of 90 deg, CCW on screen)."""

    def __init__(self, ox, oy, rot):
        self.ox, self.oy, self.rot = ox, oy, rot % 360

    def vec(self, x, y):
        return {0: (x, y), 90: (y, -x), 180: (-x, -y), 270: (-y, x)}[self.rot]

    def pt(self, x, y):
        vx, vy = self.vec(x, y)
        return (self.ox + vx, self.oy + vy)


IDENT = Tf(0, 0, 0)


def P(xy):
    return VECTOR2I(FromMM(OX + xy[0]), FromMM(OY + xy[1]))


def unP(v):
    return (ToMM(v.x) - OX, ToMM(v.y) - OY)


def G(c, k):
    return (D.X(c), D.Y(k))


def _d2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


class Ctx:
    def __init__(self, board):
        self.b = board
        self.nets = {}
        self.pre = []
        self.defer = False
        self.texts = []    # (bbox, layer) of silkscreen text placed so far

    def net(self, name):
        if name is None:
            return None
        if name not in self.nets:
            ni = self.b.FindNet(name)
            if ni is None:
                ni = pcbnew.NETINFO_ITEM(self.b, name)
                self.b.Add(ni)
            self.nets[name] = ni
        return self.nets[name]

    def place(self, lib, name, ref, value, xy, rot=0, libdir=None):
        path = libdir or os.path.join(KLIB, lib + ".pretty")
        fp = pcbnew.FootprintLoad(path, name)
        if fp is None:
            raise RuntimeError("footprint not found: %s:%s" % (lib, name))
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        self.b.Add(fp)
        fp.SetPosition(P(xy))
        fp.SetOrientationDegrees(rot)
        return fp

    def set_nets(self, fp, mapping):
        for pad in fp.Pads():
            n = mapping.get(pad.GetNumber())
            if n:
                pad.SetNet(self.net(n))

    def track(self, net, pts, w, layer=F):
        for a, b in zip(pts, pts[1:]):
            self.pre.append(("t", net, a, b, w, layer))
            if not self.defer:
                self._track(net, a, b, w, layer)

    def _track(self, net, a, b, w, layer):
        t = pcbnew.PCB_TRACK(self.b)
        t.SetStart(P(a))
        t.SetEnd(P(b))
        t.SetWidth(FromMM(w))
        t.SetLayer(layer)
        t.SetNet(self.net(net))
        t.SetLocked(True)
        self.b.Add(t)

    def _via(self, net, xy, dia=D.VIA_D, drill=D.VIA_DRILL):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(P(xy))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(F, B)
        v.SetWidth(F, FromMM(dia))
        v.SetDrill(FromMM(drill))
        v.SetNet(self.net(net))
        v.SetLocked(True)
        self.b.Add(v)

    def line(self, a, b, layer, w=0.12):
        s = pcbnew.PCB_SHAPE(self.b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(P(a))
        s.SetEnd(P(b))
        s.SetLayer(layer)
        s.SetWidth(FromMM(w))
        self.b.Add(s)

    def text(self, s, xy, size=1.0, layer=FS, angle=0, hj=0, thick=None):
        t = pcbnew.PCB_TEXT(self.b)
        t.SetText(s)
        t.SetPosition(P(xy))
        t.SetLayer(layer)
        t.SetTextSize(VECTOR2I(FromMM(size * 0.9), FromMM(size)))
        t.SetTextThickness(FromMM(thick or max(0.15, size * 0.15)))
        t.SetHorizJustify({-1: pcbnew.GR_TEXT_H_ALIGN_LEFT,
                           0: pcbnew.GR_TEXT_H_ALIGN_CENTER,
                           1: pcbnew.GR_TEXT_H_ALIGN_RIGHT}[hj])
        t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
        t.SetTextAngleDegrees(angle)
        if layer == BS:
            t.SetMirrored(True)
        self.b.Add(t)
        return t

    def text_if_free(self, s, xy, size=0.8, hj=0, layer=FS, margin=0.2):
        """Place a text only where it clears every pad (labels that would sit
        on an optocoupler or resistor pad under a module are dropped)."""
        t = self.text(s, xy, size=size, layer=layer, hj=hj, thick=0.12)
        bb = t.GetBoundingBox()
        x0, y0 = unP(VECTOR2I(bb.GetLeft(), bb.GetTop()))
        x1, y1 = unP(VECTOR2I(bb.GetRight(), bb.GetBottom()))
        r = D.PAD_D / 2 + margin
        for fp in self.b.GetFootprints():
            for pad in fp.Pads():
                px, py = unP(pad.GetPosition())
                if x0 - r < px < x1 + r and y0 - r < py < y1 + r:
                    self.b.Remove(t)
                    return None
        return t


# ----------------------------------------------------------------------------
# footprints written as text (usable from the KiCad GUI as well)
# ----------------------------------------------------------------------------
def _pad(name, x, y, rect=False):
    return ('\t(pad "%s" thru_hole %s (at %g %g) (size %g %g) (drill %g) '
            '(layers "*.Cu" "*.Mask"))' % (name, "rect" if rect else "circle",
                                           x, y, D.PAD_D, D.PAD_D, D.DRILL))


def _line(x1, y1, x2, y2, layer, w=0.12):
    return ('\t(fp_line (start %g %g) (end %g %g) (stroke (width %g) '
            '(type solid)) (layer "%s"))' % (x1, y1, x2, y2, w, layer))


def _rect(x1, y1, x2, y2, layer, w):
    return [_line(x1, y1, x2, y1, layer, w), _line(x2, y1, x2, y2, layer, w),
            _line(x2, y2, x1, y2, layer, w), _line(x1, y2, x1, y1, layer, w)]


def _header(name, descr):
    return ['(footprint "%s"' % name, '\t(version 20241229)',
            '\t(generator "stick-gen")', '\t(layer "F.Cu")',
            '\t(descr "%s")' % descr,
            '\t(property "Reference" "REF**" (at 0 -2 0) (layer "F.Fab") '
            '(effects (font (size 1 1) (thickness 0.15))))',
            '\t(property "Value" "%s" (at 0 2 0) (layer "F.Fab") '
            '(effects (font (size 1 1) (thickness 0.15))))' % name,
            '\t(attr through_hole)']


def write_footprints():
    os.makedirs(LIB, exist_ok=True)
    # module socket: pins + mirror holes; courtyard only around the three
    # header rows, so parts may sit under the module (it stands 11 mm high
    # on female headers)
    L = _header("RP2040-Zero_Socket",
                "RP2040-Zero on 2.54 mm female headers, every pin doubled by a "
                "mirror hole 2.54 mm outside. Origin: module top-left corner, "
                "USB-C edge up.")
    W, H = D.MOD_W, D.MOD_H
    L += [_line(0, 0, W, 0, "F.SilkS"), _line(0, 0, 0, H, "F.SilkS"),
          _line(W, 0, W, H, "F.SilkS"),
          _line(4.5, 0, 4.5, 6.3, "F.SilkS"), _line(13.5, 0, 13.5, 6.3, "F.SilkS"),
          _line(4.5, 6.3, 13.5, 6.3, "F.SilkS")]
    L += _rect(0, 0, W, H, "F.Fab", 0.1)
    yl = D.ROW_LAST_Y
    L += _rect(D.MIRROR_L_X - 1.0, -0.2, D.COL_L_X + 1.0, yl + 1.0, "F.CrtYd", 0.05)
    L += _rect(D.COL_R_X - 1.0, -0.2, D.MIRROR_R_X + 1.0, yl + 1.0, "F.CrtYd", 0.05)
    L += _rect(D.BOTTOM_X0 - 1.0, yl - 1.0, D.BOTTOM_X0 + 4 * D.PITCH + 1.0,
               D.MIRROR_B_Y + 1.0, "F.CrtYd", 0.05)
    for (name, x, y, mirror) in D.module_pads():
        L.append(_pad(name, x, y, rect=(name == "5V" and not mirror)))
    L.append(')')
    open(os.path.join(LIB, "RP2040-Zero_Socket.kicad_mod"), "w").write("\n".join(L) + "\n")

    # one plated hole (for a header pin, a jumper cap, a wire or a part leg)
    L = _header("Hole", "One plated hole on the 2.54 mm grid") + [_pad("1", 0, 0), ')']
    open(os.path.join(LIB, "Hole.kicad_mod"), "w").write("\n".join(L) + "\n")


# ----------------------------------------------------------------------------
# board content
# ----------------------------------------------------------------------------
def add_outline(c):
    W, H = D.BOARD_W, D.BOARD_H
    E = pcbnew.Edge_Cuts
    for a, b in [((0, 0), (W, 0)), ((W, 0), (W, H)), ((W, H), (0, H)), ((0, H), (0, 0))]:
        c.line(a, b, E, 0.1)


def add_module(c, m):
    ox, oy, rot = D.SLOTS[m]
    tf = Tf(ox, oy, rot)
    fp = c.place("stick", "RP2040-Zero_Socket", "U%s" % m, "RP2040-Zero (%s)" % m,
                 (ox, oy), rot, libdir=LIB)
    c.set_nets(fp, {n: D.pin_net(m, n) for n in
                    D.LEFT_PINS + D.RIGHT_PINS + D.BOTTOM_PINS})
    for pad in fp.Pads():
        got = unP(pad.GetPosition())
        if not any(_d2(got, tf.pt(x, y)) < 1e-6 for (n, x, y, _) in D.module_pads()
                   if n == pad.GetNumber()):
            raise RuntimeError("module %s pad %s misplaced" % (m, pad.GetNumber()))
        # every module pin is on the board grid
        gx, gy = (got[0] - 1.27) / D.PITCH, (got[1] - 1.59) / D.PITCH
        if abs(gx - round(gx)) > 1e-3 or abs(gy - round(gy)) > 1e-3:
            raise RuntimeError("module %s pad %s off grid: %s" % (m, pad.GetNumber(), got))
    # pin <-> mirror stubs
    for (name, x, y, mirror) in D.module_pads():
        if mirror:
            continue
        if abs(x - D.COL_L_X) < 1e-6:
            end = (D.MIRROR_L_X, y)
        elif abs(x - D.COL_R_X) < 1e-6:
            end = (D.MIRROR_R_X, y)
        else:
            end = (x, D.MIRROR_B_Y)
        w = D.W_PWR if name in ("5V", "GND", "3V3") else 0.2
        c.track(D.pin_net(m, name), [tf.pt(x, y), tf.pt(*end)], w)
    return tf


def add_module_labels(c, m, tf):
    short = lambda n: {"GND": "G", "3V3": "3V", "5V": "5V"}.get(n, n[2:])
    for i, n in enumerate(D.LEFT_PINS[:-1]):
        x, y = tf.pt(D.COL_L_X + 1.15, D.ROW0_Y + i * D.PITCH)
        c.text_if_free(short(n), (x, y), hj=-1 if tf.rot == 0 else 1)
    for i, n in enumerate(D.RIGHT_PINS[:-1]):
        x, y = tf.pt(D.COL_R_X - 1.15, D.ROW0_Y + i * D.PITCH)
        c.text_if_free(short(n), (x, y), hj=1 if tf.rot == 0 else -1)
    for i, n in enumerate(D.BOTTOM_PINS):
        c.text_if_free(short(n), tf.pt(D.BOTTOM_X0 + i * D.PITCH, D.ROW_LAST_Y - 1.5))
    c.text("USB", tf.pt(9.0, 3.2), size=0.9)
    c.text(m, tf.pt(9.0, 14.3), size=1.3)


def add_holes(c):
    for (col, k, net, ref) in D.holes():
        fp = c.place("stick", "Hole", ref, net or "free", G(col, k), libdir=LIB)
        if net:
            c.set_nets(fp, {"1": net})
            if net == "GND":
                for pad in fp.Pads():
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    # rails drawn straight, one segment per pair of holes (the autorouter
    # only sees a pad as connected at a segment end)


def add_optos(c):
    for m in ("A", "B"):
        for (kind, ref, (col, k), rot, nets) in D.opto_parts(m):
            if kind == "opto":
                fp = c.place("Package_DIP", "DIP-4_W7.62mm", ref, "PC817 (option)",
                             G(col, k), rot)
            else:
                fp = c.place("Resistor_THT",
                             "R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
                             ref, "1k (option)", G(col, k), rot)
            c.set_nets(fp, nets)
            for pad in fp.Pads():
                if pad.GetNetname() == "GND":
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
                x, y = unP(pad.GetPosition())
                gx, gy = (x - 1.27) / D.PITCH, (y - 1.59) / D.PITCH
                if abs(gx - round(gx)) > 1e-3 or abs(gy - round(gy)) > 1e-3:
                    raise RuntimeError("%s pad %s off grid" % (ref, pad.GetNumber()))


def add_texts(c):
    # field: pair number in the middle of each square, frame around the field
    for (n, col, k) in D.field_squares():
        x, y = D.X(col) + D.PITCH / 2, D.Y(k) + D.PITCH / 2
        c.text(str(n), (x, y), size=0.8, thick=0.12)
    x0, x1, xm = D.X(1) - 1.27, D.X(6) + 1.27, D.X(4) + 1.27
    y0, y1 = D.Y(D.FIELD_ROW0) - 1.27, D.Y(D.FIELD_ROW0 + 5) + 1.27
    ys = D.Y(D.FIELD_ROW0 + 3) + 1.27
    for a, b_ in [((x0, y0), (x1, y0)), ((x1, y0), (x1, ys)), ((x1, ys), (xm, ys)),
                  ((xm, ys), (xm, y1)), ((xm, y1), (x0, y1)), ((x0, y1), (x0, y0))]:
        c.line(a, b_, FS, 0.12)
    c.text("LIEN A-B  - direct  | croise", (D.BOARD_W / 2, D.Y(D.FIELD_ROW0 - 1)),
           size=0.8, thick=0.12)
    c.text("v1", ((D.X(5) + D.X(6)) / 2, D.Y(D.FIELD_ROW0 + 4) + 0.2), size=0.9)
    c.text("11/26", ((D.X(5) + D.X(6)) / 2, D.Y(D.FIELD_ROW0 + 5) - 0.2), size=0.7,
           thick=0.12)

    # control rows
    k = D.CTRL_K
    c.text("RUN A", (D.X(2) + 1.3, D.Y(k)), size=0.8, thick=0.12)
    c.text("B7>A", (D.X(6) - 0.4, D.Y(k)), size=0.8, hj=-1, thick=0.12)
    kb = D.SYM_K - k
    c.text("RUN B", (D.BOARD_W - D.X(2) - 1.3, D.Y(kb)), size=0.8, thick=0.12)
    c.text("A7>B", (D.BOARD_W - D.X(6) + 0.4, D.Y(kb)), size=0.8, hj=1, thick=0.12)

    # bus block
    for i, (line, pin) in enumerate(D.BUS_ROWS):
        s = "%s  A|S|B" % line if i == 0 else "%s = %s" % (line, pin[2:])
        c.text(s, (D.X(3) + 1.1, D.Y(D.BUS_ROW0 + i)), size=0.8, hj=-1, thick=0.12)
    vc, vk = D.VB_ROW
    c.text("5V A|VB|B", (D.X(vc) - 1.1, D.Y(vk)), size=0.8, hj=1, thick=0.12)
    c.text("3V3 = A ou B, pas les deux", (D.BOARD_W / 2, D.Y(D.P3V3_RAIL_K - 1)),
           size=0.8, thick=0.12)
    c.text("A", (D.X(0), D.Y(D.P3V3_RAIL_K)), size=0.8, thick=0.12)
    c.text("B", (D.X(8), D.Y(D.P3V3_RAIL_K)), size=0.8, thick=0.12)
    c.text("PROTO", (D.X(8), D.Y(D.P3V3_RAIL_K + 1)), size=0.7, angle=90, thick=0.12)
    c.text("G", (D.X(0), D.Y(D.GND_RAIL_K)), size=0.8, thick=0.12)

    # back side: short reference, in the free bands under the modules
    y = 1.4
    for s in ["BARRETTE RP2040x2 v1", "cavalier: A<>B",
              "- direct  | croise", "S0-3=GP26-29 VB=5V",
              "A7/B7>RUN autre"]:
        c.text(s, (D.BOARD_W / 2, y), size=0.8, layer=BS, thick=0.12)
        y += 1.35
    y = D.BOARD_H - 7.0
    for s in ["EN+1k+PC817=reset", "RUN: fil > RESET",
              "bords: cavaliers", "entre barrettes"]:
        c.text(s, (D.BOARD_W / 2, y), size=0.8, layer=BS, thick=0.12)
        y += 1.35
    c.text("JLCJLCJLCJLC", (D.BOARD_W / 2, D.Y(D.P3V3_RAIL_K - 1)), size=0.8,
           layer=BS, thick=0.12)


def new_board(path):
    b = pcbnew.NewBoard(path)
    bds = b.GetDesignSettings()
    bds.m_MinClearance = FromMM(D.CLEARANCE)
    bds.m_TrackMinWidth = FromMM(D.W_MIN)
    bds.m_ViasMinSize = FromMM(0.5)
    bds.m_ViasMinAnnularWidth = FromMM(0.13)
    bds.m_MinThroughDrill = FromMM(0.3)
    bds.m_HoleClearance = FromMM(0.25)
    bds.m_HoleToHoleMin = FromMM(D.HOLE_TO_HOLE)
    bds.m_CopperEdgeClearance = FromMM(D.EDGE_CLEARANCE)
    bds.m_MinSilkTextHeight = FromMM(0.7)
    bds.m_MinSilkTextThickness = FromMM(0.12)
    ns = bds.m_NetSettings
    d = ns.GetDefaultNetclass()
    d.SetClearance(FromMM(D.CLEARANCE))
    d.SetTrackWidth(FromMM(D.W_SIG))
    d.SetViaDiameter(FromMM(D.VIA_D))
    d.SetViaDrill(FromMM(D.VIA_DRILL))
    for name in ("Power", "GND"):
        nc = pcbnew.NETCLASS(name)
        nc.SetClearance(FromMM(D.CLEARANCE))
        nc.SetTrackWidth(FromMM(D.W_PWR))
        nc.SetViaDiameter(FromMM(D.VIA_D))
        nc.SetViaDrill(FromMM(D.VIA_DRILL))
        ns.SetNetclass(name, nc)
    for pat in ("*_5V", "VB", "*_3V3", "P3V3"):
        ns.SetNetclassPatternAssignment(pat, "Power")
    ns.SetNetclassPatternAssignment("GND", "GND")
    return b


def populate(c):
    add_outline(c)
    tfs = {m: add_module(c, m) for m in ("A", "B")}
    add_holes(c)
    add_optos(c)
    for m in ("A", "B"):
        add_module_labels(c, m, tfs[m])
    add_texts(c)


# ----------------------------------------------------------------------------
# stages (same as the carrier's)
# ----------------------------------------------------------------------------
def stage_gen():
    os.makedirs(BUILD, exist_ok=True)
    write_footprints()
    b = new_board(UNROUTED)
    c = Ctx(b)
    populate(c)
    pcbnew.SaveBoard(UNROUTED, b)
    json.dump(c.pre, open(PRE, "w"))
    print("nets: %d, footprints: %d, pre-routed items: %d" % (
        b.GetNetCount() - 1, len(b.GetFootprints()), len(c.pre)))


def stage_dsn():
    b = pcbnew.LoadBoard(UNROUTED)
    if not pcbnew.ExportSpecctraDSN(b, DSN):
        raise SystemExit("DSN export failed")
    txt = open(DSN).read()
    # Ground is routed like any other net (the board is too dense for the
    # pours alone to reach every ground hole); the pours come on top.
    txt = re.sub(r"\(clearance %g\)" % round(D.CLEARANCE * 1000, 3),
                 "(clearance %g)" % (D.CLEARANCE_ROUTER * 1000), txt)
    # vias: more room, so that drilled holes stay 0.5 mm apart
    txt, n = re.subn(r"(\(clearance [0-9.]+ \(type smd_smd\)\))",
                     r"\1\n      (clearance %g (type via_via))\n      (clearance %g (type wire_via))"
                     % (D.VIA_VIA_ROUTER * 1000, D.WIRE_VIA_ROUTER * 1000), txt, count=1)
    if n != 1:
        raise SystemExit("rule section not found in DSN")
    i = txt.rindex("\n  (wiring")
    um = lambda xy: "%.4f %.4f" % ((OX + xy[0]) * 1000, -(OY + xy[1]) * 1000)
    out = ["  (wiring"]
    for item in json.load(open(PRE)):
        _, net, a, bb, w, layer = item
        out.append('    (wire (path %s %g  %s  %s)(net "%s")(type fix))' % (
            "F.Cu" if layer == F else "B.Cu", w * 1000, um(a), um(bb), net))
    out.append("  )\n)\n")
    open(DSN, "w").write(txt[:i] + "\n" + "\n".join(out))
    print("wrote", DSN)


def add_zones(c):
    gnd = c.net("GND")
    m = 0.2
    for layer in (F, B):
        z = pcbnew.ZONE(c.b)
        z.SetLayer(layer)
        z.SetNet(gnd)
        z.SetZoneName("GND_%s" % ("F" if layer == F else "B"))
        o = z.Outline()
        o.NewOutline()
        for xy in ((m, m), (D.BOARD_W - m, m), (D.BOARD_W - m, D.BOARD_H - m),
                   (m, D.BOARD_H - m)):
            v = P(xy)
            o.Append(v.x, v.y)
        z.SetLocalClearance(FromMM(0.25))
        z.SetMinThickness(FromMM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THT_THERMAL)
        z.SetThermalReliefGap(FromMM(0.25))
        z.SetThermalReliefSpokeWidth(FromMM(0.4))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        c.b.Add(z)
    pcbnew.ZONE_FILLER(c.b).Fill(c.b.Zones())


def _on_segment(p, a, e, tol=0.002):
    ax, ay, ex, ey = a[0], a[1], e[0], e[1]
    dx, dy = ex - ax, ey - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return _d2(p, a) <= tol * tol
    u = ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2
    if u < -1e-6 or u > 1 + 1e-6:
        return False
    return _d2(p, (ax + u * dx, ay + u * dy)) <= tol * tol


def prune(b, items):
    """Drop copper that leads nowhere (vias on one layer, tracks with a free
    end); ground is left to the pours."""
    pads = {}
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            pads.setdefault(pad.GetNetname(), []).append(pad)

    def pad_at(net, xy, layer):
        return any(p.IsOnLayer(layer) and p.HitTest(P(xy)) for p in pads.get(net, []))

    items = list(items)
    while True:
        tracks = [i for i in items if i[0] == "t"]
        vias = [i for i in items if i[0] == "v"]

        def track_at(net, xy, layer, skip=None):
            return any(t is not skip and t[1] == net and t[5] == layer
                       and _on_segment(xy, t[2], t[3]) for t in tracks)

        def via_at(net, xy):
            return any(v[1] == net and _d2(v[2], xy) < 1e-4 for v in vias)

        bad = []
        for v in vias:
            if v[1] == "GND":
                continue
            n = sum(1 for L in (F, B) if track_at(v[1], v[2], L) or pad_at(v[1], v[2], L))
            if n < 2:
                bad.append(v)
        for t in tracks:
            if t[1] == "GND":
                continue
            for end in (t[2], t[3]):
                if not (pad_at(t[1], end, t[5]) or via_at(t[1], end)
                        or track_at(t[1], end, t[5], skip=t)):
                    bad.append(t)
                    break
        if not bad:
            return items
        ids = set(id(x) for x in bad)
        items = [i for i in items if id(i) not in ids]


def _seg_dist(p, a, e):
    ax, ay, ex, ey = a[0], a[1], e[0], e[1]
    dx, dy = ex - ax, ey - ay
    L2 = dx * dx + dy * dy
    u = 0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return _d2(p, (ax + u * dx, ay + u * dy)) ** 0.5


def _via_spot_checker(b, gap):
    zones = {z.GetLayer(): z for z in b.Zones()}
    r = D.VIA_D / 2
    tracks, others = [], []
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            others.append((unP(t.GetPosition()), ToMM(t.GetWidth(F)) / 2))
        elif t.GetNetname() != "GND":
            tracks.append((unP(t.GetStart()), unP(t.GetEnd()), ToMM(t.GetWidth()) / 2))
    boxes = []
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            bb = pad.GetBoundingBox()
            x0, y0 = unP(VECTOR2I(bb.GetLeft(), bb.GetTop()))
            x1, y1 = unP(VECTOR2I(bb.GetRight(), bb.GetBottom()))
            m = r + gap
            boxes.append((x0 - m, y0 - m, x1 + m, y1 + m))

    def ok(p):
        x, y = p
        return (all(zones[L].HitTestFilledArea(L, P(p), 0) for L in (F, B))
                and not any(bx0 <= x <= bx1 and by0 <= y <= by1
                            for (bx0, by0, bx1, by1) in boxes)
                and all(_seg_dist(p, a, e) >= r + hw + gap for (a, e, hw) in tracks)
                and all(_d2(p, q) ** 0.5 >= r + qr + gap for (q, qr) in others))

    def add(p):
        others.append((p, r))
    return ok, add


def stitch(c, step=2.0, gap=0.3):
    ok, add = _via_spot_checker(c.b, gap)
    n = 0
    y = 1.0
    while y <= D.BOARD_H - 1.0:
        x = 1.0
        while x <= D.BOARD_W - 1.0:
            if ok((x, y)):
                c._via("GND", (x, y))
                add((x, y))
                n += 1
            x += step
        y += step
    return n


def stitch_islands(c, gap=0.25, step=0.25):
    b = c.b
    ok, add = _via_spot_checker(b, gap)
    vias = [unP(t.GetPosition()) for t in b.GetTracks()
            if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    n = 0
    for z in b.Zones():
        L = z.GetLayer()
        polys = z.GetFilledPolysList(L)
        for i in range(polys.OutlineCount()):
            ol = polys.Outline(i)
            if any(ol.PointInside(P(v)) for v in vias):
                continue
            bb = ol.BBox()
            (x0, y0), (x1, y1) = unP(bb.GetOrigin()), unP(bb.GetEnd())
            y, done = y0 + step / 2, False
            while y < y1 and not done:
                x = x0 + step / 2
                while x < x1:
                    p = (x, y)
                    if ol.PointInside(P(p)) and ok(p):
                        c._via("GND", p)
                        add(p)
                        vias.append(p)
                        n += 1
                        done = True
                        break
                    x += step
                y += step
    return n


def stage_finish():
    scratch = pcbnew.LoadBoard(UNROUTED)
    if not pcbnew.ImportSpecctraSES(scratch, SES):
        raise SystemExit("SES import failed")
    pre = [tuple(i) for i in json.load(open(PRE))]
    routed, repeats = [], 0
    for t in scratch.GetTracks():
        net = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            routed.append(("v", net, unP(t.GetPosition()), ToMM(t.GetWidth(F)),
                           ToMM(t.GetDrill())))
        else:
            a, e, layer = unP(t.GetStart()), unP(t.GetEnd()), t.GetLayer()
            if any(s_[1] == net and s_[5] == layer and _on_segment(a, s_[2], s_[3])
                   and _on_segment(e, s_[2], s_[3]) for s_ in pre):
                repeats += 1
                continue
            routed.append(("t", net, a, e, max(ToMM(t.GetWidth()), D.W_MIN), layer))

    b = new_board(PCB)
    c = Ctx(b)
    c.defer = True
    populate(c)
    if [json.loads(json.dumps(i)) for i in c.pre] != [json.loads(json.dumps(i)) for i in pre]:
        raise SystemExit("design changed since 'gen': run gen, dsn and the router again")
    items = prune(b, pre + routed)
    for it in items:
        if it[0] == "t":
            c._track(it[1], it[2], it[3], it[4], it[5])
        else:
            c._via(it[1], it[2], it[3], it[4])
    for t in b.GetTracks():
        t.SetLocked(False)
    print("copper: %d hand-written + %d autorouted items, %d pruned" % (
        len(pre), len(routed), len(pre) + len(routed) - len(items)))
    pcbnew.SaveBoard(PCB, b)

    b = pcbnew.LoadBoard(PCB)
    c = Ctx(b)
    add_zones(c)
    n = stitch(c)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    n_isl = stitch_islands(c)
    if n_isl:
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    print("ground vias: %d on the grid, %d for isolated pieces" % (n, n_isl))
    pcbnew.SaveBoard(PCB, b)
    pro = PCB.replace(".kicad_pcb", ".kicad_pro")
    j = json.load(open(pro))
    sev = j["board"]["design_settings"].setdefault("rule_severities", {})
    sev.update({"lib_footprint_issues": "ignore", "lib_footprint_mismatch": "ignore",
                "silk_edge_clearance": "ignore"})
    json.dump(j, open(pro, "w"), indent=2)
    print("wrote", PCB)


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "gen"
    {"gen": stage_gen, "dsn": stage_dsn, "finish": stage_finish}[stage]()
