"""Single source of truth for the carrier board: geometry and wiring.

Everything here is plain data (no KiCad import) so that build.py (which draws
the board) and verify.py (which checks the finished board) read the same
intent from one place.

Units are millimetres. Board frame: origin at the top-left corner of the PCB,
x to the right, y down (as on screen in KiCad).
"""

# --------------------------------------------------------------------------
# Board
# --------------------------------------------------------------------------
BOARD_W = 94.0
BOARD_H = 100.0
DX = BOARD_W - 88.0 - 0.285   # right-hand parts move with the wider slots (v1.0: 88)
CORNER_R = 2.0
MOUNT_HOLES = [(3.0, 3.0), (BOARD_W - 3.0, 3.0),
               (3.0, BOARD_H - 3.0), (BOARD_W - 3.0, BOARD_H - 3.0)]

# --------------------------------------------------------------------------
# RP2040-Zero module (Waveshare drawing + STEP model, checked against the
# user's photo of a clone): 18.0 x 23.5 mm, 2.54 mm pitch.
# Module frame: origin at the module's top-left corner, USB-C edge up.
# --------------------------------------------------------------------------
MOD_W, MOD_H = 18.0, 23.5
PITCH = 2.54
COL_L_X, COL_R_X = 1.38, 16.62
ROW0_Y = 1.59
ROW_LAST_Y = ROW0_Y + 8 * PITCH          # 21.91, also the bottom row
LEFT_PINS = ["5V", "GND", "3V3", "GP29", "GP28", "GP27", "GP26", "GP15", "GP14"]
RIGHT_PINS = ["GP0", "GP1", "GP2", "GP3", "GP4", "GP5", "GP6", "GP7", "GP8"]
BOTTOM_PINS = ["GP13", "GP12", "GP11", "GP10", "GP9"]   # left -> right
BOTTOM_X0 = COL_L_X + PITCH               # 3.92

# "Mirror" pads: a second hole next to every module pin, wired 1:1, so each
# signal stays reachable (probe, jumper wire, extra connector) while the
# module is plugged in.
MIRROR_L_X = COL_L_X - PITCH              # -1.16
MIRROR_R_X = COL_R_X + PITCH              # 19.16
MIRROR_B_Y = ROW_LAST_Y + PITCH           # 24.45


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


# --------------------------------------------------------------------------
# Slots: (origin x, origin y, rotation in degrees CCW) of the module frame.
# The modules sit 0.5 mm inside the board edge; their USB-C overhangs it.
# --------------------------------------------------------------------------
EDGE_INSET = 0.5
SLOT_PITCH = 16.5 * PITCH    # 41.91: module + mirror holes + USB strip + VBUS switch
SLOTS = {
    "T1": (10.0, EDGE_INSET, 0),
    "T2": (10.0 + SLOT_PITCH, EDGE_INSET, 0),
    "T3": (BOARD_W - 10.0, BOARD_H - EDGE_INSET, 180),
    "T4": (BOARD_W - 10.0 - SLOT_PITCH, BOARD_H - EDGE_INSET, 180),
    # (T3/T4 are T1/T2 turned half a turn; BOARD_W - 10 keeps the right
    # margin of the bottom row equal to the left margin of the top row)
    "H": (EDGE_INSET, 53.9, 90),
}
TARGETS = ["T1", "T2", "T3", "T4"]
HUB = "H"

# --------------------------------------------------------------------------
# Wiring
# --------------------------------------------------------------------------
# Star links: hub group k (GP4k..GP4k+3) <-> target T(k+1).
# Chosen so that hardware SPI works on both ends (hub = master on SPI0/SPI1,
# target = slave on SPI1); UART / I2C / anything else through PIO.
#   hub GP4k+0 (SPI RX  / MISO) <- target GP15 (SPI1 TX)
#   hub GP4k+1 (SPI CSn)        -> target GP13 (SPI1 CSn)
#   hub GP4k+2 (SPI SCK)        -> target GP14 (SPI1 SCK)
#   hub GP4k+3 (SPI TX  / MOSI) -> target GP12 (SPI1 RX)
LINK_TARGET_PINS = ["GP15", "GP13", "GP14", "GP12"]   # for hub offset 0,1,2,3


def link_net(k, j):
    return "H_GP%d" % (4 * k + j)


# Shared bus: 4 lines common to every slot.
#   BUS0: targets GP8,  hub GP26   (I2C SDA on both sides)
#   BUS1: targets GP9,  hub GP27   (I2C SCL)
#   BUS2: targets GP10, hub GP28   (I2C SDA)
#   BUS3: targets GP11, hub GP29   (I2C SCL)
BUS_TARGET_PINS = ["GP8", "GP9", "GP10", "GP11"]
BUS_HUB_PINS = ["GP26", "GP27", "GP28", "GP29"]

# Auxiliary (PIO-USB) port of each slot: D+, D-, 1.5k pull-up enable.
AUX_PINS = {
    "T": ("GP0", "GP1", "GP2"),       # Pico-PIO-USB default: DP=0, DM=DP+1
    "H": ("GP28", "GP29", "GP27"),    # shared with BUS2/BUS3/BUS1
}
# Targets only: GP3 high = 5 V on the auxiliary port (high-side switch), so
# that firmware can power-cycle a real device plugged into it. The hub has no
# free pin left for this.
VBUS_EN_PIN = "GP3"

# What is left for the user on each target (all on the mirror holes).
FREE_TARGET_PINS = ["GP4", "GP5", "GP6", "GP7", "GP26", "GP27", "GP28", "GP29"]

# Series elements ("bridged" solder jumpers that also take an 0603 part):
# target: every link and bus pin; hub: the four bus pins.
# Order below = physical order along the jumper row of a target slot
# (module-frame x of each jumper).
TARGET_JUMPERS = [  # (pin, x in module frame)
    ("GP14", MIRROR_L_X), ("GP15", COL_L_X),
    ("GP13", BOTTOM_X0), ("GP12", BOTTOM_X0 + PITCH),
    ("GP11", BOTTOM_X0 + 2 * PITCH), ("GP10", BOTTOM_X0 + 3 * PITCH),
    ("GP9", BOTTOM_X0 + 4 * PITCH), ("GP8", COL_R_X),
]
TARGET_JUMPER_Y = 27.2      # module frame, centre of the jumper row
HUB_JUMPER_X = -3.71        # module frame, centre of the hub's bus jumpers


def pin_net(slot, pin):
    """Net on the module pin itself."""
    if pin == "GND":
        return "GND"
    return "%s_%s" % (slot, pin)


def far_net(slot, pin):
    """Net on the far side of the series jumper of (slot, pin), or None."""
    if slot == HUB:
        if pin in BUS_HUB_PINS:
            return "BUS%d" % BUS_HUB_PINS.index(pin)
        return None
    k = TARGETS.index(slot)
    if pin in LINK_TARGET_PINS:
        return link_net(k, LINK_TARGET_PINS.index(pin))
    if pin in BUS_TARGET_PINS:
        return "BUS%d" % BUS_TARGET_PINS.index(pin)
    return None


def hub_pin_net(pin):
    """Hub link pins have no jumper: the pin net *is* the link net."""
    return pin_net(HUB, pin)


# --------------------------------------------------------------------------
# Auxiliary USB strip. Strip frame = native frame of the USB-C footprint
# (HRO TYPE-C-31-M-12): receptacle opening towards +y, pads at y = -4.045,
# everything else stacked towards -y. Board edge at y = +2.9.
# --------------------------------------------------------------------------
USB_EDGE_Y = 2.9
# target strips, in the module frame: 1.6 mm left of the middle between this
# module's mirror column and the next one's, to make room for the switch
STRIP_X = (MIRROR_R_X + SLOT_PITCH + MIRROR_L_X) / 2 - 1.6      # 28.355
STRIP_IN_SLOT = (STRIP_X, 2.4, 180)
HUB_STRIP = (USB_EDGE_Y, 65.0, 270)       # hub strip, in the board frame
PWR_DX_HUB = -1.27                        # hub selector shifted along its strip

# VBUS switch of a target, in the module frame: a column between the strip
# and the next slot's mirror holes. Q1 = P-MOSFET (5 V -> port), Q2 = N-MOSFET
# driving Q1's gate from GP3. JP_BYP (open) bypasses Q1 when it is not fitted.
SW_X = STRIP_X + 7.65                     # 36.005
SW_PARTS = {          # ref suffix: (dx from SW_X, y, rotation)
    "Q1": (0.0, 8.3, 90),
    "RG": (0.0, 11.75, 0),
    "Q2": (0.0, 14.9, 90),
    "RPD": (0.0, 18.0, 0),
    "BYP": (1.0, 21.6, 0),    # low down: the corner mounting holes are near the top
}
# labels of the left mirror column (written vertically, between that column
# and the switch of the slot on its left)
MIRROR_L_LABEL_X = MIRROR_L_X - 1.55

# Hard reset of a target by the hub. RUN is not on the module's pins: a wire
# goes from the RESET button (RUN side) to the RUN pad. Bridging RSTEN lets
# the hub's link line +0 (normally SPI MISO <- target GP15) drive a 2N7002
# that pulls RUN low. Module frame; the block sits in the free margin of the
# slot (left of T1/T3, right of the switch for T2/T4).
RST_BLOCK_X = {"T1": -6.5, "T3": -6.5, "T2": 40.2, "T4": 40.2}
RST_PARTS = {"EN": (15.6, 0), "Q": (19.1, 90), "R": (23.6, 0)}   # (y, rotation)
RUN_PAD = (21.7, 24.0)        # wire landing pad, between the mirror column and the strip

# Prototyping area (board frame): 9 x 5 holes at 2.54 mm, top row GND,
# bottom row the hub's 3V3, the 27 holes in between free.
# (kept left of x ~80 so that the hub -> T3 link can come down beside it)
PROTO_X0, PROTO_Y0 = 58.0, 55.6
PROTO_COLS, PROTO_ROWS = 9, 5

# --------------------------------------------------------------------------
# Central parts (board frame)
# --------------------------------------------------------------------------
JBUS_Y = 50.0
JBUS_X0 = 56.5 + DX / 2                   # GND, BUS0..3, 3V3(hub)
J5V_POS = (82.0 + DX, 52.5)               # pin 1 (5V_BUS); pin 2 (GND) above
C_BULK_POS = (76.6 + DX, 38.0)
# hand-routed 5 V spine (back layer)
TRUNK_Y_TOP = 26.6
TRUNK_X_RIGHT = 79.2 + DX
TRUNK_Y_BOTTOM = 70.45

# --------------------------------------------------------------------------
# Design rules (JLCPCB standard 2-layer service, comfortable margins)
# --------------------------------------------------------------------------
W_SIG = 0.2
W_MIN = 0.15         # narrowest track accepted anywhere
W_STUB = 0.25
W_PWR = 0.5          # hand-routed power
W_PWR_AUTO = 0.4     # autorouted power
W_TRUNK = 0.8        # shared 5 V spine
CLEARANCE = 0.2
VIA_D, VIA_DRILL = 0.6, 0.3
