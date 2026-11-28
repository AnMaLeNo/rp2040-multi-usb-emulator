"""Single source of truth for the stick ("barrette"): geometry and wiring.

Two RP2040-Zero modules, A at the top end and B at the bottom end (turned
half a turn), on a 22.86 x 99.70 mm board with through-hole parts only.
Every function is symmetrical: whatever A can do to B, B can do to A.

Plain data, no KiCad import: build.py draws the board from it and verify.py
checks the finished board against it.

Units: mm. Board frame: origin top-left, x to the right, y down.
Everything sits on one 2.54 mm grid: column c at X(c), row k at Y(k).
"""

PITCH = 2.54
NC = 9                         # columns c0..c8
BOARD_W = NC * PITCH           # 22.86
# B's pins land on the same grid as A's: L = 2 * 1.59 + 38 * 2.54
BOARD_H = 99.70
SYM_K = 38                     # row k of A <-> row SYM_K - k of B


def X(c):
    return 1.27 + c * PITCH


def Y(k):
    return 1.59 + k * PITCH


def sym(c, k):
    """Half-turn image of grid position (c, k) about the board centre."""
    return (NC - 1 - c, SYM_K - k)


# --------------------------------------------------------------------------
# RP2040-Zero module (same data as the carrier board)
# --------------------------------------------------------------------------
MOD_W, MOD_H = 18.0, 23.5
COL_L_X, COL_R_X = 1.38, 16.62
ROW0_Y = 1.59
ROW_LAST_Y = ROW0_Y + 8 * PITCH
LEFT_PINS = ["5V", "GND", "3V3", "GP29", "GP28", "GP27", "GP26", "GP15", "GP14"]
RIGHT_PINS = ["GP0", "GP1", "GP2", "GP3", "GP4", "GP5", "GP6", "GP7", "GP8"]
BOTTOM_PINS = ["GP13", "GP12", "GP11", "GP10", "GP9"]
BOTTOM_X0 = COL_L_X + PITCH
MIRROR_L_X = COL_L_X - PITCH
MIRROR_R_X = COL_R_X + PITCH
MIRROR_B_Y = ROW_LAST_Y + PITCH
GPIOS = ["GP%d" % i for i in list(range(16)) + [26, 27, 28, 29]]


def module_pads():
    """-> list of (name, x, y, is_mirror) in the module frame."""
    out = []
    for i, n in enumerate(LEFT_PINS):
        y = ROW0_Y + i * PITCH
        out += [(n, COL_L_X, y, False), (n, MIRROR_L_X, y, True)]
    for i, n in enumerate(RIGHT_PINS):
        y = ROW0_Y + i * PITCH
        out += [(n, COL_R_X, y, False), (n, MIRROR_R_X, y, True)]
    for i, n in enumerate(BOTTOM_PINS):
        x = BOTTOM_X0 + i * PITCH
        out += [(n, x, ROW_LAST_Y, False), (n, x, MIRROR_B_Y, True)]
    return out


# Module frame origin (top-left corner, USB-C edge up) and rotation.
# A: left column on c1, flush with the top edge. B: A turned half a turn.
MOD_X0 = X(1) - COL_L_X        # 2.43
SLOTS = {
    "A": (MOD_X0, 0.0, 0),
    "B": (BOARD_W - MOD_X0, BOARD_H, 180),
}


def other(m):
    return "B" if m == "A" else "A"


def pin_net(m, pin):
    if pin == "GND":
        return "GND"
    if pin in ("5V", "3V3"):
        return "%s_%s" % (m, pin)
    return "%s_%s" % (m, pin)


# --------------------------------------------------------------------------
# Single holes in the middle of the board: (c, k) -> net (None: no net)
# --------------------------------------------------------------------------
# Link field: a checkerboard of A and B pins (A at each square's top-left), so a
# jumper cap between any two neighbours always joins an A pin to a B pin.
# One 2x2 square per pair of GPIOs (n, n+1), labelled n:
#     A n    B n          horizontal caps: A n - B n, A n+1 - B n+1 (direct)
#     B n+1  A n+1        vertical caps:   A n - B n+1, B n - A n+1 (crossed)
# "Crossed" swaps TX and RX: GP0/1, 4/5, 8/9, 12/13 are UART TX/RX pairs.
# GP26..29 have no square: the bus rows below already join A and B on them
# (two caps through the bus line).
FIELD_PAIRS = [0, 2, 4, 6, 8, 10, 12, 14]
FIELD_COLS = [1, 3, 5]
FIELD_ROW0 = 18


def field_squares():
    """-> [(n, c, k)]: pair n's square has its top-left hole at (c, k)."""
    out = []
    for i, n in enumerate(FIELD_PAIRS):
        out.append((n, FIELD_COLS[i % 3], FIELD_ROW0 + 2 * (i // 3)))
    return out


# Bus between modules and between sticks: S0..S3 and VB (shared 5 V).
# Rows [A pin | bus line | B pin]; a cap puts a module on the line.
BUS_ROW0 = 12
BUS_ROWS = [("S0", "GP26"), ("S1", "GP27"), ("S2", "GP28"), ("S3", "GP29")]
# The 5 V bus row [A 5V | VB | B 5V] stands apart (columns 5-7, beside the
# edge's VB hole) with empty holes around it: no cap position joins a 5 V
# hole to a GPIO.
VB_ROW = (5, BUS_ROW0 + 4)
# The same lines on both long edges, 1.27 mm from the edge: two sticks laid
# side by side have these rows 2.54 mm apart and join with jumper caps.
EDGE_ROW0 = 11
EDGE_NETS = ["GND", "S0", "S1", "S2", "S3", "VB", "GND"]

# Prototyping: free holes, a ground rail and a 3.3 V rail fed by a cap from
# A's or B's regulator (never both).
# Rows are laid out so that no cap position joins a supply to a GPIO: empty
# rows 11, 17 and 24 separate the control row, the bus, the field and the
# 3.3 V rail.
PROTO_FREE = [(c, 26) for c in range(1, 8)]
P3V3_RAIL_K = 25
GND_RAIL_K = 27

# Reset of a module by the other one: the other module's GP7 drives the LED
# of an optocoupler (PC817 or similar, DIP-4) through a jumper cap (EN) and a
# resistor; the transistor side pulls RUN low. RUN is a wire pad: solder a
# wire to the module's RESET button (the side that is not ground).
# Control row of A, row 10 (B: its half-turn image, row 28):
#   c1 RUN pad of A    c4 GP7 of B    c5 EN node (cap c4-c5 = enable)
CTRL_PIN = "GP7"
CTRL_K = 10
CTRL_RUN_C = 1
CTRL_DRV_C = 4
CTRL_EN_C = 5
# Under each module (module frame is not used here: grid positions of A,
# B's are the half-turn images): optocoupler pin 1 and resistor pin 1.
OPTO_PIN1 = (2, 3)            # pins 1,2 down column c2, pins 4,3 on c5
RES_PIN1 = (2, 6)             # horizontal, 10.16 mm: pin 2 on c6


def holes():
    """-> [(c, k, net, ref)] for every single hole outside the modules."""
    out = []
    for (n, c, k) in field_squares():
        out += [(c, k, "A_GP%d" % n, "L%dA" % n),
                (c + 1, k, "B_GP%d" % n, "L%dB" % n),
                (c, k + 1, "B_GP%d" % (n + 1), "L%dB" % (n + 1)),
                (c + 1, k + 1, "A_GP%d" % (n + 1), "L%dA" % (n + 1))]
    for i, (line, pin) in enumerate(BUS_ROWS):
        k = BUS_ROW0 + i
        out += [(1, k, pin_net("A", pin), "BUS_%s_A" % line),
                (2, k, line, "BUS_%s" % line),
                (3, k, pin_net("B", pin), "BUS_%s_B" % line)]
    c, k = VB_ROW
    out += [(c, k, "A_5V", "BUS_VB_A"), (c + 1, k, "VB", "BUS_VB"),
            (c + 2, k, "B_5V", "BUS_VB_B")]
    for i, n in enumerate(EDGE_NETS):
        k = EDGE_ROW0 + i
        out += [(0, k, n, "EDGE_L%d" % i), (NC - 1, k, n, "EDGE_R%d" % i)]
    for (c, k) in PROTO_FREE:
        out.append((c, k, None, "P%d_%d" % (c, k)))
    for c in range(1, 8):
        out.append((c, GND_RAIL_K, "GND", "PG%d" % c))
        net = "A_3V3" if c == 1 else ("B_3V3" if c == 7 else "P3V3")
        out.append((c, P3V3_RAIL_K, net, "PV%d" % c))
    for m in ("A", "B"):
        cells = [(CTRL_RUN_C, CTRL_K, "%s_RUN" % m, "RUN_%s" % m),
                 (CTRL_DRV_C, CTRL_K, "%s_%s" % (other(m), CTRL_PIN), "EN_%s_IN" % m),
                 (CTRL_EN_C, CTRL_K, "R%s_EN" % m, "EN_%s" % m)]
        for (c, k, net, ref) in cells:
            if m == "B":
                c, k = sym(c, k)
            out.append((c, k, net, ref))
    return out


def opto_parts(m):
    """-> [(kind, ref, pin1 (c, k), rot, {pad: net})] under module m."""
    o, r = OPTO_PIN1, RES_PIN1
    rot = 0
    if m == "B":
        o, r, rot = sym(*o), sym(*r), 180
    return [("opto", "U_%s" % m, o, rot,
             {"1": "R%s_LED" % m, "2": "GND", "3": "GND", "4": "%s_RUN" % m}),
            ("res", "R_%s" % m, r, rot,
             {"1": "R%s_EN" % m, "2": "R%s_LED" % m})]


# --------------------------------------------------------------------------
# Copper rules (JLCPCB capabilities page, 2026-11). 1.5 mm pads
# leave 1.04 mm between holes: three 0.15 mm tracks with 0.13 mm gaps.
# --------------------------------------------------------------------------
PAD_D, DRILL = 1.5, 1.0
W_SIG = 0.15
W_MIN = 0.15
W_PWR = 0.3
CLEARANCE = 0.11               # JLCPCB: 0.10 mm minimum (2-layer, 1 oz)
# The autorouter is given a little more: its 45-degree corners come out up to
# 0.02 mm closer than the clearance it was told.
CLEARANCE_ROUTER = 0.1443
VIA_VIA_ROUTER = 0.21
HOLE_TO_HOLE = 0.25           # JLCPCB: vias 0.2 mm, pad holes 0.45 mm
WIRE_VIA_ROUTER = 0.15
VIA_D, VIA_DRILL = 0.6, 0.3
EDGE_CLEARANCE = 0.4          # V-cut: copper at least 0.4 mm from the cut
