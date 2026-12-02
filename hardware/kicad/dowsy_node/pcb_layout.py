"""Place dowsy_node.kicad_pcb from the schematic, with KiCad's own pcbnew API.

Run with KiCad's bundled Python (it ships pcbnew):

    $KPY pcb_layout.py        # then $KPY route.py

Rebuilds the board from scratch each run. Footprints come from the netlist that
kicad-cli exports from dowsy_node.kicad_sch, so they stay linked to their
symbols ("Update PCB from Schematic" works in the GUI). Then: placement, outline,
mounting holes, antenna keep-out and silkscreen. route.py routes the rest with
Freerouting and pours GND.

Board: 100 x 85 mm, origin (100, 100). Functional blocks sit by the connector
they serve, everything else in aligned rows, and every part carries its
reference and value on the silkscreen:
  - top edge:     J3, the 8-port RJ11 block, mouths out over the edge (J4, the
                  single-probe build's jack, under its port 1); J5 DS18B20 and
                  J7 relay out at the right, their parts in a row below
  - behind J3:    the probe resistors, one upright group per port in line with
                  its mouth column, ports 1-4 then 5-8
  - right edge:   U8 ESP-12F (coordinator only), antenna end on the edge over a
                  copper keep-out; its straps, BOOT button and J8 below it
  - centre:       U7 ATmega4809 with its caps, RESET and the UPDI header; the
                  battery divider to its left; U6 SX1262 to its right
  - bottom:       J1 solar and J2 battery at the left with the charger and
                  battery parts (rev C arrangement), the LDO, the S09 probe rail
                  and its switch parts, the LEDs in the bottom-right corner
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
from parts import ANTENNA_KEEPOUT, HOLES, POWER_NETS, RJ_PORT_PADS, SUPPLY_NETS, H, W, X0, Y0, short_value  # noqa: E402

KICAD = "/Applications/KiCad/KiCad.app/Contents"
KICAD_CLI = f"{KICAD}/MacOS/kicad-cli"
FP_LIBS = {"jlcpcb": os.path.join(HERE, "lib/jlcpcb/jlcpcb.pretty"),
           "dowsy": os.path.join(HERE, "lib/dowsy/dowsy.pretty")}
FP_SHARE = f"{KICAD}/SharedSupport/footprints"
LOGO = "Logo_StarstuckLab_7.5mm"

BOARD = os.path.join(HERE, "dowsy_node.kicad_pcb")
PROJECT = os.path.join(HERE, "dowsy_node.kicad_pro")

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
        "classes": [dict(base, name="Default", priority=2147483647, track_width=0.2),
                    dict(base, name="Supply", priority=1, track_width=0.3),
                    dict(base, name="Power", priority=0, track_width=0.5)],
        "meta": {"version": 5},
        "net_colors": None,
        "netclass_assignments": None,
        # KiCad names schematic nets "/VBAT"; GND is a power symbol, so plain "GND".
        "netclass_patterns": [{"netclass": cls, "pattern": p}
                              for cls, nets in (("Power", POWER_NETS), ("Supply", SUPPLY_NETS))
                              for n in nets for p in ((n,) if n == "GND" else (n, f"/{n}"))],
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
# value below; "N"/"S" both above/below; "Nr" both above, reference nearest
# the part (a "Q" ref's tail then points at the part, not at the value);
# "E"/"W" both to the right/left;
# "N2"/"S2" reference and value on one line above/below; None = placed by hand.
LABEL = {}


def put(ref, x, y, rot=0, label="NS"):
    place(ref, x, y, rot)
    LABEL[ref] = label


def row(y, items, rot=0, label="NS"):
    """Parts in an aligned row: [(ref, x), ...], same rotation and label side."""
    for ref, x in items:
        put(ref, x, y, rot, label)


# ---- top edge: the RJ11 block, the alternative single jack, J5 and J7
# J3, the 8-port block, turned 180 so its mouths face the top edge. The
# datasheet body (25.3 deep) ends at footprint y = 13.35: that face goes on the
# board edge. JLC's outline reaches 3 mm further (the shield tabs), so whichever
# is right, the mouths are flush with or beyond the edge.
BLOCK_PANEL = 13.35
BX, BY = 133.0, Y0 + BLOCK_PANEL
put("J3", BX, BY, 180, label=None)
# J4, the single-probe build's jack (not fitted with J3), under port 1: its
# panel line (footprint x = -7.13) on the edge too. Centred on port 1 its peg
# would land on J3's shield pin 36, so it sits 3 mm toward port 2.
JACK_PANEL = 7.13
put("J4", 117.8, Y0 + JACK_PANEL, 270, "S2")
put("J5", 163.5, 103.2, 0, "S2")
put("J7", 181.0, 103.2, 0, "S2")
row(111.6, [("R20", 166.0)])                                     # DS18B20 pull-up under J5
row(111.6, [("R21", 180.5), ("Q3", 186.5), ("D3", 193.0)])        # relay: gate pull-down, FET, flyback


def port_x(n):
    return sum(P("J3", pad)[0] for pad in RJ_PORT_PADS[n]) / 4


# Probe resistors behind the block: one upright group per port (TRIG 1k, ECHO
# 10k, ECHO 15k), in line with its mouth column. Ports 1-4 (the lower tier) in
# the first row, 5-8 (the upper tier, same columns) in the second.
PROBE_ROWS = {1: 129.2, 2: 136.0}
for n in range(1, 9):
    x, y = port_x(n), PROBE_ROWS[1 if n <= 4 else 2]
    row(y, [(f"R3{n}", x - 3.4), (f"R4{n}", x), (f"R5{n}", x + 3.4)], rot=90)

# ---- right edge: the ESP-12F, antenna end on the edge (turned 270 so the
# antenna, footprint -y, points +x). Its 3V3 caps above pad 8 (100n and the
# 22u bulk for WiFi bursts side by side); the strap and EN resistors, BOOT
# button and programming header below it.
UX, UY = X0 + W - 12.12, 127.6
put("U8", UX, UY, 270, label=None)
put("C18", 177.4, 115.6, 90, "E")
put("C17", 174.4, 115.6, 90, "W")
row(140.5, [("R25", 177.5), ("R9", 182.0), ("R7", 186.5), ("R26", 191.0)])   # IO15 down, IO2 up, IO0 up, RX series
row(146.0, [("R6", 177.5), ("R5", 182.0), ("R27", 186.5)])   # RST up, EN down, EN series
put("SW2", 184.0, 154.5, 0, "N2")
put("J8", 197.0, 148.5, 0, None)

# ---- centre: the 4809 (turned 90: probe pins up toward the resistor rows,
# radio pins right toward U6, RESET/UPDI down), its caps at the supply pins.
MX, MY = 137.0, 152.0
put("U7", MX, MY, 90, label=None)
put("C7", 140.75, 145.3, 180, "N2")   # VCC pad 14 (top); clear of the probe pins, 3V3 pad right
put("C9", 129.1, 150.75, 180, "W")    # AVCC pad 28 (left); 3V3 pad toward U7
put("C8", 136.75, 159.7, 270, "W")   # VCC pad 42 (bottom); upright, so it blocks no RF/RESET escapes
put("C10", 142.8, 158.7, 0, "S")
put("SW1", 127.2, 158.5, 0, "S2")
put("J9", 114.5, 158.5, 90, "S2")
row(146.0, [("R22", 106.5), ("R23", 111.0), ("C15", 115.6), ("Q4", 121.0), ("R29", 126.5)])  # VBAT divider

# ---- the radio right of the 4809: SPI pins toward it, IPEX socket (bottom
# right once turned) facing the board's middle, clear of the S09.
RX_, RY_ = 160.0, 150.0                # 2 mm up: a lane under it for RESET/TXEN/DIO1
put("U6", RX_, RY_, 180, label=None)
put("C16", 171.0, 145.8, 90, "E")
put("C14", 171.0, 152.4, 90, "E")     # 100n at VDD pad 3
put("R28", 146.6, 159.0, 90, "E")     # NSS pull-up

# ---- bottom: solar and battery terminals at the left (rev C arrangement), the
# charger above them, the battery parts along the edge, the LDO.
put("J1", 112.0, 181.0, 0, "N2")
put("J2", 121.5, 181.0, 0, "N2")
row(167.0, [("U2", 109.5), ("C6", 114.3), ("C5", 119.2)])        # LDO with its output and input caps
row(167.0, [("R1", 126.5), ("R2", 131.0), ("R3", 135.5), ("C1", 140.0), ("R24", 144.6)])
put("D1", 118.7, 174.0, 180, "N")            # cathode (pad 1) right, towards the charger
put("DZ1", 126.4, 174.0, 180, "N")
put("U1", 134.5, 174.0, 90, "NS")
row(174.0, [("C2", 141.4)])
row(181.5, [("RT1", 128.0), ("F1", 133.0), ("Q1", 138.8), ("C3", 144.3), ("C4", 149.8)])

# Beside them the S09 probe rail (turned 180: input pads left, toward the
# battery; V5 out on the right), its caps at its pads and its switch parts in
# a row above it.
SX, SY = 166.0, 176.0
put("U5", SX, SY, 180, label=None)
put("C11", 153.5, 176.0, 90, "N")            # VSW in
put("C12", 178.3, 176.0, 90, "N")            # V5 out
row(166.0, [("JP1", 152.5), ("Q2", 158.0), ("R10", 163.5), ("R11", 168.0), ("R12", 172.5), ("R13", 177.0)])
# Q2 (SOT-23) is taller than the 0805s, so its value line would land on U5's
# outline below; its labels go above it instead.
LABEL["Q2"] = "Nr"

# Both LEDs together in the bottom-right corner (Anish, 2026-12-02): CHRG
# (LED1) and STAT (LED2) with their resistors above them. Turned 180: anode
# (pad 2) on the left.
row(173.5, [("R4", 183.0), ("R8", 188.0)])
row(180.0, [("LED1", 183.0), ("LED2", 188.0)], rot=180)

# The block's mouths face out: front shield pins and pegs nearer the edge than
# the contacts, and the panel line on the edge.
assert P("J3", "35")[1] < P("J3", "29")[1] < P("J3", "13")[1]
assert P("J4", "5")[1] < P("J4", "1")[1] and P("J4", "5")[1] - 1.55 >= Y0 + 0.5
missing = set(fps) - set(LABEL)
assert not missing, f"unplaced: {sorted(missing)}"


# ---------------------------------------------------------------- copper by hand
def via(net, x, y, locked=True):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(V(x, y))
    v.SetWidth(mm(VIA_D))
    v.SetDrill(mm(VIA_DRILL))
    v.SetNet(netinfo[net])
    v.SetLocked(locked)
    board.Add(v)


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


def track(net, pts, width, layer=pcbnew.F_Cu):
    for a, b in zip(pts, pts[1:]):
        s = pcbnew.PCB_TRACK(board)
        s.SetStart(V(*a))
        s.SetEnd(V(*b))
        s.SetWidth(mm(width))
        s.SetLayer(layer)
        s.SetNet(netinfo[net])
        s.SetLocked(True)
        board.Add(s)


# The 4809's supply pads are 0.28 mm wide at 0.5 mm pitch: Freerouting does
# not escape them in a supply-class track. Each 3V3 pad runs at 0.3 mm from
# 0.4 mm inside the pad, straight out, then to its capacitor's 3V3 pad. Each
# GND pad necks inward (0.3 mm, under 1.2 mm) to a via under the chip body.
def outward(ref, pin):
    """Unit vector from the footprint centre out through a pad."""
    (px, py), (cx, cy) = P(ref, pin), (fps[ref].GetPosition().x / 1e6, fps[ref].GetPosition().y / 1e6)
    dx, dy = px - cx, py - cy
    return (1.0 if dx > 0 else -1.0, 0.0) if abs(dx) > abs(dy) else (0.0, 1.0 if dy > 0 else -1.0)


HALF = 0.9                                    # half the 1.8 mm pad length
for pin, cap in (("14", "C7"), ("28", "C9"), ("42", "C8")):
    (x, y), (ux, uy) = P("U7", pin), outward("U7", pin)
    a = (x + ux * (HALF - 0.5), y + uy * (HALF - 0.5))
    b = (x + ux * (HALF + 0.4), y + uy * (HALF + 0.4))
    cx, cy = P(cap, "1")
    # C7 sits off the top-right corner: run over the free pad 13, then up.
    track("3V3", [a, b, (cx, b[1]), (cx, cy)] if cap == "C7" else [a, b, (cx, cy)], 0.3)
for pin in ("15", "29", "43"):
    (x, y), (ux, uy) = P("U7", pin), outward("U7", pin)
    a = (x - ux * (HALF - 0.5), y - uy * (HALF - 0.5))
    b = (x - ux * (HALF + 0.6), y - uy * (HALF + 0.6))
    track("GND", [a, b], 0.3)
    via("GND", *b)

# RF_RESET is on the SX1262's far side, between 3V3 and TXEN with C14 beside
# it: a stub out of the pad and a via, so it can run back under the module on
# B.Cu (Freerouting otherwise leaves it unrouted).
(x, y), (ux, uy) = P("U6", "4"), outward("U6", "4")
end = (x + ux * 1.7, y + uy * 1.7)
track("RF_RESET", [(x, y), end], 0.2)
via("RF_RESET", *end)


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

# Antenna keep-out: the strip beyond U8's pad field, on both copper layers.
# Rotation 270 maps footprint (fx, fy) to board offset (-fy, fx).
u8 = fps["U8"]
ko = [u8.GetPosition() + pcbnew.VECTOR2I(mm(-fy), mm(fx))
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


# ---------------------------------------------------------------- silkscreen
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
        "Nr": (((cx, y0 - GAP - HALF), "c"), ((cx, y0 - GAP - HALF - 1.2), "c")),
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
# Hand-placed. The modules carry theirs inside their outlines (visible until
# fitted); U8's stays clear of the antenna strip.
labels("U5", None, at=((SX, SY - 0.7), (SX, SY + 0.7), "c"))
labels("U6", None, at=((RX_, RY_ - 0.7), (RX_, RY_ + 0.7), "c"))
labels("U8", None, at=((UX - 4.4, UY - 0.7), (UX - 4.4, UY + 0.7), "c"))
# U7: lower left, between C9 and SW1. J3: right of its rear, beside the rows.
labels("U7", None, at=((MX - 5.25, MY + 1.6), (MX - 5.25, MY + 2.8), "r"))
labels("J3", None, at=((BX + 27.3, 128.4), (BX + 27.3, 129.6), "l"))
# J8: reference and value under the header, pin legends to its left.
j8x, j8y = P("J8", "6")
labels("J8", None, at=((j8x + 1.8, j8y + 2.6), (j8x + 1.8, j8y + 3.8), "r"))

# Polarity: "+" just outside pin 1 (left) of each screw terminal.
for ref in ("J1", "J2"):
    bx0, _, _, by1 = body_box(fps[ref])
    t = pcbnew.PCB_TEXT(board)
    style(t, "+", bx0 - 0.9, by1 - 1.4, "c")
    board.Add(t)

J8_NAMES = ("GND", "3V3", "TX", "RX", "EN", "IO0")
for k, s in enumerate(("G", "3V3", "TX", "RX", "EN", "IO0")):
    t = pcbnew.PCB_TEXT(board)
    style(t, s, P("J8", str(k + 1))[0] - 1.6, P("J8", str(k + 1))[1], "r")
    board.Add(t)

# Probe ports: each resistor group's port number to its left, on the front.
for n in range(1, 9):
    x, y = P(f"R3{n}", "1")[0] - 1.75, (P(f"R3{n}", "1")[1] + P(f"R3{n}", "2")[1]) / 2
    t = pcbnew.PCB_TEXT(board)
    style(t, str(n), x, y, "c")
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


# Back: the block's port numbers at its mouths (the block itself covers the
# front there), lower tier / upper tier per column, and the probe pinout once,
# beside J4 (the single jack has the same pinout).
for n in range(1, 5):
    back_label(f"{n}/{n + 4}", port_x(n), Y0 + 1.8, 0, "c")
back_label("PROBE PORTS lower/upper: 1 5V 2 TRIG 3 ECHO 4 GND", BX - 2.0, 112.6, 0, "c")

# Back: a label beside every pin of every hand-wired connector, read with the
# board flipped over (where the wires go in). JSTs and J9: rotated, running from
# the pin into the board. Screw terminals: rotated, from the pin upwards. J8:
# level with each pin.
PIN_NAMES = {"J5": ("3V3", "DATA", "GND"), "J7": ("VIN", "RLY-", "GND"), "J1": ("PV+", "PV-"),
             "J2": ("BAT+", "BAT-"), "J9": ("GND", "UPDI", "3V3")}
for ref, names in PIN_NAMES.items():
    for k, s in enumerate(names, start=1):
        px, py = P(ref, str(k))
        if py < Y0 + H / 2:      # top half: text runs down from below the pin
            back_label(s, px, py + 1.5, 90, "l")
        else:                    # bottom half: text runs up from above the pin
            back_label(s, px, py - 1.6, 90, "r")
for k, s in enumerate(J8_NAMES, start=1):
    px, py = P("J8", str(k))
    back_label(s, px - 1.6, py, 0, "l")
# Notes that matter when wiring the terminals.
back_label("5-6 V panel or 5 V adapter", P("J1", "1")[0] + 1.75, P("J1", "1")[1] - 7.2, 0, "c")
back_label("1x LiFePO4 cell", P("J2", "1")[0] + 9.0, P("J2", "1")[1] - 9.6, 0, "c")
back_label("dowsy · rev D · starstucklab", 150.0, 163.0, 0, "c")
back_label("dowsy.starstucklab.com", 150.0, 165.2, 0, "c")
logo = io.FootprintLoad(FP_LIBS["dowsy"], LOGO)
logo.SetFPID(pcbnew.LIB_ID("dowsy", LOGO))
logo.SetReference("LOGO1")
logo.SetPosition(V(165.0, 133.0))
board.Add(logo)
logo.Flip(logo.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)

# Renders show the 8-port build: J4's model is hidden (it is not fitted).
for m in fps["J4"].Models():
    m.m_Show = False


# The LEDs keep their own polarity mark: the footprint's chamfered silkscreen
# bracket at the cathode (pad 2). No extra anode dot (final review: mixed
# conventions).

board.Save(BOARD)
for ref in sorted(fps):
    fp = fps[ref]
    x, y = pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)
    print(f"{ref:4} ({x:6.2f},{y:6.2f}) rot {fp.GetOrientationDegrees():5.0f}")
print("saved", BOARD)
