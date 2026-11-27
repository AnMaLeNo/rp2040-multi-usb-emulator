#!/usr/bin/env python3
"""Generate the carrier PCB with KiCad's pcbnew API.

    build.py gen      footprint library + unrouted board (placement, nets,
                      hand-written pre-routes) -> build/unrouted.kicad_pcb
    build.py dsn      export build/carrier.dsn for the autorouter
    build.py finish   import build/carrier.ses, pour ground, silkscreen
                      -> carrier.kicad_pcb

Run with the system python3 (the one that ships KiCad's pcbnew module).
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
LIB = os.path.join(ROOT, "lib", "carrier.pretty")
KLIB = "/usr/share/kicad/footprints"
PCB = os.path.join(ROOT, "carrier.kicad_pcb")
UNROUTED = os.path.join(BUILD, "unrouted.kicad_pcb")
DSN = os.path.join(BUILD, "carrier.dsn")
SES = os.path.join(BUILD, "carrier.ses")
PRE = os.path.join(BUILD, "preroutes.json")

# Where the board sits on the KiCad sheet.
OX, OY = 60.0, 50.0

F, B = pcbnew.F_Cu, pcbnew.B_Cu


# ----------------------------------------------------------------------------
# geometry helpers
# ----------------------------------------------------------------------------
class Tf:
    """Rigid transform: origin + rotation (multiple of 90 deg, CCW on screen)."""

    def __init__(self, ox, oy, rot):
        self.ox, self.oy, self.rot = ox, oy, rot % 360

    def vec(self, x, y):
        r = self.rot
        if r == 0:
            return (x, y)
        if r == 90:
            return (y, -x)
        if r == 180:
            return (-x, -y)
        if r == 270:
            return (-y, x)
        raise ValueError(r)

    def pt(self, x, y):
        vx, vy = self.vec(x, y)
        return (self.ox + vx, self.oy + vy)

    def sub(self, x, y, rot):
        px, py = self.pt(x, y)
        return Tf(px, py, self.rot + rot)


IDENT = Tf(0, 0, 0)


def P(xy):
    return VECTOR2I(FromMM(OX + xy[0]), FromMM(OY + xy[1]))


def unP(v):
    return (ToMM(v.x) - OX, ToMM(v.y) - OY)


# ----------------------------------------------------------------------------
# board-building context
# ----------------------------------------------------------------------------
class Ctx:
    def __init__(self, board):
        self.b = board
        self.nets = {}
        self.pre = []      # hand-written copper: ("t", net, a, b, w, layer) / ("v", net, xy)
        self.defer = False  # True: only record it (the finish stage draws it)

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

    # -- footprints -------------------------------------------------------
    def place(self, lib, name, ref, value, tf, x, y, rot=0, libdir=None):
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
        fp.SetPosition(P(tf.pt(x, y)))
        fp.SetOrientationDegrees(tf.rot + rot)
        return fp

    def nets_by_number(self, fp, mapping):
        for pad in fp.Pads():
            n = mapping.get(pad.GetNumber())
            if n:
                pad.SetNet(self.net(n))

    def nets_by_pos(self, fp, tf, items):
        """items: [((x, y) in tf frame, net)] -> nearest pad gets the net."""
        for (xy, n) in items:
            want = tf.pt(*xy)
            best = min(fp.Pads(), key=lambda p: _d2(unP(p.GetPosition()), want))
            if _d2(unP(best.GetPosition()), want) > 0.05 ** 2:
                raise RuntimeError("%s: no pad at %s (nearest %s)" % (
                    fp.GetReference(), want, unP(best.GetPosition())))
            best.SetNet(self.net(n))

    # -- copper -----------------------------------------------------------
    def track(self, net, tf, pts, w, layer=F, record=True):
        pts = [tf.pt(*p) for p in pts]
        for a, b in zip(pts, pts[1:]):
            if record:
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

    def via(self, net, tf, xy, record=True):
        xy = tf.pt(*xy)
        if record:
            self.pre.append(("v", net, xy))
        if not self.defer:
            self._via(net, xy)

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

    # -- graphics ---------------------------------------------------------
    def line(self, a, b, layer, w=0.12):
        s = pcbnew.PCB_SHAPE(self.b)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(P(a))
        s.SetEnd(P(b))
        s.SetLayer(layer)
        s.SetWidth(FromMM(w))
        self.b.Add(s)

    def arc(self, a, mid, b, layer, w=0.12):
        s = pcbnew.PCB_SHAPE(self.b)
        s.SetShape(pcbnew.SHAPE_T_ARC)
        s.SetArcGeometry(P(a), P(mid), P(b))
        s.SetLayer(layer)
        s.SetWidth(FromMM(w))
        self.b.Add(s)

    def text(self, s, xy, size=1.0, layer=pcbnew.F_SilkS, angle=0, hj=0,
             thick=None):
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
        if layer == pcbnew.B_SilkS:
            t.SetMirrored(True)
        self.b.Add(t)
        return t

    def label(self, tf, s, x, y, dx=0, dy=0, size=1.0):
        """Upright text anchored at (x, y) of frame tf, growing towards the
        frame direction (dx, dy) (or centred when that is zero)."""
        angle = 0 if tf.rot in (0, 180) else 90
        axis = (1, 0) if angle == 0 else (0, -1)
        d = tf.vec(dx, dy)
        dot = d[0] * axis[0] + d[1] * axis[1]
        hj = -1 if dot > 0 else (1 if dot < 0 else 0)
        return self.text(s, tf.pt(x, y), size=size, angle=angle, hj=hj)


def _d2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


# ----------------------------------------------------------------------------
# footprint library (written as text so it is reusable from the KiCad GUI)
# ----------------------------------------------------------------------------
def write_slot_footprint():
    os.makedirs(LIB, exist_ok=True)
    L = []
    a = L.append
    a('(footprint "RP2040-Zero_Slot"')
    a('\t(version 20241229)')
    a('\t(generator "carrier-gen")')
    a('\t(layer "F.Cu")')
    a('\t(descr "Waveshare RP2040-Zero on 2.54 mm headers, every pin doubled '
      'by a mirror hole 2.54 mm outside the module. Origin: module top-left '
      'corner, USB-C edge up.")')
    a('\t(property "Reference" "REF**" (at 9 10 0) (layer "F.SilkS") '
      '(effects (font (size 1 1) (thickness 0.15))))')
    a('\t(property "Value" "RP2040-Zero" (at 9 12 0) (layer "F.Fab") '
      '(effects (font (size 1 1) (thickness 0.15))))')
    a('\t(attr through_hole)')

    def ln(x1, y1, x2, y2, layer, w=0.12):
        a('\t(fp_line (start %g %g) (end %g %g) (stroke (width %g) '
          '(type solid)) (layer "%s"))' % (x1, y1, x2, y2, w, layer))

    W, H = D.MOD_W, D.MOD_H
    # silkscreen: sides, top, USB-C connector; no bottom line (pads there)
    ln(0, 0, W, 0, "F.SilkS")
    ln(0, 0, 0, H, "F.SilkS")
    ln(W, 0, W, H, "F.SilkS")
    ln(4.5, 0, 4.5, 6.3, "F.SilkS")
    ln(13.5, 0, 13.5, 6.3, "F.SilkS")
    ln(4.5, 6.3, 13.5, 6.3, "F.SilkS")
    for (x1, y1, x2, y2) in [(0, 0, W, 0), (W, 0, W, H), (W, H, 0, H),
                             (0, H, 0, 0), (4.5, -1.3, 13.5, -1.3),
                             (4.5, -1.3, 4.5, 6.3), (13.5, -1.3, 13.5, 6.3),
                             (4.5, 6.3, 13.5, 6.3)]:
        ln(x1, y1, x2, y2, "F.Fab", 0.1)
    cx1, cy1, cx2, cy2 = -2.05, -0.3, W + 2.05, D.MIRROR_B_Y + 0.95
    for (x1, y1, x2, y2) in [(cx1, cy1, cx2, cy1), (cx2, cy1, cx2, cy2),
                             (cx2, cy2, cx1, cy2), (cx1, cy2, cx1, cy1)]:
        ln(x1, y1, x2, y2, "F.CrtYd", 0.05)
    for (name, x, y, mirror) in D.module_pads():
        shape = "rect" if (name == "5V" and not mirror) else "circle"
        a('\t(pad "%s" thru_hole %s (at %g %g) (size 1.7 1.7) (drill 1) '
          '(layers "*.Cu" "*.Mask"))' % (name, shape, x, y))
    a(')')
    with open(os.path.join(LIB, "RP2040-Zero_Slot.kicad_mod"), "w") as f:
        f.write("\n".join(L) + "\n")


# ----------------------------------------------------------------------------
# slots
# ----------------------------------------------------------------------------
JP_FP = "SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm"
R_FP = "R_0603_1608Metric_Pad0.98x0.95mm_HandSolder"
JP_HALF = 0.65
R_HALF = 0.9125


def short_name(pin):
    return {"GND": "G", "3V3": "3V"}.get(pin, pin[2:] if pin.startswith("GP") else pin)


def add_slot(c, slot):
    tf = Tf(*D.SLOTS[slot])
    fp = c.place("carrier", "RP2040-Zero_Slot", "U_" + slot,
                 "RP2040-Zero (%s)" % slot, tf, 0, 0, libdir=LIB)
    c.nets_by_number(fp, {n: D.pin_net(slot, n) for n in
                          D.LEFT_PINS + D.RIGHT_PINS + D.BOTTOM_PINS})
    # placement self-check: KiCad's rotation must agree with Tf
    for pad in fp.Pads():
        got = unP(pad.GetPosition())
        ok = any(_d2(got, tf.pt(x, y)) < 1e-6
                 for (n, x, y, m) in D.module_pads() if n == pad.GetNumber())
        if not ok:
            raise RuntimeError("slot %s pad %s misplaced" % (slot, pad.GetNumber()))

    # 1:1 stubs between module pads and mirror pads
    for (name, x, y, mirror) in D.module_pads():
        if mirror:
            continue
        w = D.W_PWR if name in ("5V", "GND", "3V3") else D.W_STUB
        if abs(x - D.COL_L_X) < 1e-6:
            end = (D.MIRROR_L_X, y)
        elif abs(x - D.COL_R_X) < 1e-6:
            end = (D.MIRROR_R_X, y)
        else:
            end = (x, D.MIRROR_B_Y)
        c.track(D.pin_net(slot, name), tf, [(x, y), end], w)

    # pin names under the module (visible while the socket is empty)
    # (corner pins GP14 / GP8 have no room for a label; the last labelled pin
    # of each column is nudged up to clear the bottom row's labels)
    for i, n in enumerate(D.LEFT_PINS[:-1]):
        c.label(tf, short_name(n), D.COL_L_X + 1.2,
                D.ROW0_Y + i * D.PITCH - (0.35 if i == 7 else 0), 1, 0)
    for i, n in enumerate(D.RIGHT_PINS[:-1]):
        c.label(tf, short_name(n), D.COL_R_X - 1.2,
                D.ROW0_Y + i * D.PITCH - (0.35 if i == 7 else 0), -1, 0)
    for i, n in enumerate(D.BOTTOM_PINS):
        c.label(tf, short_name(n), D.BOTTOM_X0 + i * D.PITCH,
                D.ROW_LAST_Y - 1.6, size=0.9)
    c.label(tf, "USB", 9.0, 3.4)
    c.label(tf, "HUB" if slot == D.HUB else slot, 9.0, 11.5, size=2.2)

    # names next to the mirror holes, readable with the module plugged in:
    # these two columns are the targets' expansion headers
    if slot != D.HUB:
        right = {"GP0": "0 D+", "GP1": "1 D-", "GP2": "2 PU", "GP3": "3 VB"}
        for i, n in enumerate(D.RIGHT_PINS):
            c.label(tf, right.get(n, n[2:]), D.MIRROR_R_X + 1.1,
                    D.ROW0_Y + i * D.PITCH, 1, 0, size=0.8)
        for i, n in enumerate(D.LEFT_PINS):
            c.text({"GND": "G"}.get(n, n[2:] if n.startswith("GP") else n),
                   tf.pt(D.MIRROR_L_LABEL_X, D.ROW0_Y + i * D.PITCH),
                   size=0.8, angle=90)

    if slot == D.HUB:
        add_hub_jumpers(c, tf)
    else:
        add_target_jumpers(c, slot, tf)


def add_target_jumpers(c, slot, tf):
    jy = D.TARGET_JUMPER_Y
    near, far = jy - JP_HALF, jy + JP_HALF
    for (pin, x) in D.TARGET_JUMPERS:
        fp = c.place("Jumper", JP_FP, "JP_%s_%s" % (slot, pin[2:]),
                     "0R / 0603", tf, x, jy, rot=90)
        c.nets_by_pos(fp, tf, [((x, near), D.pin_net(slot, pin)),
                               ((x, far), D.far_net(slot, pin))])
        n = D.pin_net(slot, pin)
        if pin == "GP14":      # from its mirror pad, straight down
            c.track(n, tf, [(D.MIRROR_L_X, D.ROW_LAST_Y), (x, near)], D.W_STUB)
        elif pin == "GP15":    # dives under the GP14 stub on the back layer
            c.track(n, tf, [(D.COL_L_X, D.ROW_LAST_Y - D.PITCH),
                            (0.11, D.ROW_LAST_Y - D.PITCH + 1.27),
                            (0.11, 23.2), (D.COL_L_X, 24.47)], D.W_SIG, B)
            c.via(n, tf, (D.COL_L_X, 24.47))
            c.track(n, tf, [(D.COL_L_X, 24.47), (x, near)], D.W_STUB)
        elif pin == "GP8":     # from the module pad, straight down
            c.track(n, tf, [(D.COL_R_X, D.ROW_LAST_Y), (x, near)], D.W_STUB)
        else:                  # from the mirror pad of the bottom row
            c.track(n, tf, [(x, D.MIRROR_B_Y), (x, near)], D.W_STUB)
    c.label(tf, "LINK>HUB", 2.65, jy + 2.45, size=1.0)
    c.label(tf, "BUS 3..0", 12.81, jy + 2.45, size=1.0)


def add_hub_jumpers(c, tf):
    jx = D.HUB_JUMPER_X
    near, far = jx + JP_HALF, jx - JP_HALF
    for pin in D.BUS_HUB_PINS:
        y = D.ROW0_Y + D.LEFT_PINS.index(pin) * D.PITCH
        fp = c.place("Jumper", JP_FP, "JP_H_%s" % pin[2:], "0R / 0603",
                     tf, jx, y, rot=0)
        c.nets_by_pos(fp, tf, [((near, y), D.pin_net(D.HUB, pin)),
                               ((far, y), D.far_net(D.HUB, pin))])
        c.track(D.pin_net(D.HUB, pin), tf, [(D.MIRROR_L_X, y), (near, y)],
                D.W_STUB)


# ----------------------------------------------------------------------------
# auxiliary USB strip (see design.py for the frame)
# ----------------------------------------------------------------------------
PAD_Y = -4.045
JAUX_Y = -8.5
RES_Y = -12.0
JPWR_Y = -18.2
DIO_Y = -21.3
X_CC, X_D = 3.0, 1.5     # resistor columns (CC1/CC2, D-/D+); pull-up at 0


def pwr_x(slot):
    """x of the five selector pins in the strip frame (5V, AUX, BUS, 5V, DIO)."""
    dx = D.PWR_DX_HUB if slot == D.HUB else 0.0
    return [dx + (i - 2) * D.PITCH for i in range(5)]


def strip_tf(slot):
    if slot == D.HUB:
        return Tf(*D.HUB_STRIP)
    return Tf(*D.SLOTS[slot]).sub(*D.STRIP_IN_SLOT)


def add_strip(c, slot):
    tf = strip_tf(slot)
    dp, dm, pu = [D.pin_net(slot, p) for p in D.AUX_PINS["H" if slot == D.HUB else "T"]]
    s = slot + "_"
    auxv, cc1, cc2 = s + "AUXV", s + "CC1", s + "CC2"
    switched = slot != D.HUB
    # what the selector's AUX pin feeds: the switch input on targets, the
    # port itself on the hub
    auxin = s + "AUXIN" if switched else auxv
    adp, adm = s + "AUX_DP", s + "AUX_DM"
    v5, src = D.pin_net(slot, "5V"), s + "SRC"

    usb = c.place("Connector_USB", "USB_C_Receptacle_HRO_TYPE-C-31-M-12",
                  "J_%s_USB" % slot, "USB-C 16P (HRO TYPE-C-31-M-12)", tf, 0, 0)
    c.nets_by_number(usb, {
        "A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "S1": "GND",
        "A4": auxv, "A9": auxv, "B4": auxv, "B9": auxv,
        "A5": cc1, "B5": cc2, "A6": adp, "B6": adp, "A7": adm, "B7": adm})

    # -- breakout header: VBUS, D-, D+, GND (connector side of the 22R) ----
    jaux = c.place("Connector_PinHeader_2.54mm", "PinHeader_1x04_P2.54mm_Vertical",
                   "J_%s_AUX" % slot, "USB breakout 1x4", tf, -3.81, JAUX_Y, rot=90)
    c.nets_by_pos(jaux, tf, [((-3.81, JAUX_Y), auxv), ((-1.27, JAUX_Y), adm),
                             ((1.27, JAUX_Y), adp), ((3.81, JAUX_Y), "GND")])

    # -- resistors ----------------------------------------------------------
    def res(ref, val, x, top, bottom):
        fp = c.place("Resistor_SMD", R_FP, ref, val, tf, x, RES_Y, rot=90)
        c.nets_by_pos(fp, tf, [((x, RES_Y + R_HALF), top),
                               ((x, RES_Y - R_HALF), bottom)])

    rt, rb = RES_Y + R_HALF, RES_Y - R_HALF
    res("R_%s_CC1" % slot, "5k1", -X_CC, cc1, "GND")
    res("R_%s_DM" % slot, "22R", -X_D, adm, dm)
    res("R_%s_PU" % slot, "1k5", 0.0, pu, dp)
    res("R_%s_DP" % slot, "22R", X_D, adp, dp)
    res("R_%s_CC2" % slot, "5k1", X_CC, cc2, "GND")

    # -- power selector 1x4: BUS | AUX | 5V | DIO and its diode -------------
    # Five pins in a row: 5V | AUX | BUS | 5V | DIO. Every useful pair is
    # adjacent, so plain 2-pin jumper caps cover all cases (two caps at once
    # where it makes sense): AUX-5V, AUX-BUS, BUS-5V, 5V-DIO.
    px = pwr_x(slot)        # x of the five pins, strip frame
    jpwr = c.place("Connector_PinHeader_2.54mm", "PinHeader_1x05_P2.54mm_Vertical",
                   "J_%s_PWR" % slot, "power select 1x5", tf, px[0], JPWR_Y, rot=90)
    c.nets_by_pos(jpwr, tf, [((px[0], JPWR_Y), v5), ((px[1], JPWR_Y), auxin),
                             ((px[2], JPWR_Y), "5V_BUS"), ((px[3], JPWR_Y), v5),
                             ((px[4], JPWR_Y), src)])
    dx_ = px[3]             # diode sits under the BUS..DIO pins
    dio = c.place("Diode_SMD", "D_SOD-123", "D_%s" % slot, "B5819W (Schottky 1A)",
                  tf, dx_, DIO_Y, rot=0)
    c.nets_by_pos(dio, tf, [((dx_ - 1.65, DIO_Y), "5V_BUS"), ((dx_ + 1.65, DIO_Y), src)])
    kpad = min(dio.Pads(), key=lambda p: _d2(unP(p.GetPosition()), tf.pt(dx_ - 1.65, DIO_Y)))
    if kpad.GetNumber() != "1":
        raise RuntimeError("diode cathode is not on the 5V_BUS side")

    # -- pre-routed copper ---------------------------------------------------
    t = lambda net, pts, w=D.W_SIG, layer=F: c.track(net, tf, pts, w, layer)
    # ground pins to the shell pads
    t("GND", [(-3.25, -3.9), (-4.32, -3.9)], 0.3)
    t("GND", [(3.25, -3.9), (4.32, -3.9)], 0.3)
    # CC1 / CC2
    t(cc1, [(-1.25, PAD_Y), (-1.25, -5.25), (-2.54, -6.54), (-2.54, -10.0),
            (-X_CC, -10.46), (-X_CC, rt)])
    t(cc2, [(1.75, PAD_Y), (1.75, -5.25), (2.54, -6.04), (2.54, -10.0),
            (X_CC, -10.46), (X_CC, rt)])
    # D+ : A6 + B6 joined outside the pad row
    t(adp, [(-0.25, PAD_Y), (-0.25, -5.3), (0.75, -5.3), (0.75, PAD_Y)])
    t(adp, [(0.75, -5.3), (0.75, -5.75), (1.27, -6.27), (1.27, JAUX_Y),
            (1.27, -10.0), (X_D, -10.23), (X_D, rt)])
    # D- : A7 + B7 joined under the connector body
    t(adm, [(0.25, PAD_Y), (0.25, -2.8), (-0.75, -2.8), (-0.75, PAD_Y)])
    t(adm, [(-0.75, PAD_Y), (-0.75, -5.75), (-1.27, -6.27), (-1.27, JAUX_Y),
            (-1.27, -10.0), (-X_D, -10.23), (-X_D, rt)])
    # VBUS: left pair on the front, right pair through the back layer
    t(auxv, [(-2.45, PAD_Y), (-2.45, -5.3), (-3.81, -6.66), (-3.81, JAUX_Y)], 0.4)
    t(auxv, [(2.45, PAD_Y), (2.45, -5.05), (3.3, -5.9)], 0.4)
    c.via(auxv, tf, (3.3, -5.9))
    t(auxv, [(3.3, -5.9), (-3.05, -5.9), (-3.81, -6.66), (-3.81, JAUX_Y)], 0.4, B)
    if not switched:    # hub: selector straight to the port
        t(auxv, [(-3.81, JAUX_Y), (-3.81, JPWR_Y + abs(px[1] + 3.81)), (px[1], JPWR_Y)],
          D.W_PWR, B)
    # (targets: the autorouter joins the port and the selector to the switch)
    # the two 5V pins of the selector, joined above the row
    jy_ = JPWR_Y + 2.0
    t(v5, [(px[0], JPWR_Y), (px[0], jy_ - 0.6), (px[0] + 0.6, jy_), (px[3] - 0.6, jy_),
           (px[3], jy_ - 0.6), (px[3], JPWR_Y)], D.W_PWR)
    # pull-up: its D+ end joins the MCU side of the D+ resistor
    t(dp, [(0.0, rb), (X_D, rb)], D.W_STUB)
    t(pu, [(0.0, rt), (0.0, -9.5)], D.W_STUB)
    c.via(pu, tf, (0.0, -9.5))
    # CC resistors to ground
    for x in (-X_CC, X_CC):
        t("GND", [(x, rb), (x, rb - 1.3)], 0.3)
        c.via("GND", tf, (x, rb - 1.3))
    # diode across the selector's outer pins
    t("5V_BUS", [(px[2], JPWR_Y), (px[2], DIO_Y + 0.89), (dx_ - 1.65, DIO_Y)], D.W_PWR)
    t(src, [(px[4], JPWR_Y), (px[4], DIO_Y + 0.89), (dx_ + 1.65, DIO_Y)], D.W_PWR)

    # -- silkscreen -----------------------------------------------------------
    for x, s_ in ((-3.81, "V"), (-1.27, "D-"), (1.27, "D+"), (3.81, "G")):
        c.label(tf, s_, x, -6.2, size=0.9)
    for x, s_ in zip(px, ("5V", "AUX", "BUS", "5V", "DIO")):
        c.label(tf, s_, x, JPWR_Y + 2.05, size=0.8)
    c.label(tf, "AUX " + ("HUB" if slot == D.HUB else slot), dx_ - 5.7, DIO_Y - 0.3, size=1.0)

    if switched:
        add_vbus_switch(c, slot, auxin, auxv)


SOT23 = ("Package_TO_SOT_SMD", "SOT-23")
JP_OPEN_FP = "SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm"


def add_vbus_switch(c, slot, auxin, auxv):
    """High-side switch between the selector (AUXIN) and the port (AUXV):
    GP3 high -> Q2 on -> Q1's gate pulled low -> 5 V on the port. GP3 low or
    floating (100k pull-down) -> off. Placed in the module frame of the slot;
    the autorouter wires it."""
    tf = Tf(*D.SLOTS[slot])
    s = slot + "_"
    gate, en = s + "SWG", D.pin_net(slot, D.VBUS_EN_PIN)
    P_ = D.SW_PARTS

    def at(k):
        dx, y, rot = P_[k]
        return D.SW_X + dx, y, rot

    x, y, r = at("Q1")
    q1 = c.place(SOT23[0], SOT23[1], "Q_%s_SW" % slot, "AO3401A", tf, x, y, rot=r)
    c.nets_by_number(q1, {"1": gate, "2": auxin, "3": auxv})
    x, y, r = at("Q2")
    q2 = c.place(SOT23[0], SOT23[1], "Q_%s_EN" % slot, "2N7002", tf, x, y, rot=r)
    c.nets_by_number(q2, {"1": en, "2": "GND", "3": gate})
    x, y, r = at("RG")
    rg = c.place("Resistor_SMD", R_FP, "R_%s_SWG" % slot, "10k", tf, x, y, rot=r)
    c.nets_by_number(rg, {"1": gate, "2": auxin})
    x, y, r = at("RPD")
    rpd = c.place("Resistor_SMD", R_FP, "R_%s_EN" % slot, "100k", tf, x, y, rot=r)
    c.nets_by_number(rpd, {"1": en, "2": "GND"})
    x, y, r = at("BYP")
    byp = c.place("Jumper", JP_OPEN_FP, "JP_%s_BYP" % slot, "open (bridge = always on)",
                  tf, x, y, rot=r)
    c.nets_by_number(byp, {"1": auxin, "2": auxv})
    c.label(tf, "BYP", x, y + 1.65, size=0.8)
    c.label(tf, "VBUS", D.SW_X, P_["Q1"][1] - 2.6, size=0.8)
    # Q1's drain to the port's VBUS, drawn by hand: it joins the strip's VBUS
    # track where that one turns towards the breakout header
    yd = P_["Q1"][1] - 0.9375
    xj, yj = D.STRIP_X + 3.81, 2.4 + 6.66      # strip point (-3.81, -6.66)
    c.track(auxv, tf, [(D.SW_X, yd), (xj + 2.135, yd), (xj, yj)], 0.4)
    # ground via for Q2's source and the pull-down, beside them
    gv = (D.SW_X + 2.2, (P_["Q2"][1] + P_["RPD"][1]) / 2 + 0.5)
    c.track("GND", tf, [(D.SW_X + 0.95, P_["Q2"][1] + 0.9375), gv], 0.3)
    c.track("GND", tf, [(D.SW_X + R_HALF, P_["RPD"][1]), gv], 0.3)
    c.via("GND", tf, gv)


def add_reset_block(c, slot):
    """Lets the hub reset target `slot`: link line +0 (hub side of the GP15
    jumper) -> RSTEN (open solder jumper) -> 2N7002 gate (100k pull-down);
    drain on the RUN pad, which takes a wire from the module's RESET button."""
    tf = Tf(*D.SLOTS[slot])
    s = slot + "_"
    link = D.far_net(slot, "GP15")            # e.g. H_GP0 for T1
    gate, run = s + "RSTG", s + "RUN"
    x = D.RST_BLOCK_X[slot]
    y, r = D.RST_PARTS["EN"]
    en = c.place("Jumper", JP_OPEN_FP, "JP_%s_RSTEN" % slot,
                 "open (bridge = hub can reset)", tf, x, y, rot=r)
    c.nets_by_number(en, {"1": link, "2": gate})
    c.label(tf, "RST", x, y - 1.7, size=0.8)
    y, r = D.RST_PARTS["Q"]
    q = c.place(SOT23[0], SOT23[1], "Q_%s_RST" % slot, "2N7002", tf, x, y, rot=r)
    c.nets_by_number(q, {"1": gate, "2": "GND", "3": run})
    y, r = D.RST_PARTS["R"]
    rr = c.place("Resistor_SMD", R_FP, "R_%s_RST" % slot, "100k", tf, x, y, rot=r)
    c.nets_by_number(rr, {"1": gate, "2": "GND"})
    # ground via shared by the transistor's source and the pull-down: this
    # corner can end up as a separate piece of the front pour
    yq, yr = D.RST_PARTS["Q"][0], D.RST_PARTS["R"][0]
    gv = (x + 0.95, (yq + 0.95 + yr) / 2 + 0.3)
    c.track("GND", tf, [(x + 0.95, yq + 0.9375), gv, (x + R_HALF, yr)], 0.3)
    c.via("GND", tf, gv)
    px, py = D.RUN_PAD
    pad = c.place("TestPoint", "TestPoint_THTPad_D1.5mm_Drill0.7mm",
                  "J_%s_RUN" % slot, "RUN wire", tf, px, py)
    c.nets_by_number(pad, {"1": run})
    c.label(tf, "RUN", px - 1.35, py, -1, 0, size=0.8)


def write_proto_footprint():
    """9 x 5 holes; pads G1.. (top row, GND), V1.. (bottom row, 3V3), the
    rest numbered 1.. and left without a net."""
    n_c, n_r, p = D.PROTO_COLS, D.PROTO_ROWS, D.PITCH
    L = ['(footprint "ProtoGrid_%dx%d"' % (n_c, n_r), '\t(version 20241229)',
         '\t(generator "carrier-gen")', '\t(layer "F.Cu")',
         '\t(descr "Prototyping holes, 2.54 mm grid, rails on the outer rows")',
         '\t(property "Reference" "REF**" (at 0 -2 0) (layer "F.Fab") '
         '(effects (font (size 1 1) (thickness 0.15))))',
         '\t(property "Value" "proto" (at 0 -3 0) (layer "F.Fab") '
         '(effects (font (size 1 1) (thickness 0.15))))',
         '\t(attr through_hole)']
    w, h = (n_c - 1) * p, (n_r - 1) * p
    m = 1.4
    for (x1, y1, x2, y2) in [(-m, -m, w + m, -m), (w + m, -m, w + m, h + m),
                             (w + m, h + m, -m, h + m), (-m, h + m, -m, -m)]:
        L.append('\t(fp_line (start %g %g) (end %g %g) (stroke (width 0.12) '
                 '(type solid)) (layer "F.SilkS"))' % (x1, y1, x2, y2))
        L.append('\t(fp_line (start %g %g) (end %g %g) (stroke (width 0.05) '
                 '(type solid)) (layer "F.CrtYd"))' % (x1, y1, x2, y2))
    k = 0
    for r in range(n_r):
        for col in range(n_c):
            if r == 0:
                num = "G%d" % (col + 1)
            elif r == n_r - 1:
                num = "V%d" % (col + 1)
            else:
                k += 1
                num = "%d" % k
            L.append('\t(pad "%s" thru_hole circle (at %g %g) (size 1.7 1.7) '
                     '(drill 1) (layers "*.Cu" "*.Mask"))' % (num, col * p, r * p))
    L.append(')')
    with open(os.path.join(LIB, "ProtoGrid_%dx%d.kicad_mod" % (n_c, n_r)), "w") as f:
        f.write("\n".join(L) + "\n")


def add_proto(c):
    n_c, n_r, p = D.PROTO_COLS, D.PROTO_ROWS, D.PITCH
    x0, y0 = D.PROTO_X0, D.PROTO_Y0
    fp = c.place("carrier", "ProtoGrid_%dx%d" % (n_c, n_r), "PROTO", "proto",
                 IDENT, x0, y0, libdir=LIB)
    mapping = {}
    for col in range(n_c):
        mapping["G%d" % (col + 1)] = "GND"
        mapping["V%d" % (col + 1)] = "H_3V3"
    c.nets_by_number(fp, mapping)
    # solid joints to the ground pours: a thermal spoke or two into a small
    # pocket of pour between tracks would be flagged as starved
    for pad in fp.Pads():
        if pad.GetNetname() == "GND":
            pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    # the rails, drawn straight along their rows, one segment per pair of
    # holes (the autorouter only sees a pad as connected at a segment end)
    yv = y0 + (n_r - 1) * p
    xs = [x0 + i * p for i in range(n_c)]
    c.track("GND", IDENT, [(x, y0) for x in xs], 0.5)
    c.track("H_3V3", IDENT, [(x, yv) for x in xs], 0.5)
    c.text("G", (xs[-1] + 2.0, y0), size=0.9, hj=-1)
    c.text("3V3", (xs[-1] + 2.0, yv), size=0.9, hj=-1)
    c.text("PROTO", (xs[-1] + 2.0, y0 + (n_r - 1) * p / 2), size=0.9, hj=-1)


# ----------------------------------------------------------------------------
# board-level parts
# ----------------------------------------------------------------------------
def add_outline(c):
    W, H, r = D.BOARD_W, D.BOARD_H, D.CORNER_R
    k = r * (1 - 0.70710678)
    E = pcbnew.Edge_Cuts
    c.line((r, 0), (W - r, 0), E, 0.1)
    c.line((W, r), (W, H - r), E, 0.1)
    c.line((W - r, H), (r, H), E, 0.1)
    c.line((0, H - r), (0, r), E, 0.1)
    c.arc((0, r), (k, k), (r, 0), E, 0.1)
    c.arc((W - r, 0), (W - k, k), (W, r), E, 0.1)
    c.arc((W, H - r), (W - k, H - k), (W - r, H), E, 0.1)
    c.arc((r, H), (k, H - k), (0, H - r), E, 0.1)


def add_central(c):
    for i, xy in enumerate(D.MOUNT_HOLES):
        c.place("MountingHole", "MountingHole_3.2mm_M3", "H%d" % (i + 1), "M3",
                IDENT, xy[0], xy[1])

    # bus header: GND, BUS0..3, 3V3 of the hub; optional pull-ups above it
    y, x0 = D.JBUS_Y, D.JBUS_X0
    names = ["GND", "BUS0", "BUS1", "BUS2", "BUS3", "H_3V3"]
    fp = c.place("Connector_PinHeader_2.54mm", "PinHeader_1x06_P2.54mm_Vertical",
                 "J_BUS", "bus 1x6", IDENT, x0, y, rot=90)
    c.nets_by_pos(fp, IDENT, [((x0 + i * D.PITCH, y), n) for i, n in enumerate(names)])
    ry = y - 3.5
    for i in range(4):
        x = x0 + (i + 1) * D.PITCH
        r = c.place("Resistor_SMD", R_FP, "R_BUS%d" % i, "2k2 (option)", IDENT,
                    x, ry, rot=90)
        c.nets_by_pos(r, IDENT, [((x, ry + R_HALF), "BUS%d" % i),
                                 ((x, ry - R_HALF), "H_3V3")])
        c.track("BUS%d" % i, IDENT, [(x, ry + R_HALF), (x, y)], D.W_STUB)
    c.track("H_3V3", IDENT, [(x0 + i * D.PITCH, ry - R_HALF) for i in range(1, 6)]
            + [(x0 + 5 * D.PITCH, y)], 0.3)
    for i, s_ in enumerate(["G", "B0", "B1", "B2", "B3", "3V3"]):
        c.text(s_, (x0 + i * D.PITCH, y + 2.15), size=0.9 if i < 5 else 0.8)
    c.text("BUS", (x0 - 2.6, y), size=1.0, angle=90)

    # external 5 V for the shared rail
    jx, jy = D.J5V_POS
    fp = c.place("TerminalBlock_Phoenix",
                 "TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
                 "J_5V", "5V_BUS in/out", IDENT, jx, jy, rot=90)
    c.nets_by_pos(fp, IDENT, [((jx, jy), "5V_BUS"), ((jx, jy - 5.08), "GND")])
    c.text("5V", (jx - 5.9, jy), size=1.0, hj=1)
    c.text("GND", (jx - 5.9, jy - 5.08), size=1.0, hj=1)


def add_5v_trunk(c):
    """Shared 5 V rail, drawn by hand on the back layer: a wide spine that
    runs under the top targets, down the right edge through the 5 V terminal
    and back along the bottom targets, with a tap to each slot's selector.
    Signals cross it on the front layer."""
    n, wt, wp = "5V_BUS", D.W_TRUNK, D.W_PWR
    pin = {s_: strip_tf(s_).pt(pwr_x(s_)[2], JPWR_Y) for s_ in D.SLOTS}
    yT, xR, yB = D.TRUNK_Y_TOP, D.TRUNK_X_RIGHT, D.TRUNK_Y_BOTTOM
    (x1, y1), (x2, y2), (x3, y3), (x4, y4) = pin["T1"], pin["T2"], pin["T3"], pin["T4"]
    xh, yh = pin["H"]
    jx, jy = D.J5V_POS
    cx, cy = D.C_BULK_POS
    t = lambda pts, w: c.track(n, IDENT, pts, w, B)
    # top: T1 - T2
    t([(x1, y1), (x1, yT)], wp)
    t([(x1, yT), (x2, yT)], wt)
    t([(x2, yT), (x2, y2)], wp)
    # right edge down to the terminal (vertex at the bulk capacitor's via)
    t([(x2, yT), (xR, yT + (xR - x2)), (xR, cy), (xR, jy - 0.8), (xR + 0.8, jy), (jx, jy)], wt)
    # terminal down to the bottom spine, then all the way left
    t([(jx, jy), (jx, yB - 0.8), (jx - 0.8, yB), (x3, yB), (xh + 2.6, yB), (x4, yB)], wt)
    t([(x3, yB), (x3, y3)], wp)
    t([(x4, yB), (x4, y4)], wp)
    # hub: around its selector header
    t([(xh, yh), (xh + 1.8, yh), (xh + 1.8, yB - 0.8), (xh + 2.6, yB)], wp)
    # bulk capacitor (optional part)
    fp = c.place("Capacitor_SMD", "C_0805_2012Metric_Pad1.18x1.45mm_HandSolder",
                 "C1", "10u (option)", IDENT, cx, cy, rot=0)
    px = 1.0375
    c.nets_by_pos(fp, IDENT, [((cx - px, cy), "GND"), ((cx + px, cy), n)])
    c.track(n, IDENT, [(cx + px, cy), (xR, cy)], wp)
    c.via(n, IDENT, (xR, cy))
    c.track("GND", IDENT, [(cx - px, cy), (cx - px - 1.4, cy)], 0.4)
    c.via("GND", IDENT, (cx - px - 1.4, cy))


def add_legend(c):
    x, y = 29.0, 39.0
    lines = [
        ("RP2040 MULTI-USB EMULATOR", 1.3),
        ("carrier v1.2  2026-11", 1.0),
        ("", 1.0),
        ("LINK Tn: HUB 4n-4..4n-1", 1.0),
        (" HUB +0/+1/+2/+3", 1.0),
        (" = Tn 15/13/14/12", 1.0),
        ("BUS0..3: T 8..11, HUB 26..29", 1.0),
        ("AUX USB: T 0/1 (PU 2, VBUS 3)", 1.0),
        ("         HUB 28/29 (PU 27)", 1.0),
        ("FREE on T: 4-7, 26-29", 1.0),
        ("RUN pad: wire to RESET btn", 1.0),
        ("RST bridged: HUB +0 resets Tn", 1.0),
    ]
    for s_, size in lines:
        if s_:
            c.text(s_, (x, y), size=size, hj=-1)
        y += 1.75
    # parts of an auxiliary USB port (the row of five is symmetrical)
    y += 0.6
    for s_ in ["AUX USB parts, V to G side:",
               "5k1 22R 1k5 22R 5k1 (0603)",
               "diode B5819W, C1 10uF",
               "VBUS SW: AO3401A 2N7002 10k 100k"]:
        c.text(s_, (x, y), size=0.9, hj=-1)
        y += 1.6
    # where JLCPCB may print its order number
    c.text("JLCJLCJLCJLC", (52.0 + D.DX / 2, 71.8), size=1.0, layer=pcbnew.B_SilkS, hj=-1)
    # back side: power selector help and a warning (mirrored text grows
    # towards -x; kept clear of every through-hole pad)
    bx, by = 52.0 + D.DX / 2, 35.5
    for s_ in ["POWER SELECT (each slot)",
               "5V  AUX  BUS  5V  DIO",
               "AUX+5V : aux port fed by",
               "         the module",
               "AUX+BUS: aux port fed by",
               "         the 5V bus",
               "5V+DIO : module feeds the",
               "         5V bus (diode)",
               "BUS+5V : module tied to",
               "         5V bus, NO diode",
               "T1-T4: aux 5V on when GP3=1",
               "  (BYP bridged: always on)",
               "",
               "Module 5V pin = USB VBUS!",
               "Never tie two USB hosts",
               "together without diode.",
               "",
               "JP: bridged. Cut + 0603",
               "to add a series resistor."]:
        if s_:
            c.text(s_, (bx, by), size=1.0, layer=pcbnew.B_SilkS, hj=-1)
        by += 1.75


# ----------------------------------------------------------------------------
# stages
# ----------------------------------------------------------------------------
def new_board(path):
    b = pcbnew.NewBoard(path)
    bds = b.GetDesignSettings()
    bds.m_MinClearance = FromMM(0.15)
    bds.m_TrackMinWidth = FromMM(D.W_MIN)
    bds.m_ViasMinSize = FromMM(0.5)
    bds.m_ViasMinAnnularWidth = FromMM(0.13)
    bds.m_MinThroughDrill = FromMM(0.3)
    bds.m_HoleClearance = FromMM(0.25)
    bds.m_HoleToHoleMin = FromMM(0.5)
    bds.m_CopperEdgeClearance = FromMM(0.3)
    bds.m_MinSilkTextHeight = FromMM(0.8)
    bds.m_MinSilkTextThickness = FromMM(0.12)
    ns = bds.m_NetSettings
    d = ns.GetDefaultNetclass()
    d.SetClearance(FromMM(D.CLEARANCE))
    d.SetTrackWidth(FromMM(D.W_SIG))
    d.SetViaDiameter(FromMM(D.VIA_D))
    d.SetViaDrill(FromMM(D.VIA_DRILL))
    # (autorouted power: 0.4 mm with the standard via, so the shared 5 V rail
    # can still weave through the signal bundles of a 2-layer board)
    for name, w in (("Power", D.W_PWR_AUTO), ("GND", D.W_PWR_AUTO)):
        nc = pcbnew.NETCLASS(name)
        nc.SetClearance(FromMM(D.CLEARANCE))
        nc.SetTrackWidth(FromMM(w))
        nc.SetViaDiameter(FromMM(D.VIA_D))
        nc.SetViaDrill(FromMM(D.VIA_DRILL))
        ns.SetNetclass(name, nc)
    for pat in ("*_5V", "5V_BUS", "*_AUXV", "*_AUXIN", "*_SRC", "*_3V3"):
        ns.SetNetclassPatternAssignment(pat, "Power")
    ns.SetNetclassPatternAssignment("GND", "GND")
    return b


def populate(c):
    add_outline(c)
    for slot in D.SLOTS:
        add_slot(c, slot)
        add_strip(c, slot)
    for slot in D.TARGETS:
        add_reset_block(c, slot)
    add_central(c)
    add_proto(c)
    add_5v_trunk(c)
    add_legend(c)


def stage_gen():
    os.makedirs(BUILD, exist_ok=True)
    write_slot_footprint()
    write_proto_footprint()
    b = new_board(UNROUTED)
    c = Ctx(b)
    populate(c)
    pcbnew.SaveBoard(UNROUTED, b)
    with open(PRE, "w") as f:
        json.dump(c.pre, f)
    print("nets: %d, footprints: %d, pre-routed items: %d" % (
        b.GetNetCount() - 1, len(b.GetFootprints()), len(c.pre)))


def stage_dsn():
    """Export the DSN, then rewrite its wiring section.

    KiCad chains contiguous segments into long paths; Freerouting only sees a
    pad as connected when a path *ends* on it, so a pad in the middle of a
    chained path would be reported unrouted. Every pre-routed segment is
    therefore written as its own two-point fixed wire.
    """
    b = pcbnew.LoadBoard(UNROUTED)
    if not pcbnew.ExportSpecctraDSN(b, DSN):
        raise SystemExit("DSN export failed")
    txt = open(DSN).read()
    # Ground is poured, not routed: empty its pin list so the autorouter has
    # nothing to do for it (and its optimiser sees a fully routed board).
    txt, n = re.subn(r"\(net GND\s*\(pins[^)]*\)", "(net GND (pins)", txt)
    if n != 1:
        raise SystemExit("GND net not found in DSN")
    i = txt.rindex("\n  (wiring")
    um = lambda xy: "%.4f %.4f" % ((OX + xy[0]) * 1000, -(OY + xy[1]) * 1000)
    out = ["  (wiring"]
    for item in json.load(open(PRE)):
        if item[0] == "t":
            _, net, a, bb, w, layer = item
            out.append('    (wire (path %s %g  %s  %s)(net "%s")(type fix))' % (
                "F.Cu" if layer == F else "B.Cu", w * 1000, um(a), um(bb), net))
        else:
            _, net, xy = item
            out.append('    (via "Via[0-1]_%d:%d_um"  %s (net "%s")(type fix))' % (
                D.VIA_D * 1000, D.VIA_DRILL * 1000, um(xy), net))
    out.append("  )\n)\n")
    open(DSN, "w").write(txt[:i] + "\n" + "\n".join(out))
    print("wrote", DSN)


def add_zones(c):
    gnd = c.net("GND")
    m = 0.4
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
    """True when point p lies on segment a-e (mm)."""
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
    """Drop copper that leads nowhere (autorouter fan-out leftovers, unused
    helper vias): a via that connects on one layer only, a track with a free
    end. Ground is left alone, the pours take care of it."""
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
    """-> (ok(p), add(p)): whether a ground via fits at p (inside both pours,
    `gap` away from all other copper), and recording one placed there."""
    zones = {z.GetLayer(): z for z in b.Zones()}
    r = D.VIA_D / 2
    tracks, others = [], []           # (a, e, half width) / (xy, radius)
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
            m = r + gap + (0.6 if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH else 0.0)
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


def stitch_islands(c, gap=0.3, step=0.5):
    """After a first fill: every piece of either pour that holds no ground via
    gets one, if a spot exists where both pours are solid. Returns the count."""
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


def stitch(c, step=4.0, gap=0.4):
    """Ground vias on a grid, wherever both pours are solid, to tie the two
    layers together. A candidate must keep `gap` to all copper of other nets
    (checked geometrically) and sit inside the fill of both pours."""
    b = c.b
    zones = {z.GetLayer(): z for z in b.Zones()}
    r = D.VIA_D / 2
    tracks, others = [], []           # (a, e, half width) / (xy, radius)
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            others.append((unP(t.GetPosition()), ToMM(t.GetWidth(F)) / 2))
        elif t.GetNetname() != "GND":
            tracks.append((unP(t.GetStart()), unP(t.GetEnd()), ToMM(t.GetWidth()) / 2))
    boxes = []                         # every pad and hole, any net
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            bb = pad.GetBoundingBox()
            x0, y0 = unP(VECTOR2I(bb.GetLeft(), bb.GetTop()))
            x1, y1 = unP(VECTOR2I(bb.GetRight(), bb.GetBottom()))
            m = r + gap + (0.6 if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH else 0.0)
            boxes.append((x0 - m, y0 - m, x1 + m, y1 + m))
    n = 0
    y = 2.0
    while y <= D.BOARD_H - 2.0:
        x = 2.0
        while x <= D.BOARD_W - 2.0:
            p = (x, y)
            ok = (all(zones[L].HitTestFilledArea(L, P(p), 0) for L in (F, B))
                  and not any(bx0 <= x <= bx1 and by0 <= y <= by1
                              for (bx0, by0, bx1, by1) in boxes)
                  and all(_seg_dist(p, a, e) >= r + hw + gap for (a, e, hw) in tracks)
                  and all(_d2(p, q) ** 0.5 >= r + qr + gap for (q, qr) in others))
            if ok:
                c._via("GND", p)
                others.append((p, r))
                n += 1
            x += step
        y += step
    return n


def stage_finish():
    # 1. read the autorouter's result from a scratch copy of the board
    scratch = pcbnew.LoadBoard(UNROUTED)
    if not pcbnew.ImportSpecctraSES(scratch, SES):
        raise SystemExit("SES import failed")
    pre = [tuple(i) for i in json.load(open(PRE))]
    segs = [i for i in pre if i[0] == "t"]
    vias = [i for i in pre if i[0] == "v"]
    routed, repeats = [], 0
    for t in scratch.GetTracks():
        net = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            xy = unP(t.GetPosition())
            if any(_d2(xy, v[2]) < 1e-6 for v in vias):
                repeats += 1
                continue
            routed.append(("v", net, xy, ToMM(t.GetWidth(F)), ToMM(t.GetDrill())))
        else:
            a, e, layer = unP(t.GetStart()), unP(t.GetEnd()), t.GetLayer()
            # the session repeats our fixed copper (merged or split): skip it
            if any(s_[1] == net and s_[5] == layer and _on_segment(a, s_[2], s_[3])
                   and _on_segment(e, s_[2], s_[3]) for s_ in segs):
                repeats += 1
                continue
            # (the autorouter necks a few tracks down in tight spots; keep its
            # width, floored at the board's minimum)
            routed.append(("t", net, a, e, max(ToMM(t.GetWidth()), D.W_MIN), layer))

    # 2. rebuild the board from the design, then lay down all copper
    b = new_board(PCB)
    c = Ctx(b)
    c.defer = True
    populate(c)
    if [tuple(_norm(i)) for i in c.pre] != [tuple(_norm(i)) for i in pre]:
        raise SystemExit("design changed since 'gen': run gen, dsn and the router again")
    items = prune(b, pre + routed)
    for it in items:
        if it[0] == "t":
            c._track(it[1], it[2], it[3], it[4], it[5])
        elif len(it) > 3:
            c._via(it[1], it[2], it[3], it[4])
        else:
            c._via(it[1], it[2])
    for t in b.GetTracks():
        t.SetLocked(False)
    print("copper: %d hand-written + %d autorouted items, %d pruned as dead ends" % (
        len(pre), len(routed), len(pre) + len(routed) - len(items)))
    pcbnew.SaveBoard(os.path.join(BUILD, "routed_nozone.kicad_pcb"), b)
    pcbnew.SaveBoard(PCB, b)

    # 3. ground pours on both layers, stitched together. Done on the board
    # reloaded from disk: a board built in memory fills over its unplated holes.
    b = pcbnew.LoadBoard(PCB)
    c = Ctx(b)
    add_zones(c)
    n = stitch(c)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    # pieces of pour that the grid missed (pockets between tracks)
    n_isl = stitch_islands(c)
    if n_isl:
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        print("vias for isolated pour pieces:", n_isl)
    print("ground stitching vias:", n)
    pcbnew.SaveBoard(PCB, b)

    # DRC noise that is not about this board: footprints come from the stock
    # libraries by script (no library table), and the stock USB-C footprint
    # draws its silkscreen up to the board edge.
    pro = PCB.replace(".kicad_pcb", ".kicad_pro")
    j = json.load(open(pro))
    sev = j["board"]["design_settings"].setdefault("rule_severities", {})
    sev.update({"lib_footprint_issues": "ignore", "lib_footprint_mismatch": "ignore",
                "silk_edge_clearance": "ignore"})
    json.dump(j, open(pro, "w"), indent=2)
    print("wrote", PCB)


def _norm(item):
    """JSON round-trip form of a recorded copper item (for comparison)."""
    return json.loads(json.dumps(item))


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "gen"
    {"gen": stage_gen, "dsn": stage_dsn, "finish": stage_finish}[stage]()
