#!/usr/bin/env python3
"""Generate OmniStick KiCad 9 files:
  - hardware/omnistick/omnistick.kicad_pro
  - hardware/omnistick/omnistick.kicad_pcb          (25.0 x 100.0 mm single stick)
  - hardware/omnistick/omnistick-panel-4up.kicad_pcb (100.0 x 100.0 mm 4-up V-cut panel)

Zero external dependencies (pure Python 3).
"""
import heapq
import json
import math
import os
import uuid

import design as D

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# Routing & DFM parameters (mm)
GRID = 0.127           # 5 mil grid (exact 1/20 of 2.54 mm)
NX = int(round(D.STICK_W / GRID)) + 1   # 198
NY = int(round(D.STICK_H / GRID)) + 1   # 788

W_SIGNAL = 0.20
W_POWER = 0.26
VIA_DIA = 0.50
VIA_DRILL = 0.30
CLEARANCE = 0.17       # > 0.15 mm DRC target (JLCPCB min 0.10-0.15 mm)
EDGE_MARGIN = 0.45     # > 0.40 mm V-cut rule

POWER_NETS = {
    "5V_A", "5V_B", "5V_BUS_A", "5V_BUS_B",
    "DIO_A", "DIO_B", "3V3_A", "3V3_B", "GND_A", "GND_B",
}


def uid():
    return str(uuid.uuid4())


def gx_of(x):
    return max(0, min(NX - 1, int(round(x / GRID))))


def gy_of(y):
    return max(0, min(NY - 1, int(round(y / GRID))))


def xy_of(gx, gy):
    return (round(gx * GRID, 4), round(gy * GRID, 4))


# --------------------------------------------------------------------------
# Component & Pad Extraction
# --------------------------------------------------------------------------
class Pad:
    __slots__ = ("ref", "num", "net", "x", "y", "w", "h", "drill", "layers", "shape", "domain")

    def __init__(self, ref, num, net, x, y, w, h, drill, layers, shape="circle"):
        self.ref = ref
        self.num = num
        self.net = net
        self.x = round(x, 4)
        self.y = round(y, 4)
        self.w = w
        self.h = h
        self.drill = drill
        self.layers = layers  # ("F.Cu", "B.Cu") or ("F.Cu",) or ("B.Cu",)
        self.shape = shape
        self.domain = D.domain_of_net(net) if net else None

    @property
    def r(self):
        return max(self.w, self.h) / 2.0


def build_board_model():
    """Return (footprints, pads, silk_texts, silk_lines) in stick coordinates."""
    footprints = []
    all_pads = []

    def add_fp(ref, val, x, y, rot, layer, pads, graphics=None, texts=None):
        fp = {
            "ref": ref, "val": val, "x": round(x, 4), "y": round(y, 4),
            "rot": rot, "layer": layer, "pads": pads,
            "graphics": graphics or [], "texts": texts or [],
        }
        footprints.append(fp)
        all_pads.extend(pads)

    # 1. RP2040-Zero Modules A and B (with mirror breakout holes)
    for slot in ("A", "B"):
        ox, oy, rot = D.SLOTS[slot]
        pads = []
        raw_pads = D.module_pin_pads(slot)
        for name, pnum, bx, by, is_m in raw_pads:
            net = D.slot_net(slot, name)
            shape = "rect" if (name == "5V" and not is_m) else "circle"
            pads.append(Pad(f"MOD_{slot}", pnum, net, bx, by, 1.60, 1.60, 0.95, ("F.Cu", "B.Cu"), shape))
        # Module outline & USB marker in module-local coords -> board coords
        lines = [
            (0, 0, D.MOD_W, 0), (D.MOD_W, 0, D.MOD_W, D.MOD_H),
            (D.MOD_W, D.MOD_H, 0, D.MOD_H), (0, D.MOD_H, 0, 0),
            (4.5, 0, 4.5, 6.3), (13.5, 0, 13.5, 6.3), (4.5, 6.3, 13.5, 6.3),
        ]
        gr = []
        for x1, y1, x2, y2 in lines:
            p1 = D.tf_pt(ox, oy, rot, x1, y1)
            p2 = D.tf_pt(ox, oy, rot, x2, y2)
            gr.append(("line", p1[0], p1[1], p2[0], p2[1], "F.SilkS", 0.15))
        tx_pos = D.tf_pt(ox, oy, rot, 9.0, 11.5)
        usb_pos = D.tf_pt(ox, oy, rot, 9.0, 3.3)
        texts = [
            (f"RP2040 {slot}", tx_pos[0], tx_pos[1], rot, "F.SilkS", 1.1, 0.18),
            ("USB", usb_pos[0], usb_pos[1], rot, "F.SilkS", 0.9, 0.15),
        ]
        # Back-silkscreen pin labels inward of the mirror pins for readability
        for name, pnum, bx, by, is_m in raw_pads:
            if not is_m:
                continue
            lbl = name.replace("GP", "")
            # Place label on B.SilkS or F.SilkS? Inside module columns on B.SilkS is huge & legible!
            lx_off = 0.0
            ly_off = 0.0
            if name in D.LEFT_PINS:
                lx_off = 3.8 if slot == "A" else -3.8
            elif name in D.RIGHT_PINS:
                lx_off = -3.8 if slot == "A" else 3.8
            elif name in D.BOTTOM_PINS:
                ly_off = -3.8 if slot == "A" else 3.8
            # Put short pin number/name on B.SilkS near the main pin (mirrored text on B.SilkS)
            texts.append((lbl, bx + lx_off, by + ly_off, 0, "B.SilkS", 0.85, 0.14))
        add_fp(f"MOD_{slot}", "RP2040-Zero", ox, oy, rot, "F.Cu", pads, gr, texts)

    # 2. 1x7 Inter-Stick Edge Headers (J_LA, J_RA, J_LB, J_RB)
    for ref, h in D.EDGE_HEADERS.items():
        pads = []
        texts = []
        x = h["x"]
        for i, net in enumerate(h["nets"]):
            y = h["y0"] + i * D.PITCH
            shape = "rect" if i == 0 else "oval"
            pads.append(Pad(ref, str(i + 1), net, x, y, 1.55, 1.75, 0.95, ("F.Cu", "B.Cu"), shape))
            tx = x + 1.55 if x < 12.5 else x - 1.55
            texts.append((h["labels"][i], tx, y, 0, "F.SilkS", 0.72, 0.12))
            texts.append((h["labels"][i], tx, y, 0, "B.SilkS", 0.72, 0.12))
        y_top = h["y0"] - 1.27
        y_bot = h["y0"] + 6 * D.PITCH + 1.27
        gr = [
            ("line", x - 0.9, y_top, x + 0.9, y_top, "F.SilkS", 0.12),
            ("line", x + 0.9, y_top, x + 0.9, y_bot, "F.SilkS", 0.12),
            ("line", x + 0.9, y_bot, x - 0.9, y_bot, "F.SilkS", 0.12),
            ("line", x - 0.9, y_bot, x - 0.9, y_top, "F.SilkS", 0.12),
        ]
        add_fp(ref, "Conn_1x07", x, h["y0"] + 3 * D.PITCH, 0, "F.Cu", pads, gr, texts)

    # 3. PC817 DIP-4 Optocouplers (U1, U3, U4, U2)
    for u in D.OPTOS:
        cx, cy, rot = u["x"], u["y"], u["rot"]
        # Rot 0: 1=(cx-1.27, cy-3.81), 2=(cx+1.27, cy-3.81), 3=(cx+1.27, cy+3.81), 4=(cx-1.27, cy+3.81)
        rel = {
            "1": (-1.27, -3.81), "2": (1.27, -3.81),
            "3": (1.27, 3.81),   "4": (-1.27, 3.81),
        }
        pads = []
        for pnum, (dx, dy) in rel.items():
            px, py = (cx + dx, cy + dy) if rot == 0 else (cx - dx, cy - dy)
            shape = "rect" if pnum == "1" else "circle"
            pads.append(Pad(u["ref"], pnum, u["pins"][pnum], px, py, 1.50, 1.50, 0.85, ("F.Cu", "B.Cu"), shape))
        gr = [
            ("line", cx - 2.25, cy - 3.0, cx + 2.25, cy - 3.0, "F.SilkS", 0.12),
            ("line", cx + 2.25, cy - 3.0, cx + 2.25, cy + 3.0, "F.SilkS", 0.12),
            ("line", cx + 2.25, cy + 3.0, cx - 2.25, cy + 3.0, "F.SilkS", 0.12),
            ("line", cx - 2.25, cy + 3.0, cx - 2.25, cy - 3.0, "F.SilkS", 0.12),
        ]
        texts = [
            (u["ref"], cx, cy - 0.7, 0, "F.SilkS", 0.85, 0.14),
            ("PC817", cx, cy + 0.8, 0, "F.SilkS", 0.65, 0.12),
        ]
        add_fp(u["ref"], u["val"], cx, cy, rot, "F.Cu", pads, gr, texts)

    # 4. Direct-Mode 1206 Series Resistors on B.Cu (inside U1..U4 span)
    for r in D.HS_RESISTORS:
        cx, cy = r["x"], r["y"]
        pads = [
            Pad(r["ref"], "1", r["p1"], cx, cy - 1.65, 1.50, 1.40, 0.0, ("B.Cu",), "rect"),
            Pad(r["ref"], "2", r["p2"], cx, cy + 1.65, 1.50, 1.40, 0.0, ("B.Cu",), "rect"),
        ]
        gr = [
            ("line", cx - 0.85, cy - 2.5, cx + 0.85, cy - 2.5, "B.SilkS", 0.12),
            ("line", cx + 0.85, cy - 2.5, cx + 0.85, cy + 2.5, "B.SilkS", 0.12),
            ("line", cx + 0.85, cy + 2.5, cx - 0.85, cy + 2.5, "B.SilkS", 0.12),
            ("line", cx - 0.85, cy + 2.5, cx - 0.85, cy - 2.5, "B.SilkS", 0.12),
        ]
        texts = [(r["ref"], cx, cy, 0, "B.SilkS", 0.7, 0.12)]
        add_fp(r["ref"], r["val"], cx, cy, 90, "B.Cu", pads, gr, texts)

    # 5. Moat Jumpers (JP_5V, JP_GND)
    for j in D.MOAT_JUMPERS:
        x, y0 = j["x"], j["y0"]
        pads = [
            Pad(j["ref"], "1", j["p1"], x, y0, 1.55, 1.55, 0.95, ("F.Cu", "B.Cu"), "rect"),
            Pad(j["ref"], "2", j["p2"], x, y0 + D.PITCH, 1.55, 1.55, 0.95, ("F.Cu", "B.Cu"), "circle"),
        ]
        gr = [
            ("line", x - 1.1, y0 - 1.1, x + 1.1, y0 - 1.1, "F.SilkS", 0.12),
            ("line", x + 1.1, y0 - 1.1, x + 1.1, y0 + D.PITCH + 1.1, "F.SilkS", 0.12),
            ("line", x + 1.1, y0 + D.PITCH + 1.1, x - 1.1, y0 + D.PITCH + 1.1, "F.SilkS", 0.12),
            ("line", x - 1.1, y0 + D.PITCH + 1.1, x - 1.1, y0 - 1.1, "F.SilkS", 0.12),
        ]
        tx_y = y0 - 1.9
        texts = [(j["ref"], x + (0.6 if x < 5 else -0.6), tx_y, 0, "F.SilkS", 0.72, 0.12)]
        add_fp(j["ref"], j["val"], x, y0 + D.PITCH / 2, 0, "F.Cu", pads, gr, texts)

    # 6. Power Selectors (PWR_A, PWR_B)
    for p in D.PWR_HEADERS:
        pads = []
        for i, net in enumerate(p["nets"]):
            px = p["x0"] + i * p["dx"]
            py = p["y"] + i * p["dy"]
            pads.append(Pad(p["ref"], str(i + 1), net, px, py, 1.50, 1.50, 0.90, ("F.Cu", "B.Cu"), "rect" if i == 0 else "circle"))
        cx = p["x0"] + p["dx"]
        texts = [(p["ref"], cx, p["y"] + (1.5 if p["domain"] == "A" else -1.5), 0, "F.SilkS", 0.7, 0.12)]
        add_fp(p["ref"], p["val"], cx, p["y"], 0, "F.Cu", pads, [], texts)

    # 7. Schottky Diodes (D1, D2)
    for d in D.DIODES:
        pads = [
            Pad(d["ref"], "1", d["a"], d["x1"], d["y1"], 1.50, 1.50, 0.90, ("F.Cu", "B.Cu"), "circle"),
            Pad(d["ref"], "2", d["k"], d["x2"], d["y2"], 1.50, 1.50, 0.90, ("F.Cu", "B.Cu"), "rect"),
        ]
        cx = (d["x1"] + d["x2"]) / 2
        cy = (d["y1"] + d["y2"]) / 2
        texts = [(f"{d['ref']}>K", cx, cy + (1.5 if d["domain"] == "A" else -1.5), 0, "F.SilkS", 0.68, 0.12)]
        add_fp(d["ref"], d["val"], cx, cy, 0, "F.Cu", pads, [], texts)

    # 8. Utility Pads (RUN_A, 3V3_A, RUN_B, 3V3_B)
    for u in D.UTIL_PADS:
        pads = [Pad(u["ref"], "1", u["net"], u["x"], u["y"], 1.55, 1.55, 0.95, ("F.Cu", "B.Cu"), "rect")]
        texts = [(u["val"], u["x"], u["y"] + (1.5 if u["domain"] == "A" else -1.5), 0, "F.SilkS", 0.68, 0.12)]
        add_fp(u["ref"], u["val"], u["x"], u["y"], 0, "F.Cu", pads, [], texts)

    # 9. Prototyping Grids (PROTO_A, PROTO_B) - uncommitted 5x3 2.54 mm holes
    for ref, ys in (("PROTO_A", D.PROTO_A_YS), ("PROTO_B", D.PROTO_B_YS)):
        pads = []
        idx = 1
        for y in ys:
            for x in D.PROTO_XS:
                pads.append(Pad(ref, str(idx), "", x, y, 1.45, 1.45, 0.85, ("F.Cu", "B.Cu"), "circle"))
                idx += 1
        texts = [(ref, 12.50, ys[0] - 1.4, 0, "F.SilkS", 0.68, 0.12)]
        add_fp(ref, "Proto_5x3", 12.50, ys[1], 0, "F.Cu", pads, [], texts)

    # 10. 1206 Support Passives on F.Cu
    for zone, lst in (("A", D.PASSIVES_A), ("B", D.PASSIVES_B)):
        for c in lst:
            cx, cy = c["x"], c["y"]
            if c.get("horiz"):
                dx = -1.65 if zone == "A" else 1.65
                pads = [
                    Pad(c["ref"], "1", c["p1"], cx + dx, cy, 1.45, 1.12, 0.0, ("F.Cu",), "rect"),
                    Pad(c["ref"], "2", c["p2"], cx - dx, cy, 1.45, 1.12, 0.0, ("F.Cu",), "rect"),
                ]
                gr = [
                    ("line", cx - 2.45, cy - 0.8, cx + 2.45, cy - 0.8, "F.SilkS", 0.10),
                    ("line", cx + 2.45, cy - 0.8, cx + 2.45, cy + 0.8, "F.SilkS", 0.10),
                    ("line", cx + 2.45, cy + 0.8, cx - 2.45, cy + 0.8, "F.SilkS", 0.10),
                    ("line", cx - 2.45, cy + 0.8, cx - 2.45, cy - 0.8, "F.SilkS", 0.10),
                ]
                texts = [(c["ref"], cx, cy, 0, "F.SilkS", 0.60, 0.10)]
                rot_fp = 0 if zone == "A" else 180
            else:
                dy1 = -1.65 if zone == "A" else 1.65
                dy2 = 1.65 if zone == "A" else -1.65
                pads = [
                    Pad(c["ref"], "1", c["p1"], cx, cy + dy1, 1.12, 1.45, 0.0, ("F.Cu",), "rect"),
                    Pad(c["ref"], "2", c["p2"], cx, cy + dy2, 1.12, 1.45, 0.0, ("F.Cu",), "rect"),
                ]
                gr = [
                    ("line", cx - 0.8, cy - 2.45, cx + 0.8, cy - 2.45, "F.SilkS", 0.10),
                    ("line", cx + 0.8, cy - 2.45, cx + 0.8, cy + 2.45, "F.SilkS", 0.10),
                    ("line", cx + 0.8, cy + 2.45, cx - 0.8, cy + 2.45, "F.SilkS", 0.10),
                    ("line", cx - 0.8, cy + 2.45, cx - 0.8, cy - 2.45, "F.SilkS", 0.10),
                ]
                texts = [(c["ref"], cx, cy, 90, "F.SilkS", 0.60, 0.10)]
                rot_fp = 90 if zone == "A" else 270
            add_fp(c["ref"], c["val"], cx, cy, rot_fp, "F.Cu", pads, gr, texts)

    return footprints, all_pads


# --------------------------------------------------------------------------
# Deterministic 2-Layer A* Grid Router
# --------------------------------------------------------------------------
class Router:
    def __init__(self, pads):
        self.pads = pads
        # Occupied cells per layer: 0=F.Cu, 1=B.Cu -> set or dict of net_name
        # Using flat bytearrays / dict is very fast: store net_id (int) per cell
        self.net_to_id = {"": 0}
        self.id_to_net = [""]
        for p in pads:
            if p.net and p.net not in self.net_to_id:
                self.net_to_id[p.net] = len(self.id_to_net)
                self.id_to_net.append(p.net)

        self.size = NX * NY
        # owner[layer][idx] = net_id owning routed copper, 0 if free
        self.owner = [bytearray(self.size), bytearray(self.size)]
        # pad_owner[layer][idx] = net_id if inside a pad, -1 if unnetted pad, 0 if free
        self.pad_owner = [[0] * self.size, [0] * self.size]
        # min_clear_pad[layer][idx]: pre-blocked halo -> store net_id if ONLY that net may enter, -1 if globally blocked
        # Better: precompute pad grid mask on the fly or store bitmask/owner!
        # Let's keep a list of (px, py, r_eff, net_id, layer_mask) or rasterize pad keepouts!
        # Actually rasterizing each pad's keepout into pad_block[layer][idx]:
        # 0 = open, >0 = ONLY allowed for that net_id, -1 = blocked for ALL nets (edge/proto/multi-pad overlap)!
        self.pad_block = [[0] * self.size, [0] * self.size]
        self._init_static_keepouts()

        self.tracks = []  # (net, x1, y1, x2, y2, width, layer_name)
        self.vias = []    # (net, x, y, dia, drill)

    def _idx(self, gx, gy):
        return gy * NX + gx

    def _init_static_keepouts(self):
        # 1. Board edge keepout
        min_gx = int(math.ceil(EDGE_MARGIN / GRID))
        max_gx = int(math.floor((D.STICK_W - EDGE_MARGIN) / GRID))
        min_gy = int(math.ceil(EDGE_MARGIN / GRID))
        max_gy = int(math.floor((D.STICK_H - EDGE_MARGIN) / GRID))
        for gy in range(NY):
            for gx in range(NX):
                if gx < min_gx or gx > max_gx or gy < min_gy or gy > max_gy:
                    idx = gy * NX + gx
                    self.pad_block[0][idx] = -1
                    self.pad_block[1][idx] = -1

        # 2. Pad keepouts: power half-width = 0.13 mm + 0.16 mm clearance = 0.29 mm
        halo_pad = W_POWER / 2.0 + 0.16  # 0.29 mm around pad edge
        for p in self.pads:
            nid = self.net_to_id.get(p.net, -1) if p.net else -1
            rx = p.w / 2.0 + halo_pad
            ry = p.h / 2.0 + halo_pad
            gx0 = max(0, int(math.floor((p.x - rx) / GRID)))
            gx1 = min(NX - 1, int(math.ceil((p.x + rx) / GRID)))
            gy0 = max(0, int(math.floor((p.y - ry) / GRID)))
            gy1 = min(NY - 1, int(math.ceil((p.y + ry) / GRID)))
            lmask = []
            if "F.Cu" in p.layers:
                lmask.append(0)
            if "B.Cu" in p.layers:
                lmask.append(1)
            for gy in range(gy0, gy1 + 1):
                y = gy * GRID
                for gx in range(gx0, gx1 + 1):
                    x = gx * GRID
                    # Exact box/circle distance check
                    if p.shape == "circle":
                        inside = (x - p.x) ** 2 + (y - p.y) ** 2 <= (p.w / 2.0 + halo_pad) ** 2
                    else:
                        dx = max(0.0, abs(x - p.x) - p.w / 2.0)
                        dy = max(0.0, abs(y - p.y) - p.h / 2.0)
                        inside = (dx * dx + dy * dy) <= halo_pad * halo_pad
                    if inside:
                        idx = gy * NX + gx
                        for lyr in lmask:
                            cur = self.pad_block[lyr][idx]
                            if cur == 0:
                                self.pad_block[lyr][idx] = nid
                            elif cur != nid:
                                self.pad_block[lyr][idx] = -1

    def _allowed(self, gx, gy, lyr, nid, domain, allow_moat_y=None):
        idx = gy * NX + gx
        pb = self.pad_block[lyr][idx]
        if pb != 0 and pb != nid:
            return False
        ow = self.owner[lyr][idx]
        if ow != 0 and ow != nid:
            return False
        # Strict galvanic moat enforcement!
        y = gy * GRID
        if domain == "A":
            limit = allow_moat_y if allow_moat_y is not None else D.MOAT_Y0
            if y > limit:
                return False
        elif domain == "B":
            limit = allow_moat_y if allow_moat_y is not None else D.MOAT_Y1
            if y < limit:
                return False
        return True

    def _mark_trace_cell(self, gx, gy, lyr, nid, width):
        # Block halo around routed copper for OTHER nets
        # Store owner in exact trace footprint + halo = width/2 + CLEARANCE + W_SIGNAL/2
        # For clearance safety between two tracks, each track claims (width/2 + CLEARANCE/2 + 0.04)
        # Better: mark owner on all cells within (width/2 + CLEARANCE + 0.14) so ANY future track
        # center outside this halo is >= (width/2 + future_half + CLEARANCE) away!
        r = width / 2.0 + CLEARANCE + (0.18 if width > 0.25 else 0.10)
        rg = int(math.ceil(r / GRID))
        r2 = r * r
        for dy in range(-rg, rg + 1):
            ny = gy + dy
            if ny < 0 or ny >= NY:
                continue
            for dx in range(-rg, rg + 1):
                nx = gx + dx
                if nx < 0 or nx >= NX:
                    continue
                if (dx * GRID) ** 2 + (dy * GRID) ** 2 <= r2:
                    idx = ny * NX + nx
                    if self.owner[lyr][idx] == 0:
                        self.owner[lyr][idx] = nid

    def _mark_via_cell(self, gx, gy, nid):
        r = VIA_DIA / 2.0 + CLEARANCE + 0.15
        rg = int(math.ceil(r / GRID))
        r2 = r * r
        for dy in range(-rg, rg + 1):
            ny = gy + dy
            if ny < 0 or ny >= NY:
                continue
            for dx in range(-rg, rg + 1):
                nx = gx + dx
                if nx < 0 or nx >= NX:
                    continue
                if (dx * GRID) ** 2 + (dy * GRID) ** 2 <= r2:
                    idx = ny * NX + nx
                    for lyr in (0, 1):
                        if self.owner[lyr][idx] == 0:
                            self.owner[lyr][idx] = nid

    def add_direct_segment(self, net, x1, y1, x2, y2, width, layer_name):
        lyr = 0 if layer_name == "F.Cu" else 1
        nid = self.net_to_id[net]
        self.tracks.append((net, round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4), width, layer_name))
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(math.ceil(dist / (GRID * 0.5))))
        for s in range(steps + 1):
            t = s / steps
            x = x1 + t * (x2 - x1)
            y = y1 + t * (y2 - y1)
            self._mark_trace_cell(gx_of(x), gy_of(y), lyr, nid, width)

    def route_edge(self, net, srcs, dsts, width, preferred_layer=None, relaxed_via=False):
        """Route between pad/point list `srcs` and `dsts` using 2-layer A*."""
        if not isinstance(srcs, (list, tuple)):
            srcs = [srcs]
        if not isinstance(dsts, (list, tuple)):
            dsts = [dsts]
        nid = self.net_to_id[net]
        domain = D.domain_of_net(net)
        allow_moat = None
        if domain == "A" and any(p.y > D.MOAT_Y0 for p in srcs + dsts):
            allow_moat = 49.00
        elif domain == "B" and any(p.y < D.MOAT_Y1 for p in srcs + dsts):
            allow_moat = 51.00

        start_pts = [(gx_of(p.x), gy_of(p.y), p) for p in srcs]
        end_pts = [(gx_of(p.x), gy_of(p.y), p) for p in dsts]
        end_map = {}
        for ex, ey, ep in end_pts:
            for l in ep.layers:
                el = 0 if l == "F.Cu" else 1
                end_map[(ex, ey, el)] = ep

        avg_tx = sum(ex for ex, _, _ in end_pts) / len(end_pts)
        avg_ty = sum(ey for _, ey, _ in end_pts) / len(end_pts)

        pq = []
        dist = {}
        parent = {}
        start_pad_map = {}
        for sx, sy, sp in start_pts:
            s_layers = [0 if l == "F.Cu" else 1 for l in sp.layers]
            if preferred_layer is not None:
                pl = 0 if preferred_layer == "F.Cu" else 1
                if pl in s_layers:
                    s_layers = [pl] + [l for l in s_layers if l != pl]
            for lyr in s_layers:
                st = (sx, sy, lyr)
                if st not in dist:
                    dist[st] = 0.0
                    start_pad_map[st] = sp
                    h = min(abs(ex - sx) + abs(ey - sy) for ex, ey, _ in end_pts)
                    heapq.heappush(pq, (h, 0.0, sx, sy, lyr, -1))

        dirs = ((1, 0, 0), (-1, 0, 1), (0, 1, 2), (0, -1, 3))
        goal_state = None

        while pq:
            f, g, cx, cy, lyr, pdir = heapq.heappop(pq)
            st = (cx, cy, lyr)
            if g > dist.get(st, 1e18):
                continue
            if st in end_map:
                goal_state = st
                break

            for dx, dy, d_id in dirs:
                nx, ny = cx + dx, cy + dy
                if nx < 0 or nx >= NX or ny < 0 or ny >= NY:
                    continue
                idx_n = ny * NX + nx
                pb_n = self.pad_block[lyr][idx_n]
                if pb_n != 0 and pb_n != nid:
                    continue
                if not self._allowed(nx, ny, lyr, nid, domain, allow_moat):
                    near_end = any(abs(nx - ex) <= 2 and abs(ny - ey) <= 2 and lyr == el for (ex, ey, el) in end_map) or \
                               any(abs(nx - sx) <= 2 and abs(ny - sy) <= 2 for sx, sy, _ in start_pts)
                    if not near_end:
                        continue
                    if domain == "A" and ny * GRID > (allow_moat or D.MOAT_Y0):
                        continue
                    if domain == "B" and ny * GRID < (allow_moat or D.MOAT_Y1):
                        continue
                step = 1.0
                # Manhattan directional layer bias: F.Cu prefers vertical, B.Cu prefers horizontal
                y_mm = ny * GRID
                if lyr == 0 and dx != 0:
                    step += 0.25
                    if (29.5 <= y_mm <= 37.0) or (63.0 <= y_mm <= 70.5):
                        step += 4.0  # Keep F.Cu traces strictly vertical inside PROTO grids
                elif lyr == 1 and dy != 0:
                    step += 0.25
                if pdir != -1 and pdir != d_id and pdir != 4:
                    step += 0.35
                if preferred_layer is not None:
                    pl = 0 if preferred_layer == "F.Cu" else 1
                    if lyr != pl:
                        step += 0.08
                ng = g + step
                nst = (nx, ny, lyr)
                if ng < dist.get(nst, 1e18):
                    dist[nst] = ng
                    parent[nst] = st
                    h = min(abs(ex - nx) + abs(ey - ny) for ex, ey, _ in end_pts)
                    heapq.heappush(pq, (ng + h * 1.02, ng, nx, ny, lyr, d_id))

            if not any((cx, cy) == (sx, sy) for sx, sy, _ in start_pts) and not any((cx, cy) == (ex, ey) for ex, ey, _ in end_pts):
                y_mm = cy * GRID
                in_moat = (D.MOAT_Y0 - 0.5) <= y_mm <= (D.MOAT_Y1 + 0.5)
                if not in_moat:
                    olyr = 1 - lyr
                    via_ok = self._allowed(cx, cy, olyr, nid, domain, allow_moat) and self._via_clear(cx, cy, nid, relaxed=relaxed_via)
                    if via_ok:
                        ng = g + 16.0
                        nst = (cx, cy, olyr)
                        if ng < dist.get(nst, 1e18):
                            dist[nst] = ng
                            parent[nst] = st
                            h = min(abs(ex - cx) + abs(ey - cy) for ex, ey, _ in end_pts)
                            heapq.heappush(pq, (ng + h * 1.02, ng, cx, cy, olyr, 4))

        if goal_state is None:
            raise RuntimeError(f"Failed to route {net}: ({srcs[0].ref}.{srcs[0].num}) -> ({dsts[0].ref}.{dsts[0].num})")

        path = []
        cur = goal_state
        while cur is not None:
            path.append(cur)
            cur = parent.get(cur)
        path.reverse()

        p1 = start_pad_map[path[0]]
        p2 = end_map[goal_state]

        # Collinear compression: emit segments & vias once
        runs = []
        i = 0
        while i < len(path) - 1:
            x0, y0, l0 = path[i]
            x1, y1, l1 = path[i + 1]
            if l0 != l1:
                vx, vy = xy_of(x0, y0)
                self.vias.append((net, vx, vy, VIA_DIA, VIA_DRILL))
                self._mark_via_cell(x0, y0, nid)
                i += 1
                continue
            dx, dy = x1 - x0, y1 - y0
            j = i + 1
            while j < len(path) - 1 and path[j + 1][2] == l0 and (path[j + 1][0] - path[j][0], path[j + 1][1] - path[j][1]) == (dx, dy):
                j += 1
            runs.append((l0, path[i][0], path[i][1], path[j][0], path[j][1]))
            i = j

        # Connect exact start & end pad centers to grid endpoints
        if runs:
            l0, rx0, ry0, _, _ = runs[0]
            px0, py0 = xy_of(rx0, ry0)
            if math.hypot(p1.x - px0, p1.y - py0) > 1e-4:
                self.add_direct_segment(net, p1.x, p1.y, px0, py0, width, "F.Cu" if l0 == 0 else "B.Cu")
            for lyr, ax, ay, bx, by in runs:
                axm, aym = xy_of(ax, ay)
                bxm, bym = xy_of(bx, by)
                self.add_direct_segment(net, axm, aym, bxm, bym, width, "F.Cu" if lyr == 0 else "B.Cu")
            ll, _, _, rx1, ry1 = runs[-1]
            px1, py1 = xy_of(rx1, ry1)
            if math.hypot(p2.x - px1, p2.y - py1) > 1e-4:
                self.add_direct_segment(net, px1, py1, p2.x, p2.y, width, "F.Cu" if ll == 0 else "B.Cu")
        else:
            # Same grid cell
            lyr_name = "F.Cu" if goal_state[2] == 0 else "B.Cu"
            if math.hypot(p2.x - p1.x, p2.y - p1.y) > 1e-4:
                self.add_direct_segment(net, p1.x, p1.y, p2.x, p2.y, width, lyr_name)

    def _via_clear(self, gx, gy, nid, relaxed=False):
        r = 0.25 if relaxed else (VIA_DIA / 2.0 + CLEARANCE + 0.10)
        rg = int(math.ceil(r / GRID))
        r2 = r * r
        for dy in range(-rg, rg + 1):
            ny = gy + dy
            if ny < 0 or ny >= NY:
                continue
            for dx in range(-rg, rg + 1):
                nx = gx + dx
                if nx < 0 or nx >= NX:
                    continue
                if (dx * GRID) ** 2 + (dy * GRID) ** 2 <= r2:
                    idx = ny * NX + nx
                    for lyr in (0, 1):
                        pb = self.pad_block[lyr][idx]
                        if pb != 0 and pb != nid:
                            return False
                        ow = self.owner[lyr][idx]
                        if ow != 0 and ow != nid:
                            return False
        return True


def route_all(pads):
    router = Router(pads)

    # Group pads by net
    by_net = {}
    for p in pads:
        if p.net:
            by_net.setdefault(p.net, []).append(p)

    # 1. Direct 2.54 mm Module Pin <-> Mirror Pad bridges on F.Cu (saves router work & guarantees clean parallel bridges)
    for slot in ("A", "B"):
        mod_pads = [p for p in pads if p.ref == f"MOD_{slot}"]
        by_num = {p.num: p for p in mod_pads}
        for k in range(1, 24):
            mp = by_num[f"P{k}"]
            mr = by_num[f"M{k}"]
            w = W_POWER if mp.net in POWER_NETS else W_SIGNAL
            router.add_direct_segment(mp.net, mp.x, mp.y, mr.x, mr.y, w, "F.Cu")

    # 1b. Pre-route straight B.Cu escape stubs + via to F.Cu for R_HS0..3 out between U1..U4 pins
    # so every R_HS terminal is reachable on BOTH layers outside the moat!
    hs_escape = {}  # (ref, num) -> (ex, ey)
    hs_vx_a = {"R_HS1": 9.45, "R_HS2": 15.60}
    for r in D.HS_RESISTORS:
        rx, ry = r["x"], r["y"]
        ex_a = hs_vx_a.get(r["ref"], rx)
        if ex_a == rx:
            router.add_direct_segment(r["p1"], rx, ry - 1.65, rx, 44.70, W_SIGNAL, "B.Cu")
        else:
            router.add_direct_segment(r["p1"], rx, ry - 1.65, rx, 45.30, W_SIGNAL, "B.Cu")
            router.add_direct_segment(r["p1"], rx, 45.30, ex_a, 44.70, W_SIGNAL, "B.Cu")
        router.vias.append((r["p1"], ex_a, 44.70, VIA_DIA, VIA_DRILL))
        router._mark_via_cell(gx_of(ex_a), gy_of(44.70), router.net_to_id[r["p1"]])
        router.add_direct_segment(r["p2"], rx, ry + 1.65, rx, 55.30, W_SIGNAL, "B.Cu")
        router.vias.append((r["p2"], rx, 55.30, VIA_DIA, VIA_DRILL))
        router._mark_via_cell(gx_of(rx), gy_of(55.30), router.net_to_id[r["p2"]])
        hs_escape[(r["ref"], "1")] = (ex_a, 44.70)
        hs_escape[(r["ref"], "2")] = (rx, 55.30)

    # 1c. Pre-route horizontal BUS0..BUS3 lines straight across B.Cu between J_L and J_R
    # (runs dead-center between PROTO_A/B rows at 0.345 mm clearance!)
    bus_bars = {}  # net -> list of tap Pads along the B.Cu horizontal bar
    for idx_pin, y_off in ((2, D.EDGE_HDR_A_Y0 + 2 * D.PITCH),
                           (3, D.EDGE_HDR_A_Y0 + 3 * D.PITCH),
                           (4, D.EDGE_HDR_A_Y0 + 4 * D.PITCH),
                           (5, D.EDGE_HDR_A_Y0 + 5 * D.PITCH)):
        net = D.EDGE_HEADERS["J_LA"]["nets"][idx_pin]
        router.add_direct_segment(net, D.EDGE_HDR_X_L, y_off, D.EDGE_HDR_X_R, y_off, W_SIGNAL, "B.Cu")
        bus_bars[net] = [Pad("BUS", "t", net, x, y_off, 0.3, 0.3, 0.0, ("B.Cu",), "circle") for x in (18.85, 21.39, 12.50)]
    for idx_pin, y_off in ((1, D.EDGE_HDR_B_Y0 + 1 * D.PITCH),
                           (2, D.EDGE_HDR_B_Y0 + 2 * D.PITCH),
                           (3, D.EDGE_HDR_B_Y0 + 3 * D.PITCH),
                           (4, D.EDGE_HDR_B_Y0 + 4 * D.PITCH)):
        net = D.EDGE_HEADERS["J_LB"]["nets"][idx_pin]
        router.add_direct_segment(net, D.EDGE_HDR_X_L, y_off, D.EDGE_HDR_X_R, y_off, W_SIGNAL, "B.Cu")
        bus_bars[net] = [Pad("BUS", "t", net, x, y_off, 0.3, 0.3, 0.0, ("B.Cu",), "circle") for x in (6.15, 3.61, 12.50)]

    # 1d. Pre-route short local 5V_A/B and 5V_BUS_A/B bridges
    router.add_direct_segment("5V_BUS_A", D.EDGE_HDR_X_L, 26.80, D.EDGE_HDR_X_L, 26.22, W_POWER, "B.Cu")
    router.add_direct_segment("5V_BUS_A", D.EDGE_HDR_X_L, 26.22, 7.42, 26.22, W_POWER, "B.Cu")
    router.add_direct_segment("5V_BUS_A", 7.42, 26.22, 7.42, 27.49, W_POWER, "B.Cu")
    router.add_direct_segment("5V_BUS_A", D.EDGE_HDR_X_L, 26.80, 2.55, 26.80, W_POWER, "F.Cu")
    router.add_direct_segment("5V_BUS_A", 2.55, 26.80, 2.55, 48.73, W_POWER, "F.Cu")
    router.add_direct_segment("5V_BUS_A", 2.55, 48.73, 1.70, 48.73, W_POWER, "F.Cu")

    router.add_direct_segment("5V_A", 4.88, 27.49, 4.88, 28.70, W_POWER, "B.Cu")
    router.add_direct_segment("5V_A", 4.88, 28.70, 15.04, 28.70, W_POWER, "B.Cu")
    router.add_direct_segment("5V_A", 15.04, 28.70, 15.04, 27.49, W_POWER, "B.Cu")

    router.add_direct_segment("5V_BUS_B", D.EDGE_HDR_X_R, 73.20, D.EDGE_HDR_X_R, 73.78, W_POWER, "B.Cu")
    router.add_direct_segment("5V_BUS_B", D.EDGE_HDR_X_R, 73.78, 17.58, 73.78, W_POWER, "B.Cu")
    router.add_direct_segment("5V_BUS_B", 17.58, 73.78, 17.58, 72.51, W_POWER, "B.Cu")
    router.add_direct_segment("5V_BUS_B", D.EDGE_HDR_X_L, 73.20, 2.55, 73.20, W_POWER, "F.Cu")
    router.add_direct_segment("5V_BUS_B", 2.55, 73.20, 2.55, 51.27, W_POWER, "F.Cu")
    router.add_direct_segment("5V_BUS_B", 2.55, 51.27, 1.70, 51.27, W_POWER, "F.Cu")

    router.add_direct_segment("5V_B", 20.12, 72.51, 20.12, 71.30, W_POWER, "B.Cu")
    router.add_direct_segment("5V_B", 20.12, 71.30, 9.96, 71.30, W_POWER, "B.Cu")
    router.add_direct_segment("5V_B", 9.96, 71.30, 9.96, 72.51, W_POWER, "B.Cu")
    router.add_direct_segment("5V_B", 20.12, 97.91, 16.31, 97.91, W_POWER, "B.Cu")
    router.add_direct_segment("5V_B", 16.31, 97.91, 16.31, 71.30, W_POWER, "B.Cu")

    # 1e. Pre-route GND_A/B horizontal/underpass segments under x=2.55 5V_BUS rails and right-edge 3V3_B escape
    router.add_direct_segment("GND_A", D.EDGE_HDR_X_L, 29.34, 14.22, 29.34, W_POWER, "B.Cu")
    router.vias.append(("GND_A", 3.175, 29.34, VIA_DIA, VIA_DRILL))
    router._mark_via_cell(gx_of(3.175), gy_of(29.34), router.net_to_id["GND_A"])
    router.vias.append(("GND_A", 14.22, 29.34, VIA_DIA, VIA_DRILL))
    router._mark_via_cell(gx_of(14.22), gy_of(29.34), router.net_to_id["GND_A"])
    router.add_direct_segment("GND_B", D.EDGE_HDR_X_L, 70.66, D.EDGE_HDR_X_R, 70.66, W_POWER, "B.Cu")
    router.add_direct_segment("GND_B", 11.42, 53.81, 13.63, 53.81, W_POWER, "B.Cu")
    router.add_direct_segment("GND_B", 12.50, 53.81, 12.50, 56.35, W_POWER, "B.Cu")
    router.add_direct_segment("GND_B", 10.85, 56.35, 12.50, 56.35, W_POWER, "F.Cu")
    router.vias.append(("GND_B", 12.50, 56.35, VIA_DIA, VIA_DRILL))
    router._mark_via_cell(gx_of(12.50), gy_of(56.35), router.net_to_id["GND_B"])
    router.add_direct_segment("3V3_A", 2.34, 7.17, 1.20, 7.17, W_POWER, "B.Cu")
    router.add_direct_segment("3V3_A", 1.20, 7.17, 1.20, 3.36, W_POWER, "B.Cu")
    router.add_direct_segment("3V3_A", 1.20, 3.36, 18.85, 3.36, W_POWER, "B.Cu")
    router.add_direct_segment("3V3_A", 18.85, 3.36, 18.85, 27.49, W_POWER, "B.Cu")
    router.add_direct_segment("3V3_A", 18.85, 27.49, 20.12, 27.49, W_POWER, "B.Cu")
    router.add_direct_segment("3V3_A", 20.12, 27.49, 20.12, 38.20, W_POWER, "F.Cu")
    router.add_direct_segment("3V3_B", 20.12, 92.83, 18.85, 92.83, W_POWER, "F.Cu")
    router.add_direct_segment("3V3_B", 18.85, 92.83, 18.85, 69.00, W_POWER, "F.Cu")
    gnd_taps = {
        "GND_A": [
            Pad("GTAP", "a", "GND_A", 3.175, 29.34, 0.55, 0.55, 0.30, ("F.Cu", "B.Cu"), "circle"),
            Pad("GTAP", "a2", "GND_A", 14.22, 29.34, 0.55, 0.55, 0.30, ("F.Cu", "B.Cu"), "circle"),
        ],
        "GND_B": [Pad("GTAP", "b", "GND_B", x, 70.66, 0.4, 0.4, 0.0, ("B.Cu",), "circle") for x in (11.23, 16.31, 19.50)],
        "GND_B_CB": [Pad("GTAP", "cb", "GND_B", 12.50, 56.35, 0.55, 0.55, 0.30, ("F.Cu", "B.Cu"), "circle")],
        "3V3_A": [Pad("GTAP", "va", "3V3_A", 20.12, 38.20, 0.4, 0.4, 0.0, ("F.Cu",), "circle")],
        "3V3_B": [Pad("GTAP", "v", "3V3_B", 18.85, 69.00, 0.4, 0.4, 0.0, ("F.Cu",), "circle")],
    }

    # 2. Priority net ordering:
    #    First: short moat & opto nets, then local signals, then BUS0..3, then power, then GND
    def net_priority(net):
        if net.startswith("U"):
            return (0, net)
        if net.startswith("RUN_") or net.startswith("DIO_"):
            return (1, net)
        if any(net.endswith(f"_GP{g}") for g in (14, 15)):
            return (2, net)
        if any(net.endswith(f"_GP{g}") for g in (4, 5, 6, 7)):
            return (3, net)
        if net == "B_GP8":
            return (3, "y" + net)
        if net == "B_GP9":
            return (3, "z" + net)
        if any(net.endswith(f"_GP{g}") for g in (10, 11, 12, 13)):
            return (4, net)
        if net == "5V_BUS_A":
            return (4, "z" + net)
        if any(net.endswith(f"_GP{g}") for g in (8, 9)):
            return (5, net)
        if net.startswith("GND_"):
            return (6, net)
        if net.startswith("3V3_"):
            return (7, net)
        if net.startswith("5V_"):
            return (8, net)
        return (9, net)

    for net in sorted(by_net.keys(), key=net_priority):
        plist = by_net[net]
        if len(plist) <= 1:
            continue
        # Collapse module P/M pairs into single cluster since already bridged
        # Compute Prim's MST over all pads of `net`, skipping already-connected P<->M edges!
        n = len(plist)
        in_tree = [False] * n
        in_tree[0] = True
        w = W_POWER if net in POWER_NETS else W_SIGNAL
        pref_lyr = "B.Cu" if (any(net.endswith(f"_GP{g}") for g in (4, 5, 6, 7)) or net.startswith("GND_")) else None

        # Union-find for pre-bridged P/M pairs
        parent_uf = list(range(n))

        def find(a):
            while parent_uf[a] != a:
                parent_uf[a] = parent_uf[parent_uf[a]]
                a = parent_uf[a]
            return a

        for i in range(n):
            for j in range(i + 1, n):
                if plist[i].ref == plist[j].ref and plist[i].ref.startswith("MOD_"):
                    if plist[i].num[1:] == plist[j].num[1:]:
                        parent_uf[find(j)] = find(i)
                if net in bus_bars and plist[i].ref.startswith("J_") and plist[j].ref.startswith("J_"):
                    parent_uf[find(j)] = find(i)
                if net == "5V_BUS_A" and plist[i].ref in ("J_LA", "PWR_A", "JP_5V") and plist[j].ref in ("J_LA", "PWR_A", "JP_5V"):
                    parent_uf[find(j)] = find(i)
                if net == "5V_BUS_B" and plist[i].ref in ("J_LB", "J_RB", "PWR_B", "JP_5V") and plist[j].ref in ("J_LB", "J_RB", "PWR_B", "JP_5V"):
                    # J_LB.7 <-> JP_5V.2 and J_RB.7 <-> PWR_B.2 are pre-routed (not J_LB <-> J_RB yet)
                    if {plist[i].ref, plist[j].ref} in ({"J_LB", "JP_5V"}, {"J_RB", "PWR_B"}):
                        parent_uf[find(j)] = find(i)
                if net == "5V_A" and (plist[i].ref.startswith("PWR_") or plist[i].ref.startswith("D")) and (plist[j].ref.startswith("PWR_") or plist[j].ref.startswith("D")):
                    parent_uf[find(j)] = find(i)
                if net == "5V_B" and (plist[i].ref in ("MOD_B", "PWR_B", "D2")) and (plist[j].ref in ("MOD_B", "PWR_B", "D2")):
                    parent_uf[find(j)] = find(i)
                if net == "GND_B" and (plist[i].ref in ("U3", "U4", "C_B")) and (plist[j].ref in ("U3", "U4", "C_B")):
                    parent_uf[find(j)] = find(i)
                if net == "GND_B" and (plist[i].ref in ("J_LB", "J_RB")) and (plist[j].ref in ("J_LB", "J_RB")):
                    parent_uf[find(j)] = find(i)
                if net == "3V3_A" and (plist[i].ref in ("MOD_A", "PAD_3V3_A")) and (plist[j].ref in ("MOD_A", "PAD_3V3_A")):
                    parent_uf[find(j)] = find(i)

        # Kruskal's MST (shortest physical edges first) with dynamic cluster merging
        cand_edges = []
        for i in range(n):
            for j in range(i + 1, n):
                if find(i) != find(j):
                    d = math.hypot(plist[i].x - plist[j].x, plist[i].y - plist[j].y)
                    cand_edges.append((d, i, j))
        cand_edges.sort()

        def comp_pads(root):
            res = []
            for k in range(n):
                if find(k) == root:
                    p = plist[k]
                    if (p.ref, p.num) in hs_escape:
                        ex, ey = hs_escape[(p.ref, p.num)]
                        res.append(Pad(p.ref, p.num, p.net, ex, ey, 0.6, 0.6, 0.3, ("F.Cu", "B.Cu"), "circle"))
                    else:
                        res.append(p)
            if net in bus_bars and any(p.ref.startswith("J_") for p in res):
                res.extend(bus_bars[net])
            if net == "GND_A" and any(p.ref == "J_LA" for p in res):
                res.extend(gnd_taps["GND_A"])
            if net == "GND_B" and any(p.ref == "J_LB" for p in res):
                res.extend(gnd_taps["GND_B"])
            if net == "GND_B" and any(p.ref == "C_B" for p in res):
                res.extend(gnd_taps["GND_B_CB"])
            if net == "3V3_A" and any(p.ref in ("MOD_A", "PAD_3V3_A") for p in res):
                res.extend(gnd_taps["3V3_A"])
            if net == "3V3_B" and any(p.ref == "MOD_B" for p in res):
                res.extend(gnd_taps["3V3_B"])
            return res

        for _, ui, vj in cand_edges:
            ra, rb = find(ui), find(vj)
            if ra == rb:
                continue
            ca, cb = comp_pads(ra), comp_pads(rb)
            try:
                router.route_edge(net, ca, cb, w, preferred_layer=pref_lyr)
            except RuntimeError:
                try:
                    router.route_edge(net, ca, cb, w, preferred_layer=pref_lyr, relaxed_via=True)
                except RuntimeError:
                    if w > W_SIGNAL:
                        router.route_edge(net, ca, cb, W_SIGNAL, preferred_layer=pref_lyr, relaxed_via=True)
                    else:
                        raise
            parent_uf[rb] = ra

    return router.tracks, router.vias


# --------------------------------------------------------------------------
# KiCad 9 S-Expression Writers
# --------------------------------------------------------------------------
def kicad_header(board_name="omnistick"):
    return """(kicad_pcb
\t(version 20241229)
\t(generator "omnistick-gen")
\t(generator_version "9.0")
\t(general
\t\t(thickness 1.6)
\t\t(legacy_teardrops no)
\t)
\t(paper "A4")
\t(layers
\t\t(0 "F.Cu" signal)
\t\t(2 "B.Cu" signal)
\t\t(9 "F.Adhes" user "F.Adhesive")
\t\t(11 "B.Adhes" user "B.Adhesive")
\t\t(13 "F.Paste" user)
\t\t(15 "B.Paste" user)
\t\t(5 "F.SilkS" user "F.Silkscreen")
\t\t(7 "B.SilkS" user "B.Silkscreen")
\t\t(1 "F.Mask" user)
\t\t(3 "B.Mask" user)
\t\t(17 "Dwgs.User" user "User.Drawings")
\t\t(19 "Cmts.User" user "User.Comments")
\t\t(25 "Edge.Cuts" user)
\t\t(31 "F.CrtYd" user "F.Courtyard")
\t\t(29 "B.CrtYd" user "B.Courtyard")
\t\t(35 "F.Fab" user)
\t\t(33 "B.Fab" user)
\t)
\t(setup
\t\t(pad_to_mask_clearance 0)
\t\t(allow_soldermask_bridges_in_footprints no)
\t\t(tenting front back)
\t)"""


def fmt_fp(fp, net_ids, ox=0.0, oy=0.0, suffix=""):
    lines = []
    fx = round(fp["x"] + ox, 4)
    fy = round(fp["y"] + oy, 4)
    ref = f"{fp['ref']}{suffix}"
    lines.append(f'\t(footprint "OmniStick:{fp["val"]}"')
    lines.append(f'\t\t(layer "{fp["layer"]}")')
    lines.append(f'\t\t(uuid "{uid()}")')
    lines.append(f'\t\t(at {fx} {fy} {fp["rot"]})')
    lines.append(f'\t\t(property "Reference" "{ref}" (at 0 0 0) (layer "F.SilkS") (hide yes) (uuid "{uid()}") (effects (font (size 1 1) (thickness 0.15))))')
    lines.append(f'\t\t(property "Value" "{fp["val"]}" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "{uid()}") (effects (font (size 1 1) (thickness 0.15))))')

    for kind, x1, y1, x2, y2, lyr, sw in fp["graphics"]:
        lx1, ly1 = round(x1 + ox - fx, 4), round(y1 + oy - fy, 4)
        lx2, ly2 = round(x2 + ox - fx, 4), round(y2 + oy - fy, 4)
        # Inverse of KiCad CCW screen (Y-down) rotation (+rot) -> (+rot) with flipped cross terms:
        rad = math.radians(fp["rot"])
        c, s = math.cos(rad), math.sin(rad)
        rx1, ry1 = round(lx1 * c - ly1 * s, 4), round(lx1 * s + ly1 * c, 4)
        rx2, ry2 = round(lx2 * c - ly2 * s, 4), round(lx2 * s + ly2 * c, 4)
        lines.append(f'\t\t(fp_line (start {rx1} {ry1}) (end {rx2} {ry2}) (stroke (width {sw}) (type solid)) (layer "{lyr}") (uuid "{uid()}"))')

    for txt, tx, ty, trot, lyr, sz, th in fp["texts"]:
        lx, ly = round(tx + ox - fx, 4), round(ty + oy - fy, 4)
        rad = math.radians(fp["rot"])
        c, s = math.cos(rad), math.sin(rad)
        rx, ry = round(lx * c - ly * s, 4), round(lx * s + ly * c, 4)
        mirror = " (justify mirror)" if lyr == "B.SilkS" else ""
        lines.append(f'\t\t(fp_text user "{txt}" (at {rx} {ry} {trot}) (layer "{lyr}") (uuid "{uid()}") (effects (font (size {sz} {sz}) (thickness {th})){mirror}))')

    for p in fp["pads"]:
        lx, ly = round(p.x + ox - fx, 4), round(p.y + oy - fy, 4)
        rad = math.radians(fp["rot"])
        c, s = math.cos(rad), math.sin(rad)
        rx, ry = round(lx * c - ly * s, 4), round(lx * s + ly * c, 4)
        nid = net_ids.get(p.net, 0)
        net_str = f' (net {nid} "{p.net}")' if nid else ""
        if p.drill > 0:
            ptype = "thru_hole"
            lyrs = '"*.Cu" "*.Mask"'
            drl = f' (drill {p.drill})'
        else:
            ptype = "smd"
            l0 = p.layers[0]
            m0 = "F.Mask" if l0 == "F.Cu" else "B.Mask"
            p0 = "F.Paste" if l0 == "F.Cu" else "B.Paste"
            lyrs = f'"{l0}" "{p0}" "{m0}"'
            drl = ""
        # Pad w, h are already expressed in board coordinates, so pad orientation is 0
        lines.append(f'\t\t(pad "{p.num}" {ptype} {p.shape} (at {rx} {ry} 0) (size {p.w} {p.h}){drl} (layers {lyrs}){net_str} (uuid "{uid()}"))')

    lines.append('\t)')
    return "\n".join(lines)


def stick_silkscreen(ox=0.0, oy=0.0):
    items = []
    # Moat boundary markers & legend
    for y in (D.MOAT_Y0, D.MOAT_Y1):
        items.append(f'\t(gr_line (start {round(0.6+ox,3)} {round(y+oy,3)}) (end {round(D.STICK_W-0.6+ox,3)} {round(y+oy,3)}) (stroke (width 0.15) (type dash)) (layer "F.SilkS") (uuid "{uid()}"))')
        items.append(f'\t(gr_line (start {round(0.6+ox,3)} {round(y+oy,3)}) (end {round(D.STICK_W-0.6+ox,3)} {round(y+oy,3)}) (stroke (width 0.15) (type dash)) (layer "B.SilkS") (uuid "{uid()}"))')

    front_labels = [
        ("OMNISTICK v1.0", 12.5, 37.3, 0.85, 0.14),
        ("ISO MOAT (4mm)", 12.5, 45.4, 0.65, 0.12),
        ("DIRECT=JP_GND+R_HS | ISO=PC817", 12.5, 62.7, 0.60, 0.11),
    ]
    for txt, x, y, sz, th in front_labels:
        items.append(f'\t(gr_text "{txt}" (at {round(x+ox,3)} {round(y+oy,3)} 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size {sz} {sz}) (thickness {th}))))')

    back_labels = [
        ("OMNISTICK 25x100mm", 12.5, 37.3, 0.85, 0.14),
        ("Direct: R_HS0-3 + JP_GND", 12.5, 45.4, 0.62, 0.11),
        ("Iso: U1-4 PC817 (no JP_GND)", 12.5, 54.6, 0.62, 0.11),
        ("PWR: 5V-BUS=Direct | DIO-BUS=Safe", 12.5, 62.7, 0.58, 0.10),
    ]
    for txt, x, y, sz, th in back_labels:
        items.append(f'\t(gr_text "{txt}" (at {round(x+ox,3)} {round(y+oy,3)} 0) (layer "B.SilkS") (uuid "{uid()}") (effects (font (size {sz} {sz}) (thickness {th}) (justify mirror))))')
    return items


def gnd_zones(net_ids, ox=0.0, oy=0.0, suffix=""):
    zones = []
    for zname, y0, y1 in ((f"GND_A{suffix}", 0.50, 47.15), (f"GND_B{suffix}", 52.85, 99.50)):
        nid = net_ids[zname]
        for lyr in ("F.Cu", "B.Cu"):
            pts = [
                f"(xy {round(0.50+ox,3)} {round(y0+oy,3)})",
                f"(xy {round(D.STICK_W-0.50+ox,3)} {round(y0+oy,3)})",
                f"(xy {round(D.STICK_W-0.50+ox,3)} {round(y1+oy,3)})",
                f"(xy {round(0.50+ox,3)} {round(y1+oy,3)})",
            ]
            zones.append(f"""\t(zone
\t\t(net {nid})
\t\t(net_name "{zname}")
\t\t(layer "{lyr}")
\t\t(uuid "{uid()}")
\t\t(hatch edge 0.5)
\t\t(connect_pads (clearance 0.25))
\t\t(min_thickness 0.2)
\t\t(fill yes (thermal_gap 0.3) (thermal_bridge_width 0.4))
\t\t(polygon (pts {" ".join(pts)}))
\t)""")
    return zones


def write_single_pcb(path, footprints, tracks, vias):
    nets = sorted({p.net for fp in footprints for p in fp["pads"] if p.net})
    net_ids = {n: i + 1 for i, n in enumerate(nets)}
    parts = [kicad_header("omnistick")]
    parts.append('\t(net 0 "")')
    for n, nid in net_ids.items():
        parts.append(f'\t(net {nid} "{n}")')

    for fp in footprints:
        parts.append(fmt_fp(fp, net_ids))

    # Board outline (25.0 x 100.0 mm)
    pts = [(0, 0), (D.STICK_W, 0), (D.STICK_W, D.STICK_H), (0, D.STICK_H)]
    for i in range(4):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % 4]
        parts.append(f'\t(gr_line (start {x1} {y1}) (end {x2} {y2}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uid()}"))')

    parts.extend(stick_silkscreen())
    parts.extend(gnd_zones(net_ids))

    for net, x1, y1, x2, y2, w, lyr in tracks:
        nid = net_ids[net]
        parts.append(f'\t(segment (start {x1} {y1}) (end {x2} {y2}) (width {w}) (layer "{lyr}") (net {nid}) (uuid "{uid()}"))')

    for net, vx, vy, dia, drl in vias:
        nid = net_ids[net]
        parts.append(f'\t(via (at {vx} {vy}) (size {dia}) (drill {drl}) (layers "F.Cu" "B.Cu") (net {nid}) (uuid "{uid()}"))')

    parts.append(")")
    with open(path, "w") as f:
        f.write("\n".join(parts))


def write_panel_4up_pcb(path, footprints, tracks, vias):
    base_nets = sorted({p.net for fp in footprints for p in fp["pads"] if p.net})
    net_ids = {}
    idx = 1
    for k in range(D.PANEL_N):
        suf = f"_S{k+1}"
        for n in base_nets:
            net_ids[n + suf] = idx
            idx += 1

    parts = [kicad_header("omnistick-panel-4up")]
    parts.append('\t(net 0 "")')
    for n, nid in net_ids.items():
        parts.append(f'\t(net {nid} "{n}")')

    for k in range(D.PANEL_N):
        ox = k * D.STICK_W
        suf = f"_S{k+1}"
        # Map footprint pads to suffixed nets temporarily for serialization
        for fp in footprints:
            orig_nets = [p.net for p in fp["pads"]]
            for p in fp["pads"]:
                if p.net:
                    p.net = p.net + suf
            parts.append(fmt_fp(fp, net_ids, ox=ox, oy=0.0, suffix=suf))
            for p, onet in zip(fp["pads"], orig_nets):
                p.net = onet

        parts.extend(stick_silkscreen(ox=ox, oy=0.0))
        parts.extend(gnd_zones(net_ids, ox=ox, oy=0.0, suffix=suf))

        for net, x1, y1, x2, y2, w, lyr in tracks:
            nid = net_ids[net + suf]
            parts.append(f'\t(segment (start {round(x1+ox,4)} {y1}) (end {round(x2+ox,4)} {y2}) (width {w}) (layer "{lyr}") (net {nid}) (uuid "{uid()}"))')

        for net, vx, vy, dia, drl in vias:
            nid = net_ids[net + suf]
            parts.append(f'\t(via (at {round(vx+ox,4)} {vy}) (size {dia}) (drill {drl}) (layers "F.Cu" "B.Cu") (net {nid}) (uuid "{uid()}"))')

    # Outer 100.0 x 100.0 mm Edge.Cuts
    pts = [(0, 0), (D.PANEL_W, 0), (D.PANEL_W, D.PANEL_H), (0, D.PANEL_H)]
    for i in range(4):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % 4]
        parts.append(f'\t(gr_line (start {x1} {y1}) (end {x2} {y2}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uid()}"))')

    # 3 vertical V-cut lines at x = 25, 50, 75 mm (JLCPCB V-cut convention: Edge.Cuts + Dwgs.User label)
    for vx in (25.0, 50.0, 75.0):
        parts.append(f'\t(gr_line (start {vx} 0) (end {vx} {D.PANEL_H}) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts") (uuid "{uid()}"))')
        parts.append(f'\t(gr_line (start {vx} -2) (end {vx} {D.PANEL_H+2}) (stroke (width 0.15) (type dash)) (layer "Dwgs.User") (uuid "{uid()}"))')
        parts.append(f'\t(gr_text "V-CUT" (at {vx} -3.5 0) (layer "Dwgs.User") (uuid "{uid()}") (effects (font (size 1.2 1.2) (thickness 0.2))))')

    parts.append(")")
    with open(path, "w") as f:
        f.write("\n".join(parts))


def write_kicad_pro(path):
    pro = {
        "board": {
            "design_settings": {
                "defaults": {
                    "board_outline_line_width": 0.1,
                    "copper_line_width": 0.25,
                    "silk_line_width": 0.12,
                },
                "rules": {
                    "min_clearance": 0.15,
                    "min_copper_edge_clearance": 0.40,
                    "min_hole_clearance": 0.25,
                    "min_silk_clearance": 0.10,
                    "min_track_width": 0.15,
                    "min_via_annular_width": 0.13,
                    "min_via_diameter": 0.45,
                },
            }
        },
        "meta": {"filename": os.path.basename(path), "version": 1},
    }
    with open(path, "w") as f:
        json.dump(pro, f, indent=2)


def main():
    footprints, pads = build_board_model()
    tracks, vias = route_all(pads)
    print(f"Routed {len(tracks)} segments and {len(vias)} vias across {len(pads)} pads.")

    single_pcb = os.path.join(ROOT, "omnistick.kicad_pcb")
    panel_pcb = os.path.join(ROOT, "omnistick-panel-4up.kicad_pcb")
    pro_file = os.path.join(ROOT, "omnistick.kicad_pro")

    write_kicad_pro(pro_file)
    write_single_pcb(single_pcb, footprints, tracks, vias)
    write_panel_4up_pcb(panel_pcb, footprints, tracks, vias)
    print("Wrote:", pro_file, single_pcb, panel_pcb)


if __name__ == "__main__":
    main()
