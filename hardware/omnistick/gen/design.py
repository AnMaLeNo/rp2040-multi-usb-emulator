"""Single source of truth for OmniStick: geometry, footprints, and netlist.

Units: millimetres. Origin: top-left corner of a single 25.0 x 100.0 mm stick,
x right, y down (KiCad screen coordinates).

Four identical sticks panelize side-by-side (0 mm gap, V-cut at x=25,50,75)
into a 100.0 x 100.0 mm JLCPCB panel.
"""

# --------------------------------------------------------------------------
# Board & Panel
# --------------------------------------------------------------------------
STICK_W = 25.0
STICK_H = 100.0
PANEL_N = 4
PANEL_W = STICK_W * PANEL_N  # 100.0 mm
PANEL_H = STICK_H            # 100.0 mm

EDGE_CLEARANCE = 0.50        # >= 0.40 mm JLCPCB V-cut copper rule
MOAT_Y0 = 47.40              # Isolation moat y-band (copper-free except R_HS/JP)
MOAT_Y1 = 52.60

# --------------------------------------------------------------------------
# RP2040-Zero Module Geometry (identical to hardware/carrier RP2040-Zero_Slot)
# --------------------------------------------------------------------------
MOD_W = 18.0
MOD_H = 23.5
PITCH = 2.54

COL_L_X = 1.38
COL_R_X = 16.62
MIRROR_L_X = COL_L_X - PITCH   # -1.16
MIRROR_R_X = COL_R_X + PITCH   # 19.16
ROW0_Y = 1.59
ROW_LAST_Y = ROW0_Y + 8 * PITCH  # 21.91
MIRROR_B_Y = ROW_LAST_Y + PITCH  # 24.45
BOTTOM_X0 = COL_L_X + PITCH      # 3.92

LEFT_PINS = ["5V", "GND", "3V3", "GP29", "GP28", "GP27", "GP26", "GP15", "GP14"]
RIGHT_PINS = ["GP0", "GP1", "GP2", "GP3", "GP4", "GP5", "GP6", "GP7", "GP8"]
BOTTOM_PINS = ["GP13", "GP12", "GP11", "GP10", "GP9"]

# Module placements:
# A at top (USB-C pointing UP), B at bottom rotated 180 deg around (12.5, 50.0)
EDGE_INSET = 0.50
SLOTS = {
    "A": (3.50, EDGE_INSET, 0),
    "B": (STICK_W - 3.50, STICK_H - EDGE_INSET, 180),
}


def tf_pt(ox, oy, rot, x, y):
    if rot == 0:
        return (round(ox + x, 4), round(oy + y, 4))
    if rot == 180:
        return (round(ox - x, 4), round(oy - y, 4))
    raise ValueError(rot)


def module_pin_pads(slot):
    """Return list of (pin_name, pad_num, x, y, is_mirror) in board coords."""
    ox, oy, rot = SLOTS[slot]
    out = []
    # Main pads are numbered "1".."23", mirror pads "M1".."M23" (same net)
    idx = 1
    for i, name in enumerate(LEFT_PINS):
        y = ROW0_Y + i * PITCH
        for is_m, lx in ((False, COL_L_X), (True, MIRROR_L_X)):
            bx, by = tf_pt(ox, oy, rot, lx, y)
            out.append((name, f"{'M' if is_m else 'P'}{idx}", bx, by, is_m))
        idx += 1
    for i, name in enumerate(RIGHT_PINS):
        y = ROW0_Y + i * PITCH
        for is_m, rx in ((False, COL_R_X), (True, MIRROR_R_X)):
            bx, by = tf_pt(ox, oy, rot, rx, y)
            out.append((name, f"{'M' if is_m else 'P'}{idx}", bx, by, is_m))
        idx += 1
    for i, name in enumerate(BOTTOM_PINS):
        x = BOTTOM_X0 + i * PITCH
        for is_m, ly in ((False, ROW_LAST_Y), (True, MIRROR_B_Y)):
            bx, by = tf_pt(ox, oy, rot, x, ly)
            out.append((name, f"{'M' if is_m else 'P'}{idx}", bx, by, is_m))
        idx += 1
    return out


# --------------------------------------------------------------------------
# Net Naming
# --------------------------------------------------------------------------
def slot_net(slot, pin):
    """Return net name for a module pin on slot 'A' or 'B'."""
    if pin == "GND":
        return f"GND_{slot}"
    if pin in ("5V", "3V3"):
        return f"{pin}_{slot}"
    return f"{slot}_{pin}"


# --------------------------------------------------------------------------
# Inter-Stick 1x7 Edge Headers (x = 1.27 and x = 23.73)
# Adjacent sticks form an exact 2x7 2.54 mm grid across the V-cut seam!
# --------------------------------------------------------------------------
EDGE_HDR_X_L = 1.27
EDGE_HDR_X_R = STICK_W - 1.27  # 23.73

# Top-to-bottom pin nets for each 1x7 header
EDGE_HDR_A_Y0 = 26.80
EDGE_HDR_B_Y0 = 57.96  # 57.96 + 6*2.54 = 73.20

EDGE_HEADERS = {
    "J_LA": {
        "x": EDGE_HDR_X_L, "y0": EDGE_HDR_A_Y0, "rot": 0, "domain": "A",
        "nets": ["5V_BUS_A", "GND_A", "A_GP4", "A_GP5", "A_GP6", "A_GP7", "A_GP8"],
        "labels": ["5VB", "GND", "B0", "B1", "B2", "B3", "CI"],
    },
    "J_RA": {
        "x": EDGE_HDR_X_R, "y0": EDGE_HDR_A_Y0, "rot": 0, "domain": "A",
        "nets": ["5V_BUS_A", "GND_A", "A_GP4", "A_GP5", "A_GP6", "A_GP7", "A_GP9"],
        "labels": ["5VB", "GND", "B0", "B1", "B2", "B3", "CO"],
    },
    "J_LB": {
        "x": EDGE_HDR_X_L, "y0": EDGE_HDR_B_Y0, "rot": 0, "domain": "B",
        "nets": ["B_GP8", "B_GP7", "B_GP6", "B_GP5", "B_GP4", "GND_B", "5V_BUS_B"],
        "labels": ["CI", "B3", "B2", "B1", "B0", "GND", "5VB"],
    },
    "J_RB": {
        "x": EDGE_HDR_X_R, "y0": EDGE_HDR_B_Y0, "rot": 0, "domain": "B",
        "nets": ["B_GP9", "B_GP7", "B_GP6", "B_GP5", "B_GP4", "GND_B", "5V_BUS_B"],
        "labels": ["CO", "B3", "B2", "B1", "B0", "GND", "5VB"],
    },
}

# --------------------------------------------------------------------------
# Moat-Crossing Components (centered at y = 50.00 mm)
# --------------------------------------------------------------------------
OPTO_XS = [5.40, 10.15, 14.90, 19.65]

# DIP-4 PC817 (pin row spacing 7.62 mm, pin pitch 2.54 mm).
# Rot 0: Pin 1=(x-1.27, y-3.81), Pin 2=(x+1.27, y-3.81), Pin 3=(x+1.27, y+3.81), Pin 4=(x-1.27, y+3.81)
# Rot 180: Pin 1=(x+1.27, y+3.81), Pin 2=(x-1.27, y+3.81), Pin 3=(x-1.27, y-3.81), Pin 4=(x+1.27, y-3.81)
OPTOS = [
    {
        "ref": "U1", "val": "PC817", "x": 5.40, "y": 50.0, "rot": 0,
        "role": "UART A->B",
        "pins": {"1": "U1_A_AN", "2": "A_GP12", "3": "GND_B", "4": "B_GP13"},
    },
    {
        "ref": "U3", "val": "PC817", "x": 10.15, "y": 50.0, "rot": 0,
        "role": "RST A->B",
        "pins": {"1": "U3_A_AN", "2": "GND_A", "3": "GND_B", "4": "U3_B_COL"},
    },
    {
        "ref": "U4", "val": "PC817", "x": 14.90, "y": 50.0, "rot": 180,
        "role": "RST B->A",
        "pins": {"1": "U4_B_AN", "2": "GND_B", "3": "GND_A", "4": "U4_A_COL"},
    },
    {
        "ref": "U2", "val": "PC817", "x": 19.65, "y": 50.0, "rot": 180,
        "role": "UART B->A",
        "pins": {"1": "U2_B_AN", "2": "B_GP12", "3": "GND_A", "4": "A_GP13"},
    },
]

# Direct-mode 1206 series resistors on B.Cu inside each opto span (y = 50.0, rot 90 -> Pad1 top y=48.35, Pad2 bot y=51.65)
# Allows installing R_HS0..3 on B.Cu (or omitting U1..U4) cleanly!
HS_RESISTORS = [
    {"ref": "R_HS0", "val": "220R", "x": 5.40,  "y": 50.0, "layer": "B.Cu", "p1": "A_GP15", "p2": "B_GP12"},
    {"ref": "R_HS1", "val": "220R", "x": 10.15, "y": 50.0, "layer": "B.Cu", "p1": "A_GP12", "p2": "B_GP15"},
    {"ref": "R_HS2", "val": "220R", "x": 14.90, "y": 50.0, "layer": "B.Cu", "p1": "A_GP13", "p2": "B_GP13"},
    {"ref": "R_HS3", "val": "220R", "x": 19.65, "y": 50.0, "layer": "B.Cu", "p1": "A_GP14", "p2": "B_GP14"},
]

# Mode jumpers straddling the moat at left & right edges (1x2, 2.54 mm vertical)
MOAT_JUMPERS = [
    {"ref": "JP_5V",  "val": "5V_BRIDGE",  "x": 1.70,  "y0": 48.73, "p1": "5V_BUS_A", "p2": "5V_BUS_B"},
    {"ref": "JP_GND", "val": "GND_BRIDGE", "x": 23.30, "y0": 48.73, "p1": "GND_A",    "p2": "GND_B"},
]

# --------------------------------------------------------------------------
# Zone A & Zone B Power Selectors, Schottky Diodes, Utility Pads, Proto Grids
# --------------------------------------------------------------------------
# Zone A top row (y = 27.49, 2.54 mm below Mod A mirror row)
# Zone B mirror row (y = 72.51, 2.54 mm above Mod B mirror row)
PWR_HEADERS = [
    {
        "ref": "PWR_A", "val": "PWR_SEL_A", "x0": 4.88, "y": 27.49, "dx": 2.54, "dy": 0.0,
        "nets": ["5V_A", "5V_BUS_A", "DIO_A"], "domain": "A",
    },
    {
        "ref": "PWR_B", "val": "PWR_SEL_B", "x0": 20.12, "y": 72.51, "dx": -2.54, "dy": 0.0,
        "nets": ["5V_B", "5V_BUS_B", "DIO_B"], "domain": "B",
    },
]

# 1N5819 Schottky diodes (2-pin 2.54 mm THT/vertical DO-41 or bent axial, easy to hand-solder)
# Pad 1 = Anode (5V), Pad 2 = Cathode (DIO)
DIODES = [
    {"ref": "D1", "val": "1N5819", "x1": 15.04, "y1": 27.49, "x2": 12.50, "y2": 27.49, "a": "5V_A", "k": "DIO_A", "domain": "A"},
    {"ref": "D2", "val": "1N5819", "x1": 9.96,  "y1": 72.51, "x2": 12.50, "y2": 72.51, "a": "5V_B", "k": "DIO_B", "domain": "B"},
]

# Single utility pads: RUN flywire pads & 3V3 breakout pads
UTIL_PADS = [
    {"ref": "PAD_RUN_A", "val": "RUN_A", "x": 17.58, "y": 27.49, "net": "RUN_A", "domain": "A"},
    {"ref": "PAD_3V3_A", "val": "3V3_A", "x": 20.12, "y": 27.49, "net": "3V3_A", "domain": "A"},
    {"ref": "PAD_RUN_B", "val": "RUN_B", "x": 7.42,  "y": 72.51, "net": "RUN_B", "domain": "B"},
    {"ref": "PAD_3V3_B", "val": "3V3_B", "x": 4.88,  "y": 72.51, "net": "3V3_B", "domain": "B"},
]

# Uncommitted 5 x 3 prototyping grids (2.54 mm pitch, aligned to RP2040-Zero X grid)
# Leaves 4 mm vertical routing highways on left (x=2.6..6.5) and right (x=18.5..22.4),
# and staggered +1.27 mm in Y relative to J_L/J_R so horizontal BUS0..3 traces run dead-center!
PROTO_XS = [7.42, 9.96, 12.50, 15.04, 17.58]
PROTO_A_YS = [30.61, 33.15, 35.69]
PROTO_B_YS = [64.31, 66.85, 69.39]

# --------------------------------------------------------------------------
# Support 1206 Passives (8 resistors at 2.51 mm pitch -> 1.29 mm gaps, plus C_A/C_B)
# Zone A resistors at y = 40.30 (pads at 38.65 and 41.95); C_A horizontal at (12.50, 43.80)
# Zone B resistors at y = 59.70 (pads at 58.05 and 61.35); C_B horizontal at (12.50, 56.20)
# --------------------------------------------------------------------------
PASSIVES_A = [
    {"ref": "R_LED1", "val": "220R",  "x": 3.70,  "y": 41.00, "p1": "3V3_A",  "p2": "U1_A_AN"},
    {"ref": "R_TX1",  "val": "10k",   "x": 6.21,  "y": 41.00, "p1": "3V3_A",  "p2": "A_GP12"},
    {"ref": "R_RST1", "val": "470R",  "x": 8.72,  "y": 41.00, "p1": "A_GP10", "p2": "U3_A_AN"},
    {"ref": "R_PD1",  "val": "10k",   "x": 11.23, "y": 41.00, "p1": "A_GP10", "p2": "GND_A"},
    {"ref": "R_ID_A", "val": "100k",  "x": 13.74, "y": 41.00, "p1": "A_GP11", "p2": "GND_A"},
    {"ref": "R_P2",   "val": "100R",  "x": 16.25, "y": 41.00, "p1": "RUN_A",  "p2": "U4_A_COL"},
    {"ref": "R_CH_A", "val": "10k",   "x": 18.76, "y": 41.00, "p1": "3V3_A",  "p2": "A_GP8"},
    {"ref": "R_PU2",  "val": "1k",    "x": 21.27, "y": 41.00, "p1": "3V3_A",  "p2": "A_GP13"},
    {"ref": "C_A",    "val": "100nF", "x": 12.50, "y": 44.30, "p1": "3V3_A",  "p2": "GND_A", "horiz": True},
]

# Exact 180-deg rotation of Zone A around (12.50, 50.00): x -> 25.0 - x, y -> 100.0 - y
# Also R_ID_B pulls UP to 3V3_B (so A reads 0, B reads 1 on GP11!).
PASSIVES_B = [
    {"ref": "R_LED2", "val": "220R",  "x": 21.30, "y": 59.70, "p1": "3V3_B",  "p2": "U2_B_AN"},
    {"ref": "R_TX2",  "val": "10k",   "x": 18.79, "y": 59.70, "p1": "3V3_B",  "p2": "B_GP12"},
    {"ref": "R_RST2", "val": "470R",  "x": 16.28, "y": 59.70, "p1": "B_GP10", "p2": "U4_B_AN"},
    {"ref": "R_PD2",  "val": "10k",   "x": 13.77, "y": 59.70, "p1": "B_GP10", "p2": "GND_B"},
    {"ref": "R_ID_B", "val": "100k",  "x": 11.26, "y": 59.70, "p1": "B_GP11", "p2": "3V3_B"},
    {"ref": "R_P1",   "val": "100R",  "x": 8.75,  "y": 59.70, "p1": "RUN_B",  "p2": "U3_B_COL"},
    {"ref": "R_CH_B", "val": "10k",   "x": 6.24,  "y": 59.70, "p1": "3V3_B",  "p2": "B_GP8"},
    {"ref": "R_PU1",  "val": "1k",    "x": 3.73,  "y": 59.70, "p1": "3V3_B",  "p2": "B_GP13"},
    {"ref": "C_B",    "val": "100nF", "x": 12.50, "y": 56.35, "p1": "3V3_B",  "p2": "GND_B", "horiz": True},
]


def domain_of_net(net):
    """Return 'A', 'B', or None for strict galvanic isolation verification."""
    if not net:
        return None
    if net.endswith("_A") or net.startswith("A_") or net.startswith("U1_A_") or net.startswith("U3_A_") or net.startswith("U4_A_"):
        return "A"
    if net.endswith("_B") or net.startswith("B_") or net.startswith("U2_B_") or net.startswith("U4_B_") or net.startswith("U3_B_"):
        return "B"
    raise ValueError(f"Unclassified net domain: {net}")
