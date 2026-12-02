"""Place dowsy_node.kicad_pcb from the schematic, with KiCad's own pcbnew API.

Run with KiCad's bundled Python (it ships pcbnew):

    $KPY pcb_layout.py        # then $KPY route.py

Rebuilds the board from scratch each run. Footprints come from the netlist that
kicad-cli exports from dowsy_node.kicad_sch, so they stay linked to their
symbols ("Update PCB from Schematic" works in the GUI). Then: placement, the
hand-routed boost hot loop (locked, so the autorouter keeps it), outline,
mounting holes, antenna keep-out and silkscreen. route.py routes the rest with
Freerouting and pours GND.

Board: 103 x 50 mm, origin (100, 100). Functional blocks sit by the connector
they serve, everything else in aligned rows (0805 parts horizontal, ~4.5 mm
pitch), and every part carries its reference and value on the silkscreen:
  - top edge:     J7 relay out, J3, J4 probe jacks (6P4C, opening outwards,
                  front overhanging the edge) and J5 DS18B20, each with its
                  parts in a row below
  - left edge:    U4 ESP32-C3-WROOM-02, antenna overhanging the board (Espressif's
                  preferred placement); 3V3 regulator and decoupling under it
  - middle:       sensing dividers, sensor switch and the 5.1 V boost
  - bottom edge:  J1 solar and J2 battery at the left end, the charger above
                  them, J2's NTC, fuse, FET and bulk caps in a row to its right,
                  the LEDs; the E220's SMA at the right end, its whip lying left
                  along the edge outside the board (x ~130-181), so the
                  terminals stay left of it
  - right:        J8 programming header, RESET/BOOT buttons, EN/BOOT/LED parts;
                  the E220 radio in its own strip at the right edge
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from netlist import _find, _sexp  # noqa: E402
from parts import ANTENNA_KEEPOUT, HOLES, PARTS, POWER_NETS, H, W, X0, Y0, short_value  # noqa: E402

KICAD = "/Applications/KiCad/KiCad.app/Contents"
KICAD_CLI = f"{KICAD}/MacOS/kicad-cli"
FP_LIBS = {"jlcpcb": os.path.join(HERE, "lib/jlcpcb/jlcpcb.pretty"),
           "dowsy": os.path.join(HERE, "lib/dowsy/dowsy.pretty")}
FP_SHARE = f"{KICAD}/SharedSupport/footprints"
LOGO = "Logo_StarstuckLab_7.5mm"

BOARD = os.path.join(HERE, "dowsy_node.kicad_pcb")
PROJECT = os.path.join(HERE, "dowsy_node.kicad_pro")

LOOP, SIGNAL = 0.6, 0.25          # hand-routed boost loop / feedback widths, mm
VIA_D, VIA_DRILL = 0.8, 0.3       # 0.25 mm annular ring: the JLC rule kifab set

mm = pcbnew.FromMM


def V(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


# ---------------------------------------------------------------- project settings
def project_settings():
    """Net classes (power nets 0.5 mm) and dowsy_boost's DRC severities."""
    pro = json.load(open(PROJECT))
    base = {"bus_width": 12, "clearance": 0.2, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.2, "line_style": 0, "microvia_diameter": 0.3, "microvia_drill": 0.1,
            "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)",
            "tuning_profile": "", "via_diameter": VIA_D, "via_drill": VIA_DRILL, "wire_width": 6}
    pro["net_settings"] = {
        "classes": [dict(base, name="Default", priority=2147483647, track_width=0.25),
                    dict(base, name="Power", priority=0, track_width=0.5)],
        "meta": {"version": 5},
        "net_colors": None,
        "netclass_assignments": None,
        # KiCad names schematic nets "/VBAT"; GND is a power symbol, so plain "GND".
        "netclass_patterns": [{"netclass": "Power", "pattern": p}
                              for n in POWER_NETS for p in ((n,) if n == "GND" else (n, f"/{n}"))],
    }
    ds = pro.setdefault("board", {}).setdefault("design_settings", {})
    ds.setdefault("rule_severities", {}).update({
        "silk_over_copper": "ignore",          # JLC strips silkscreen from pads
        "silk_edge_clearance": "warning",
        "lib_footprint_mismatch": "ignore",    # vendored JLC footprints carry easyeda timestamps
        "lib_footprint_issues": "ignore",      # KiCad-library footprints are not in a project table
        # Thermal-spoke counts vary with each Freerouting run (a spoke landing on a
        # pour island that the pad itself ties to GND). Connectivity is what
        # matters, and DRC's unconnected-items check still guarantees it.
        "starved_thermal": "ignore",
    })
    json.dump(pro, open(PROJECT, "w"), indent=2)


# ---------------------------------------------------------------- netlist
def read_netlist():
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "n.net")
        subprocess.run([KICAD_CLI, "sch", "export", "netlist", "-o", out,
                        os.path.join(HERE, "dowsy_node.kicad_sch")],
                       check=True, capture_output=True)
        root = _sexp(open(out).read())
    comps = {}
    for c in _find(_find(root, "components")[0], "comp"):
        ref = _find(c, "ref")[0][1]
        fields = {}
        for f in _find(_find(c, "fields")[0], "field") if _find(c, "fields") else []:
            name = _find(f, "name")[0][1]
            fields[name] = f[-1] if isinstance(f[-1], str) else ""
        comps[ref] = dict(
            value=_find(c, "value")[0][1],
            footprint=_find(c, "footprint")[0][1],
            tstamp=_find(c, "tstamps")[0][1],
            fields=fields,
            props={_find(pr, "name")[0][1] for pr in _find(c, "property")},
        )
    nets = {}
    for n in _find(_find(root, "nets")[0], "net"):
        name = _find(n, "name")[0][1]
        nets[name] = [(_find(x, "ref")[0][1], _find(x, "pin")[0][1]) for x in _find(n, "node")]
    return comps, nets


project_settings()
comps, nets = read_netlist()
io = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP)


def load_fp(lib, name):
    return io.FootprintLoad(FP_LIBS.get(lib, f"{FP_SHARE}/{lib}.pretty"), name)


loaded = {ref: load_fp(*c["footprint"].split(":")) for ref, c in comps.items()}

# Start from the empty board (layers, stackup, setup) rather than clearing the
# old one: removing footprints from a loaded board breaks pcbnew's SWIG types.
# Copy it into place first so LoadBoard picks up dowsy_node.kicad_pro.
shutil.copyfile(os.path.join(HERE, "layout", "empty_board.kicad_pcb"), BOARD)
board = pcbnew.LoadBoard(BOARD)

netinfo = {}
for name in nets:
    ni = pcbnew.NETINFO_ITEM(board, name)  # keep KiCad's name ("/VBAT") for parity
    board.Add(ni)
    netinfo[name.lstrip("/")] = ni

fps = {}
for ref, c in comps.items():
    lib, name = c["footprint"].split(":")
    fp = loaded[ref]
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    fp.SetReference(ref)
    fp.SetValue(c["value"])
    fp.SetPath(pcbnew.KIID_PATH(f"/{c['tstamp']}"))
    attrs = fp.GetAttributes()
    if "dnp" in c["props"]:
        attrs |= pcbnew.FP_DNP
    if "exclude_from_bom" in c["props"]:
        attrs |= pcbnew.FP_EXCLUDE_FROM_BOM
    if "exclude_from_pos_files" in c["props"] or ref.startswith("TP"):
        attrs |= pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_EXCLUDE_FROM_BOM
    fp.SetAttributes(attrs)
    for k, v in c["fields"].items():
        if k in ("LCSC Part", "MPN") and v:
            # KiCad 10's FOOTPRINT.SetField only updates an existing field.
            f = pcbnew.PCB_FIELD(fp, pcbnew.FIELD_T_USER, k)
            f.SetText(v)
            f.SetLayer(pcbnew.F_Fab)
            f.SetVisible(False)
            fp.Add(f)
    board.Add(fp)
    fps[ref] = fp

for name, nodes in nets.items():
    for ref, pin in nodes:
        if ref in fps and name.lstrip("/") in netinfo:
            for pad in fps[ref].Pads():   # every pad with that number (U4's GND grid is nine "19"s)
                if pad.GetNumber() == pin:
                    pad.SetNet(netinfo[name.lstrip("/")])


# ---------------------------------------------------------------- placement
def place(ref, x, y, rot=0):
    fp = fps[ref]
    fp.SetPosition(V(x, y))
    fp.SetOrientationDegrees(rot)


def P(ref, pin):
    """Centre of a pad, in mm."""
    p = fps[ref].FindPadByNumber(pin).GetPosition()
    return (pcbnew.ToMM(p.x), pcbnew.ToMM(p.y))


# Each part: (x, y, rotation, label side). Label sides: "NS" reference above,
# value below; "N"/"S" both above/below; "E"/"W" both to the right/left;
# "N2"/"S2" reference and value on one line above/below; None = placed by hand.
LABEL = {}


def put(ref, x, y, rot=0, label="NS"):
    place(ref, x, y, rot)
    LABEL[ref] = label


def row(y, items, rot=0, label="NS"):
    """Parts in an aligned row: [(ref, x), ...], same rotation and label side."""
    for ref, x in items:
        put(ref, x, y, rot, label)


# ESP32 module: rotated 90 so the antenna points left (-x). Its footprint y =
# -7.0 (the end of the pad field) sits on the left board edge, so the antenna
# strip (footprint y < -7.4) overhangs the board.
put("U4", X0 + 7.0, 124.0, 90, label=None)

# Top edge: probe and temperature connectors, each with its parts in a row below.
# Probe jacks: rotated so the plug opening faces the top edge. The mouth is at
# the footprint's -x end, beyond the locating pegs (pads 5, 6); the contacts
# are at the back. Rev C fixes rev B, which had them 180 degrees round with
# the mouth facing into the board. The footprint's silk panel line (x = -7.13)
# sits on the board edge, so the mouth overhangs by 1.3 mm and a plug goes
# straight in from outside.
JACK_PANEL = 7.13
JACK_Y = Y0 + JACK_PANEL
put("J3", 131.8, JACK_Y, 270, "S2")
put("J4", 148.3, JACK_Y, 270, "S2")
put("J5", 159.7, 103.2, 0, "S2")
# The jacks reach 12.6 mm into the board, so the probe resistors stand upright
# with their labels beside them (a ~3 mm row instead of ~6.5 mm).
row(116.2, [("R14", 125.3), ("R16", 130.8), ("R17", 136.3),      # probe A: TRIG 1k, ECHO divider
            ("R15", 142.3), ("R18", 147.8), ("R19", 153.3)],     # probe B
    rot=90, label="E")
row(116.5, [("R20", 161.5)])                                    # DS18B20 pull-up
# Relay output top left (rev B's AUX spot), on the cable wall with the probe
# jacks and the antenna, next to the ESP32's IO4: J7, then its gate
# pull-down, FET and flyback diode in a row under it.
put("J7", 110.4, 103.2, 0, "S2")
row(111.0, [("R21", 103.0), ("Q3", 107.5), ("D3", 113.2)])
# IO2's strapping pull-up (also holds the radio's M0/M1 high in sleep).
put("R9", 118.3, 111.0, 0, "E")

# Middle: sensing dividers, sensor switch, 5.1 V boost.
row(121.0, [("R22", 118.5), ("R23", 123.0), ("C15", 127.5)])     # VBAT/2
row(126.4, [("Q2", 118.5), ("R10", 123.5), ("R11", 128.0), ("C10", 132.5),
            ("JP1", 137.0)])                                    # 0 R boost bypass, not fitted

# Boost core around U5 at (UX, UY): the dowsy_boost loop, opened up for 0805
# parts and labels. L1 left of U5 on the SW pin's line; D2 under U5 with its
# anode under SW; C12/C13 upright, V5 pads in line with D2's cathode and GND
# pads facing U5.GND (review M2: the hot loop closes on top copper).
UX, UY = 149.5, 127.0
put("U5", UX, UY, 0, label=None)
put("C11", UX + 1.0, UY - 3.7, 0, "N")       # pad 1 (VSW) straight above U5.IN, 1.4 mm from it
put("L1", UX - 6.0, UY + 1.15, 0, "N")       # pad 2 (SW) level with U5.SW; room for U5's label
put("D2", UX + 0.75, UY + 4.6, 180, "S")     # anode (pad 2) under U5.SW
put("C12", UX + 5.2, UY + 3.6, 90, "S")      # pad 1 (V5) down, pad 2 (GND) up
put("C13", UX + 10.4, UY + 3.6, 90, "S")
put("R13", UX + 5.2, UY - 1.0, 90, "E")      # pad 1 (FB) on U5's centre line
put("R12", UX + 10.4, UY - 1.0, 270, "E")    # pad 2 (FB) on U5's centre line

# Right edge: programming header, buttons, EN/BOOT/status parts.
put("J8", 177.0, 112.5, 0, "S")
put("SW1", 168.0, 115.0, 0, "N2")
put("SW2", 168.0, 124.5, 0, "N2")
row(133.5, [("U3", 163.5), ("R5", 168.5), ("R6", 173.0)])                 # supervisor, EN pull-up, BOOT pull-up
row(139.0, [("R8", 168.0), ("R7", 172.5)])                                # status LED resistor (over LED2 anode), IO8 pull-up
# Both LEDs together in the bottom-right corner (Anish, 2026-12-02): CHRG with
# its resistor R4, then STAT. Fit different colours to tell them apart. Both
# turned 180 (anode, pad 2, on the left): LED1's anode faces R4 and its cathode
# is free for CHRG_N from U1; LED2's anode sits under R8, its cathode under R7.
row(146.0, [("R4", 160.5)])
row(146.0, [("LED1", 165.5), ("LED2", 170.5)], rot=180)

# Rev C strip (x > 180): the E220 LoRa module as drawn (rotated 0), its SMA
# jack out of the bottom edge. In the box the right-angle whip lies flat and
# runs left along the bottom edge, about 11-21 mm out, from x ~181 to ~130:
# clear of the probe jacks (top edge) and left of it the screw terminals.
# Its board edge sits 0.5 mm inside ours; the SMA overhangs by 12.5 mm. Pins
# 1-7 face up the board at y = 115; its decoupling sits above VCC/GND (pins 6,
# 7), the top-right mounting hole beyond.
put("U6", 199.62, 115.0, 0, label=None)
row(110.5, [("C14", 185.5), ("C16", 194.0)], label="N2")   # 100n nearest VCC (pin 6)


# Bottom left, under the module: U4's EN cap and 3V3 decoupling.
row(137.0, [("C9", 102.3), ("C7", 107.0), ("C8", 111.7)])   # EN cap right under U4's EN pin (Espressif); 3V3 bulk + 100n
# The LDO has no connector to sit by, so it takes the middle of the bottom,
# behind the whip, between the charger and the LEDs.
row(139.0, [("U2", 146.8), ("C6", 151.6), ("C5", 156.6)])   # LDO with its output and input caps

# Bottom left: the two screw terminals, left of the whip's tip (x ~130) so
# their wires leave the edge clear of it. Solar J1 under the charger's input
# diodes, battery J2 beside it.
put("J1", 112.0, 146.0, 0, "N2")
row(132.0, [("R1", 126.5), ("R2", 131.0), ("R3", 135.5), ("C1", 140.0)])
put("D1", 118.7, 139.0, 180, "N")            # cathode (pad 1) right, towards the charger
put("DZ1", 126.4, 139.0, 180, "N")
put("U1", 134.5, 139.0, 90, "NS")
row(139.0, [("C2", 141.4)])

# Battery J2 with, in a row along the edge to its right, the charger's
# temperature NTC (RT1 must sense the cell, so it sits right beside J2), the
# fuse, reverse-polarity FET and bulk caps.
put("J2", 121.5, 146.0, 0, "N2")
row(146.5, [("RT1", 128.0), ("F1", 133.0), ("Q1", 138.5), ("C3", 144.0), ("C4", 149.5)])

for j in ("J3", "J4"):   # pegs toward the edge, contacts behind them: the mouth faces out
    assert P(j, "5")[1] < P(j, "1")[1] < P(j, "2")[1] and P(j, "5")[1] - 1.55 >= Y0 + 0.5
assert P("D2", "1")[0] > P("D2", "2")[0] and P("C12", "1")[1] > P("C12", "2")[1]
assert P("R13", "1")[1] > P("R13", "2")[1] and P("R12", "2")[1] > P("R12", "1")[1]
assert abs(P("L1", "2")[1] - P("U5", "1")[1]) < 1e-6 and abs(P("D2", "2")[0] - P("U5", "1")[0]) < 1e-6
assert abs(P("C11", "1")[0] - P("U5", "5")[0]) < 1e-6
assert abs(P("R13", "1")[1] - UY) < 1e-6 and abs(P("R12", "2")[1] - UY) < 1e-6
assert abs(P("C12", "1")[1] - P("D2", "1")[1]) < 1e-6

missing = set(fps) - set(LABEL)
assert not missing, f"unplaced: {sorted(missing)}"

# Module edge on the board edge: pin 1 pad clear of the edge.
assert abs(fps["U4"].GetPosition().x - mm(X0 + 7.0)) == 0


# ---------------------------------------------------------------- hand-routed hot loop
def track(net, width, *pts, layer=pcbnew.F_Cu):
    for a, b in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(V(*a))
        t.SetEnd(V(*b))
        t.SetWidth(mm(width))
        t.SetLayer(layer)
        t.SetNet(netinfo[net])
        t.SetLocked(True)
        board.Add(t)


def via(net, x, y, locked=True):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(V(x, y))
    v.SetWidth(mm(VIA_D))
    v.SetDrill(mm(VIA_DRILL))
    v.SetNet(netinfo[net])
    v.SetLocked(locked)
    board.Add(v)


u_sw, u_gnd, u_fb, u_en, u_in = (P("U5", n) for n in "12345")
l_1, l_2 = P("L1", "1"), P("L1", "2")
d_k, d_a = P("D2", "1"), P("D2", "2")
c11_1 = P("C11", "1")
c12_1, c12_2 = P("C12", "1"), P("C12", "2")
c13_1, c13_2 = P("C13", "1"), P("C13", "2")
r12_2, r13_1 = P("R12", "2"), P("R13", "1")

# VSW: L1.1 up and across to C11.1, straight down into U5.IN, IN tied to EN
track("VSW", LOOP, l_1, (l_1[0], c11_1[1]), c11_1, u_in)
track("VSW", SIGNAL * 1.4, u_in, u_en)
# SW: L1.2 -> U5.SW -> D2.A, one short wide node
track("SW", LOOP + 0.2, l_2, u_sw, d_a)
# V5: D2.K -> C12 -> C13
track("V5", LOOP, d_k, c12_1, c13_1)
# Hot loop return on top copper: C13/C12 GND pads -> U5.GND, two vias on it
loop_y = c12_2[1]
track("GND", LOOP, c13_2, c12_2, (u_gnd[0], loop_y), u_gnd)
for x in (u_gnd[0] + 1.8, u_gnd[0] + 3.0):
    via("GND", x, loop_y)
# FB: up out of U5.FB under the IC body, then along U5's centre line to R13, R12
track("FB", SIGNAL, u_fb, (u_fb[0], UY), r13_1, r12_2)
# CN3058E GND pin and exposed pad join the GND pours solidly (no thermal
# spokes): it sheds up to ~0.2 W into ground, and autorouting can leave pin 3
# room for only one spoke.
for pad in fps["U1"].Pads():
    if pad.GetNetname().lstrip("/") == "GND":
        pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
# CN3058E exposed pad (3.3 x 2.3 mm, up to ~0.2 W): six GND vias to the bottom
# plane, three along the pad's long side.
ep_x, ep_y = P("U1", "9")
long_y = round(fps["U1"].GetOrientationDegrees()) % 180 == 90
for a in (-1.1, 0.0, 1.1):
    for b in (-0.6, 0.5):
        via("GND", ep_x + (b if long_y else a), ep_y + (a if long_y else b))


# ---------------------------------------------------------------- outline, holes, keep-out
def rect(layer, x0, y0, x1, y1, width=0.1):
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(V(*a))
        s.SetEnd(V(*b))
        s.SetLayer(layer)
        s.SetWidth(mm(width))
        board.Add(s)


rect(pcbnew.Edge_Cuts, X0, Y0, X0 + W, Y0 + H)

for k, (x, y) in enumerate(HOLES, start=1):
    h = load_fp("dowsy", "MountingHole_3.2mm_M3")
    h.SetFPID(pcbnew.LIB_ID("dowsy", "MountingHole_3.2mm_M3"))
    h.SetReference(f"H{k}")
    h.SetValue("M3 heat-set insert")
    h.SetPosition(V(x, y))
    h.SetAttributes(pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    h.Reference().SetVisible(False)
    h.Value().SetVisible(False)
    board.Add(h)

# Antenna keep-out: the strip beyond U4's pad field, on both copper layers.
u4 = fps["U4"]
ko = [u4.GetPosition() + pcbnew.VECTOR2I(mm(fy), mm(-fx))  # rotation 90: (fx, fy) -> (fy, -fx)
      for fx, fy in ((ANTENNA_KEEPOUT[0], ANTENNA_KEEPOUT[1]), (ANTENNA_KEEPOUT[2], ANTENNA_KEEPOUT[1]),
                     (ANTENNA_KEEPOUT[2], ANTENNA_KEEPOUT[3]), (ANTENNA_KEEPOUT[0], ANTENNA_KEEPOUT[3]))]
z = pcbnew.ZONE(board)
z.SetIsRuleArea(True)
z.SetLayerSet(pcbnew.LSET.AllCuMask())
z.SetDoNotAllowTracks(True)
z.SetDoNotAllowVias(True)
z.SetDoNotAllowPads(True)
z.SetDoNotAllowZoneFills(True)
z.SetDoNotAllowFootprints(False)
z.SetZoneName("ANTENNA_KEEPOUT")
ol = z.Outline()
ol.NewOutline()
for p in ko:
    ol.Append(p.x, p.y)
board.Add(z)


# Boost return plane: no tracks on B.Cu under the boost core, so the hot loop's
# return path in the GND pour stays whole. Vias and the pour are allowed.
bx = [pcbnew.ToMM(p.GetPosition().x) for r in ("U5", "L1", "D2", "C11", "C12", "C13") for p in fps[r].Pads()]
by = [pcbnew.ToMM(p.GetPosition().y) for r in ("U5", "L1", "D2", "C11", "C12", "C13") for p in fps[r].Pads()]
z = pcbnew.ZONE(board)
z.SetIsRuleArea(True)
z.SetLayer(pcbnew.B_Cu)
z.SetDoNotAllowTracks(True)
z.SetDoNotAllowVias(False)
z.SetDoNotAllowPads(False)
z.SetDoNotAllowZoneFills(False)
z.SetDoNotAllowFootprints(False)
z.SetZoneName("BOOST_RETURN")
ol = z.Outline()
ol.NewOutline()
for x, y in ((min(bx) - 1.2, min(by) - 1.2), (max(bx) + 1.2, min(by) - 1.2),
             (max(bx) + 1.2, max(by) + 1.2), (min(bx) - 1.2, max(by) + 1.2)):
    ol.Append(mm(x), mm(y))
board.Add(z)


# ---------------------------------------------------------------- silkscreen
def text(s, x, y, layer=pcbnew.F_SilkS, size=1.0, mirror=False, rot=0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(V(x, y))
    t.SetLayer(layer)
    t.SetTextSize(V(size, size))
    t.SetTextThickness(mm(max(0.15, size * 0.15)))
    t.SetTextAngleDegrees(rot)
    if mirror:
        t.SetMirrored(True)
    board.Add(t)


B = pcbnew.B_SilkS
TXT = 1.0          # silkscreen text height (JLC minimum), mm
HALF = TXT / 2
GAP = 0.3          # body to text, mm


def body_box(fp):
    """(x0, y0, x1, y1) of the pads and the fab/courtyard/silkscreen outline, mm.
    Run after tidy_silk(), so silk moved to F.Fab no longer counts as outline."""
    boxes = [p.GetBoundingBox() for p in fp.Pads()]
    boxes += [g.GetBoundingBox() for g in fp.GraphicalItems()
              if g.GetClass() == "PCB_SHAPE" and g.GetLayer() in (pcbnew.F_Fab, pcbnew.F_CrtYd, pcbnew.F_SilkS)]
    return (min(b.GetLeft() for b in boxes) / 1e6, min(b.GetTop() for b in boxes) / 1e6,
            max(b.GetRight() for b in boxes) / 1e6, max(b.GetBottom() for b in boxes) / 1e6)


def style(t, s, x, y, just, angle=0):
    t.SetText(s)
    t.SetLayer(pcbnew.F_SilkS)
    t.SetTextSize(V(TXT, TXT))
    t.SetTextThickness(mm(0.15))
    t.SetHorizJustify({"l": pcbnew.GR_TEXT_H_ALIGN_LEFT, "r": pcbnew.GR_TEXT_H_ALIGN_RIGHT,
                       "c": pcbnew.GR_TEXT_H_ALIGN_CENTER}[just])
    t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
    t.SetTextAngleDegrees(angle)
    t.SetPosition(V(x, y))
    t.SetVisible(True)


def labels(ref, side, at=None, angle=0):
    """Reference and value on the front silkscreen, owned by the footprint."""
    fp = fps[ref]
    value = pcbnew.PCB_TEXT(fp)
    fp.Add(value)
    if at:                                   # hand-placed: (ref xy, value xy, justify)
        (rx, ry), (vx, vy), just = at
        style(fp.Reference(), ref, rx, ry, just, angle)
        style(value, short_value(ref), vx, vy, just, angle)
        return
    x0, y0, x1, y1 = body_box(fp)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    pos = {
        "NS": (((cx, y0 - GAP - HALF), "c"), ((cx, y1 + GAP + HALF), "c")),
        "S": (((cx, y1 + GAP + HALF), "c"), ((cx, y1 + GAP + HALF + 1.2), "c")),
        "N": (((cx, y0 - GAP - HALF - 1.2), "c"), ((cx, y0 - GAP - HALF), "c")),
        "E": (((x1 + GAP, cy - 0.6), "l"), ((x1 + GAP, cy + 0.6), "l")),
        "W": (((x0 - GAP, cy - 0.6), "r"), ((x0 - GAP, cy + 0.6), "r")),
        "N2": (((cx - 0.4, y0 - GAP - HALF), "r"), ((cx + 0.4, y0 - GAP - HALF), "l")),
        "S2": (((cx - 0.4, y1 + GAP + HALF), "r"), ((cx + 0.4, y1 + GAP + HALF), "l")),
    }[side]
    (rxy, rj), (vxy, vj) = pos
    style(fp.Reference(), ref, *rxy, rj)
    style(value, short_value(ref), *vxy, vj)


# Silkscreen JLC can't print cleanly goes to F.Fab: pin-1 dots drawn on their own
# pads (small parts, test pads) and outline segments that run off the board
# edge (U4's outline: the antenna overhangs by design).
def tidy_silk(fp):
    pads = [p.GetBoundingBox() for p in fp.Pads()]
    for item in fp.GraphicalItems():
        if item.GetLayer() != pcbnew.F_SilkS or item.GetClass() != "PCB_SHAPE":
            continue
        bb = item.GetBoundingBox()
        grown = pcbnew.BOX2I(bb.GetPosition(), bb.GetSize())
        grown.Inflate(mm(0.15))
        on_pad = item.GetShape() == pcbnew.SHAPE_T_CIRCLE and any(grown.Intersects(p) for p in pads)
        off_board = (bb.GetLeft() < mm(X0 + 0.3) or bb.GetRight() > mm(X0 + W - 0.3)
                     or bb.GetTop() < mm(Y0 + 0.3) or bb.GetBottom() > mm(Y0 + H - 0.3))
        if on_pad or off_board:
            item.SetLayer(pcbnew.F_Fab)


for fp in fps.values():
    tidy_silk(fp)

for ref, side in LABEL.items():
    if side:
        labels(ref, side)
# Hand-placed: U4 along the module's right edge, U5 in the gap above it.
labels("U4", None, at=((115.6, 126.0), (115.6, 120.5), "c"), angle=90)
# U5: no room above (C11) or beside (R13), so it reads vertically in the gap
# between L1 and U5.
labels("U5", None, at=((UX - 2.65, UY + 2.3), (UX - 2.65, UY - 2.1), "c"), angle=90)   # reads upward: "U5 MT3608"
# U6: inside the module's outline (visible until the module is fitted).
labels("U6", None, at=((192.0, 130.0), (192.0, 132.5), "c"))

# Polarity: "+" just outside pin 1 (left) of each screw terminal.
for ref in ("J1", "J2"):
    bx0, _, _, by1 = body_box(fps[ref])
    t = pcbnew.PCB_TEXT(board)
    style(t, "+", bx0 - 0.9, by1 - 1.4, "c")
    board.Add(t)

# J8 pin legends, left of the header.
for k, s in enumerate(("G", "3V3", "TX", "RX", "EN", "IO9")):
    t = pcbnew.PCB_TEXT(board)
    style(t, s, P("J8", str(k + 1))[0] - 1.6, P("J8", str(k + 1))[1], "r")
    board.Add(t)

# Back: pin legends and the maker's mark.
def text(s, x, y, layer=pcbnew.F_SilkS, size=1.0, mirror=False, rot=0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(V(x, y))
    t.SetLayer(layer)
    t.SetTextSize(V(size, size))
    t.SetTextThickness(mm(max(0.15, size * 0.15)))
    t.SetTextAngleDegrees(rot)
    if mirror:
        t.SetMirrored(True)
    board.Add(t)


def back_label(s, x, y, rot, just):
    """Back-silkscreen text, mirrored so it reads from the back. Mirroring swaps
    left and right justification, so `just` is given as seen on the board's
    front-side coordinates: "l" runs towards -x (or, rotated 90, towards +y)."""
    t = pcbnew.PCB_TEXT(board)
    style(t, s, x, y, just, rot)
    t.SetLayer(B)
    t.SetMirrored(True)
    board.Add(t)


# Back: a label beside every pin of every hand-wired connector, read with the
# board flipped over (where the wires go in). JSTs: rotated, running from the
# pin into the board. Screw terminals: rotated, from the pin upwards. J8: level
# with each pin.
PIN_NAMES = {"J5": ("VSW", "DATA", "GND"), "J7": ("VIN", "RLY-", "GND"), "J1": ("PV+", "PV-"), "J2": ("BAT+", "BAT-")}
# Probe jacks: contacts on a staggered 1.02 mm pitch, too tight for a label per
# pin, so a numbered legend just behind the contacts (away from the mouth).
for ref in ("J3", "J4"):
    jx = pcbnew.ToMM(fps[ref].GetPosition().x)
    for k, s in enumerate(("1 5V", "2 TRIG", "3 ECHO", "4 GND")):
        back_label(s, jx, JACK_Y + 4.1 + 1.2 * k, 0, "c")
for ref, names in PIN_NAMES.items():
    for k, s in enumerate(names, start=1):
        px, py = P(ref, str(k))
        if py < Y0 + H / 2:      # top edge: text runs down from below the pin
            back_label(s, px, py + 1.5, 90, "l")
        else:                    # bottom edge: text runs up from above the pin
            back_label(s, px, py - 1.6, 90, "r")
for k, s in enumerate(("GND", "3V3", "TX", "RX", "EN", "IO9"), start=1):
    px, py = P("J8", str(k))
    back_label(s, px - 1.6, py, 0, "l")
# Notes that matter when wiring the terminals.
back_label("5 V 0.5 W panel", P("J1", "1")[0] + 1.75, 138.8, 0, "c")
back_label("1x LiFePO4 cell", P("J2", "1")[0] + 7.5, 138.8, 0, "c")
back_label("dowsy · rev C · starstucklab", 140.0, 129.0, 0, "c")
back_label("dowsy.starstucklab.com", 140.0, 131.2, 0, "c")
logo = io.FootprintLoad(FP_LIBS["dowsy"], LOGO)
logo.SetFPID(pcbnew.LIB_ID("dowsy", LOGO))
logo.SetReference("LOGO1")
logo.SetPosition(V(140.0, 122.0))
board.Add(logo)
logo.Flip(logo.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)


# The LEDs keep their own polarity mark: the footprint's chamfered silkscreen
# bracket at the cathode (pad 2). No extra anode dot (final review: mixed
# conventions).

board.Save(BOARD)
for ref in sorted(fps):
    fp = fps[ref]
    x, y = pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)
    print(f"{ref:4} ({x:6.2f},{y:6.2f}) rot {fp.GetOrientationDegrees():5.0f}")
print("saved", BOARD)
