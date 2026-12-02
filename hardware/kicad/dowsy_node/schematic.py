"""Draw dowsy_node.kicad_sch from the SKiDL circuit in circuit.py.

circuit.py owns the connectivity; this file owns the drawing. With ~90 parts a
fully wired drawing would be unreadable, so this is a net-label schematic:
every pin gets a short stub that ends in a net label (or a GND symbol), parts
are grouped into titled blocks that follow the signal flow, and design notes,
title block and the Starstuck Lab mark sit along the bottom.

Pin positions and directions come from the symbol libraries via KiCad's own
rotation maths (pin_offset / pin_dir), not from kicad-sch-api, whose positions
are wrong for rotated symbols. Run, then prove the drawing matches the circuit:

    .venv/bin/python schematic.py && .venv/bin/python check_netlist.py
"""

import base64
import builtins
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
KICAD_SYMBOLS = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"
JLC_SYM = os.path.join(HERE, "lib", "jlcpcb", "jlcpcb.kicad_sym")
SRC_SYM = os.path.join(HERE, "lib", "src", "dowsy_src.kicad_sym")   # project-drawn symbols (SX1262, S09)
os.environ.setdefault("KICAD_SYMBOL_DIR", KICAD_SYMBOLS)

import kicad_sch_api as ksa  # noqa: E402

import circuit  # noqa: E402,F401  (builds the SKiDL circuit)
import logo_svg  # noqa: E402
from parts import BOARD_ONLY, DNP, HAND_SMD  # noqa: E402

default_circuit = builtins.default_circuit  # SKiDL installs it as a builtin
ksa.get_symbol_cache().add_library_path(JLC_SYM)
ksa.get_symbol_cache().add_library_path(SRC_SYM)

G = 2.54     # schematic grid
CROWDED = {"J3"}  # pins ~2.7 mm apart: their GND symbols go without the "GND" text
STUB = 2 * G  # pin -> label wire


# ------------------------------------------------------------------ geometry
_pin_cache = {}


def _lib_file(lib):
    return {"jlcpcb": JLC_SYM, "dowsy_src": SRC_SYM}.get(lib, os.path.join(KICAD_SYMBOLS, f"{lib}.kicad_sym"))


def _lib_pins(lib_id):
    """{pin number: (x, y, angle)} in library coordinates (y up), following `extends`."""
    if lib_id not in _pin_cache:
        lib, name = lib_id.split(":")
        text = open(_lib_file(lib)).read()
        i = text.find(f'\n\t(symbol "{name}"')
        j = text.find('\n\t(symbol "', i + 5)
        block = text[i: j if j > 0 else None]
        parent = re.search(r'\(extends "([^"]+)"', block)
        if parent:
            _pin_cache[lib_id] = _lib_pins(f"{lib}:{parent.group(1)}")
        else:
            _pin_cache[lib_id] = {
                num: (float(x), float(y), float(a))
                for x, y, a, num in re.findall(
                    r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) ([-\d.]+)\)[\s\S]*?\(number "([^"]*)"', block)
            }
    return _pin_cache[lib_id]


def _xform(x, y, rot, mirror):
    """Library vector (y up) -> sheet vector (y down), as KiCad draws it."""
    x, y = (-x if mirror else x), -y
    r = math.radians(rot)                     # KiCad rotates counter-clockwise on screen
    return (round(x * math.cos(r) + y * math.sin(r), 3),
            round(-x * math.sin(r) + y * math.cos(r), 3))


def pin_offset(lib_id, pin, rot=0, mirror=False):
    x, y, _ = _lib_pins(lib_id)[str(pin)]
    return _xform(x, y, rot, mirror)


def pin_dir(lib_id, pin, rot=0, mirror=False):
    """Unit vector from the pin end away from the body, on the sheet."""
    _, _, a = _lib_pins(lib_id)[str(pin)]
    out = math.radians(a + 180)
    dx, dy = _xform(math.cos(out), math.sin(out), rot, mirror)
    return (round(dx), round(dy))


def _lib_id(p):
    lib = os.path.splitext(os.path.basename(str(p.lib.filename)))[0]
    return f"{lib}:{p.name}"


class Sheet:
    def __init__(self):
        self.sch = ksa.create_schematic("dowsy_node")
        self.sch.set_paper_size("A2")
        self.placed = {}      # ref -> (lib_id, (x, y), rot)
        self.n_pwr = 0
        self.n_flg = 0
        self.parts = {p.ref: p for p in default_circuit.parts}
        self.label_angles = {}  # (name, x, y) -> intended angle
        self.quiet_gnd = []     # GND symbols drawn without their "GND" text
        self.nets = {}
        for p in default_circuit.parts:
            for pin in p.pins:
                if (pin.net is not None and pin.net.name and not p.ref.startswith("#")
                        and not pin.net.name.startswith("__NOCONNECT")):
                    self.nets[(p.ref, str(pin.num))] = pin.net.name

    def lib_id(self, ref):
        return _lib_id(self.parts[ref])

    def size(self, ref, rot):
        lib_id = self.lib_id(ref)
        pts = [pin_offset(lib_id, n, rot) for n in _lib_pins(lib_id)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), max(xs), min(ys), max(ys)

    def place(self, ref, at, rot=0):
        """Place part `ref` with its symbol origin on `at` (snapped to the grid)."""
        p = self.parts[ref]
        lib_id = self.lib_id(ref)
        at = (round(at[0] / G) * G, round(at[1] / G) * G)
        props = {k: p.fields[k] for k in ("LCSC Part", "MPN") if k in p.fields}
        self.sch.components.add(lib_id, reference=ref, value=str(p.value), position=at,
                                footprint=p.footprint, rotation=rot, **props)
        self.placed[ref] = (lib_id, at, rot)
        self.stub_all(ref)

    def P(self, ref, pin):
        lib_id, (x, y), rot = self.placed[ref]
        dx, dy = pin_offset(lib_id, pin, rot)
        return (round(x + dx, 3), round(y + dy, 3))

    def stub_all(self, ref):
        lib_id, _, rot = self.placed[ref]
        seen = set()
        for pin in _lib_pins(lib_id):
            end = self.P(ref, pin)
            net = self.nets.get((ref, pin))
            if end in seen:           # stacked pins share one stub
                continue
            seen.add(end)
            dx, dy = pin_dir(lib_id, pin, rot)
            tip = (round(end[0] + dx * STUB, 3), round(end[1] + dy * STUB, 3))
            if net is None:
                self.sch.no_connects.add(end)
                continue
            self.sch.add_wire(end, tip)
            if net == "GND":
                self.gnd(tip, (dx, dy))
                if ref in CROWDED:
                    self.quiet_gnd.append(f"#PWR{self.n_pwr:02d}")
            else:
                self.label(net, tip, (dx, dy))

    def gnd(self, at, d=(0, 1)):
        self.n_pwr += 1
        rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[d]
        self.sch.components.add("power:GND", reference=f"#PWR{self.n_pwr:02d}", value="GND",
                                position=at, rotation=rot)

    def label(self, name, at, d):
        rot = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}[d]
        self.sch.add_label(name, position=at, rotation=rot)
        self.label_angles[(name, round(at[0], 2), round(at[1], 2))] = rot

    def flag(self, net, at):
        """PWR_FLAG with a label of `net` a stub below it."""
        self.n_flg += 1
        self.sch.components.add("power:PWR_FLAG", reference=f"#FLG{self.n_flg:02d}",
                                value="PWR_FLAG", position=at)
        tip = (at[0], at[1] + STUB)
        self.sch.add_wire(at, tip)
        if net == "GND":
            self.gnd(tip)
        else:
            self.label(net, tip, (0, 1))

    def text(self, s, at, size=1.27, bold=False):
        self.sch.add_text(s, position=at, size=size, bold=bold)

    def box(self, title, x0, y0, x1, y1):
        self.sch.add_rectangle((x0, y0), (x1, y1), stroke_width=0.2, stroke_type="dash")
        self.text(title, (x0 + G, y0 + 1.5 * G), size=1.8, bold=True)

    def row(self, refs, x, y, gap=6 * G):
        """Place parts left to right from x, symbol origins on row y.

        Two-pin parts stand vertically (pins up/down); each part gets the room
        its own pins, stubs and labels need, plus `gap`.
        """
        for ref in refs:
            lib_id = self.lib_id(ref)
            rot = 0
            if len(_lib_pins(lib_id)) == 2:
                (x1, y1), (x2, y2) = (pin_offset(lib_id, n) for n in _lib_pins(lib_id))
                if abs(x1 - x2) > abs(y1 - y2):
                    rot = 90
            x0, xmax, _, _ = self.size(ref, rot)
            side = {(-1, 0): 0, (1, 0): 0}
            for pin in _lib_pins(lib_id):
                d = pin_dir(lib_id, pin, rot)
                if d in side:
                    n = len(self.nets.get((ref, pin), "")) * 1.27 + STUB + G
                    side[d] = max(side[d], n)
            ox = x - x0 + side[(-1, 0)]
            self.place(ref, (ox, y), rot)
            if ref.startswith("J"):   # connector values ("BATTERY") sit right of the body
                side[(1, 0)] = max(side[(1, 0)], 4 * G)
            x = ox + xmax + side[(1, 0)] + gap
        return x


# Blocks: (title, x0, y0, x1, y1, rows of (y, refs, gap[, x start])). A2 is 594 x 420 mm.
R3 = [f"R3{n}" for n in range(1, 9)]
R4 = [f"R4{n}" for n in range(1, 9)]
R5 = [f"R5{n}" for n in range(1, 9)]
BLOCKS = [
    ("SOLAR INPUT & CHARGER  (CN3058E, 81 mA, 0-50 degC window)", 10, 12, 150, 110,
     [(38, ["J1", "D1", "DZ1", "C1", "U1"], 5), (80, ["R1", "R2", "R3", "RT1", "R4", "LED1", "C2", "R24"], 4)]),
    ("BATTERY & 3V3  (reverse-polarity FET, RT9080)", 150, 12, 265, 110,
     [(38, ["J2", "F1", "Q1", "C3", "C4"], 6), (80, ["U2", "C5", "C6"], 6)]),
    ("LoRa RADIO  (ISC-SX1262-B, IPEX antenna, 865-867 MHz)", 265, 12, 400, 110,
     [(55, ["U6", "C16", "C14", "R28"], 5)]),
    ("PROBE 5 V  (SRBI-S09, EN; JP1 or Q2 fallback)", 400, 12, 584, 110,
     [(38, ["JP1", "Q2", "R10", "R11"], 6), (80, ["U5", "R12", "R13", "C11", "C12"], 5)]),
    ("MCU  (ATmega4809, UPDI)", 10, 110, 200, 245,
     [(178, ["U7"], 6), (148, ["C7", "C8", "C9", "C10"], 5, 95), (210, ["SW1", "J9", "R8", "LED2"], 4, 95)]),
    ("WiFi - COORDINATOR ONLY  (ESP-12F, not fitted on tank and motor nodes)", 200, 110, 420, 245,
     [(178, ["U8"], 6), (148, ["C17", "C18", "R5", "R6", "R7"], 4, 290), (210, ["R9", "R25", "R26", "R27", "SW2", "J8"], 3, 290)]),
    ("SENSING & RELAY OUTPUT", 420, 110, 584, 245,
     [(150, ["J5", "R20", "R22", "R23", "C15", "Q4", "R29"], 4), (210, ["J7", "Q3", "D3", "R21"], 6)]),
    ("ULTRASONIC PROBES 1-8  (JSN-SR04T; RJ11 6P4C: 1 5V, 2 TRIG, 3 ECHO, 4 GND)", 10, 245, 584, 338,
     [(292, ["J3", "J4"], 8), (268, R3 + R4, 3, 230), (316, R5, 3, 230)]),
]

NOTES = [
    "NOTES",
    "1. PROBE_EN (PE3) drives the S09's EN. R13 (fitted) holds it low through reset: EN assumed active-high. Bench-check the S09; if EN is active-low fit R12 instead of R13.",
    "2. Fallback: if the S09 draws too much while disabled, fit Q2 + R10, remove JP1, and drive PROBE_PWR_N open-drain (low = on). Never drive it high.",
    "3. Echo dividers 10k/15k: 5.1 V -> 3.06 V, and an empty port reads 0. TRIG through 1k. Pins (ECHO, TRIG pairs): port 4 PB5/PC0, 8 PC1/PC2, 3 PC4/PC5, 7 PC6/PC7, 2 PD0/PD1, 6 PD2/PD3, 1 PD4/PD5, 5 PD6/PD7. Probe sequence: S09 on, wait, ports in turn ~60 ms apart, S09 off.",
    "4. Charger: I = 1011 x 1.205 V / R1 = 81 mA. RT1 sits beside J2 (it senses the cell). CHRG# reaches PF3 through R24 (100k): low = charging.",
    "5. Sleep path: only U2 and U1's BAT/FB pins draw from VBAT, plus the S09 while disabled (JP1). Q4 cuts off the battery divider; PE1 high to measure.",
    "6. Clock: the 4809 runs from 3V3, so prescale its 20 MHz oscillator to <= 10 MHz. Program over UPDI (J9). The brown-out detector replaces rev C's supervisor.",
    "7. Radio: SPI0 on PA4-PA7, RESET PA0, TXEN PA1, BUSY PA2, DIO1 PA3, RXEN PB3; set TXEN/RXEN in the driver. Antenna on the IPEX; ANT pad unconnected.",
    "8. ESP-12F (coordinator only): R5 holds EN low, so a fitted module stays off until the 4809 (PB2 via R27) or J8 pin 5 lifts it. J8 flashes it (hold SW2).",
    "9. Relay: PB4 high turns Q3 on and pulls RELAY- low. R21 keeps it off through reset. VIN is the J1 input after D1.",
    "10. Single-probe build: fit J4 instead of J3, and leave off R32-R38, R42-R48, R52-R58.",
    "11. Drawn by schematic.py from circuit.py (SKiDL); check_netlist.py proves the two agree.",
]


def main():
    s = Sheet()
    for title, x0, y0, x1, y1, rows in BLOCKS:
        s.box(title, x0, y0, x1, y1)
        for y, refs, gap, *start in rows:
            end = s.row(refs, start[0] if start else x0 + 2 * G, y, gap * G)
            assert end - gap * G <= x1 + 1, f"{title}: row {refs} ends at {end - gap * G:.0f} > {x1}"
    missing = set(s.parts) - set(s.placed) - {r for r in s.parts if r.startswith("#")}
    assert not missing, f"not drawn: {sorted(missing)}"

    # power flags, out of the way beside the notes
    for k, net in enumerate(("VBAT", "VSW", "3V3", "GND")):
        s.flag(net, ((168 + 4 * k) * G, 138 * G))
    s.text("ERC power flags", (168 * G, 136 * G), size=1.0)

    for k, line in enumerate(NOTES):
        s.text(line, (15, 346 + k * 4.2), size=1.6 if k == 0 else 1.27, bold=(k == 0))

    png = logo_svg.to_png(os.path.join(HERE, "lib", "dowsy", "art", "starstucklab_logo.png"), 600)
    data = base64.b64encode(open(png, "rb").read()).decode()
    s.sch.add_image((565, 352), scale=0.24, data=data)
    s.text("Starstuck Lab", (535, 353), size=2.0, bold=True)

    s.sch.set_title_block(
        title="dowsy node rev D (4809, SX1262, 8 probes)",
        date="2026-12-02", rev="D", company="Starstuck Lab",
        comments={1: "Tank node (solar), motor node (relay) or coordinator (+ ESP-12F)",
                  2: "S09 5 V probe rail; 8-port RJ11 block; IPEX antenna",
                  3: "Generated from circuit.py; ERC and netlist checked"})

    out = os.path.join(HERE, "dowsy_node.kicad_sch")
    s.sch.save(out)
    _hide_fields(out, ("LCSC Part", "MPN"))
    _vendor_symbols(out)
    _upgrade_format(out)
    _dnp(out, sorted(DNP))
    _board_only(out, sorted(BOARD_ONLY | HAND_SMD))
    _hide_flag_values(out)
    _hide_values(out, s.quiet_gnd)
    _ref_beside_value(out, "J3", -16.0)
    _fields_beside(out, s)
    _justify_labels(out, s.label_angles)
    _justify_text(out)
    print("wrote dowsy_node.kicad_sch")


def _fields_beside(path, s):
    """Two-pin parts: reference and value read horizontally, just right of the body."""
    text = open(path).read()
    for ref, (lib_id, (x, y), rot) in s.placed.items():
        if len(_lib_pins(lib_id)) != 2:
            continue
        k = text.index(f'(property "Reference" "{ref}"')
        start = text.rfind("\n\t(symbol\n", 0, k)
        angle = 90 if round(rot) % 180 == 90 else 0
        for prop, dy in (("Reference", -1.0), ("Value", 1.2)):
            m = re.compile(r'\(property "%s" "[^"]*"\n\t\t\t\(at ([-\d.]+ [-\d.]+ [-\d.]+)\)' % prop).search(text, start)
            end = text.index("\n\t\t)", m.end())
            block = text[m.start():end]
            block = block.replace(m.group(1), f"{x + 2.2:.3f} {y + dy:.3f} {angle}", 1)
            block = re.sub(r"\n\t+\(justify [^)]*\)", "", block)
            just = "left" if angle == 0 else "right"   # turned 90: "right" draws left-aligned
            block = block.replace("\n\t\t\t\t)\n\t\t\t)", f"\n\t\t\t\t)\n\t\t\t\t(justify {just})\n\t\t\t)", 1)
            text = text[:m.start()] + block + text[end:]
    open(path, "w").write(text)


def _justify_labels(path, angles):
    """Restore each label's angle and justification.

    kicad-sch-api stores 180 as 0 and 270 as 90 and left-justifies every label,
    so labels on left- or down-pointing stubs would run back over their pins.
    Labels pointing left or down are right-justified, so text runs away from the pin.
    """
    text = open(path).read()
    pat = re.compile(r'\(label "([^"]*)"\n\t\t\(at ([-\d.]+) ([-\d.]+) [-\d.]+\)[\s\S]*?\(uuid')

    def fix(m):
        name, x, y = m.group(1), m.group(2), m.group(3)
        angle = angles[(name, round(float(x), 2), round(float(y), 2))]
        just = "right bottom" if angle in (180, 270) else "left bottom"
        block = re.sub(r"\(at [-\d.]+ [-\d.]+ [-\d.]+\)", f"(at {x} {y} {angle})", m.group(0), count=1)
        return re.sub(r"\(justify [^)]*\)", f"(justify {just})", block, count=1)

    open(path, "w").write(pat.sub(fix, text))


def _justify_text(path):
    """kicad-sch-api centres free text; left-justify it like a drawing note."""
    text = open(path).read()
    text = re.sub(r'(\n\t\(text "[^"]*"[\s\S]*?\n\t\t\t\))(\n\t\t\))',
                  lambda mm: mm.group(1) if "(justify" in mm.group(0) else mm.group(1) + "\n\t\t\t(justify left)" + mm.group(2),
                  text)
    open(path, "w").write(text)


def _dnp(path, refs):
    """Do-not-populate parts: footprint on the board, nothing placed."""
    text = open(path).read()
    for ref in refs:
        k = text.index(f'(property "Reference" "{ref}"')
        start = text.rfind("\n\t(symbol\n", 0, k)
        text = text[:start] + text[start:k].replace("(dnp no)", "(dnp yes)") + text[k:]
    open(path, "w").write(text)


def _hide_flag_values(path):
    """PWR_FLAG's own name adds nothing on the sheet; hide it."""
    text = open(path).read()
    text = re.sub(r'(\(property "Value" "PWR_FLAG"\n\t\t\t\(at [^)]*\))(?!\n\t\t\t\(hide yes\))',
                  r"\1\n\t\t\t(hide yes)", text)
    open(path, "w").write(text)


def _hide_values(path, refs):
    """Hide the Value text of these symbols (crowded GND symbols)."""
    text = open(path).read()
    for ref in refs:
        k = text.index(f'(property "Reference" "{ref}"')
        m = re.compile(r'(\(property "Value" "[^"]*"\n\t\t\t\(at [^)]*\))(?!\n\t\t\t\(hide yes\))').search(text, k)
        text = text[:m.end()] + "\n\t\t\t(hide yes)" + text[m.end():]
    open(path, "w").write(text)


def _ref_beside_value(path, ref, dx):
    """Move a part's reference onto its value's line, dx mm to the side."""
    text = open(path).read()
    k = text.index(f'(property "Reference" "{ref}"')
    start = text.rfind("\n\t(symbol\n", 0, k)
    v = re.compile(r'\(property "Value" "[^"]*"\n\t\t\t\(at ([-\d.]+) ([-\d.]+) [-\d.]+\)').search(text, start)
    r = re.compile(r'(\(property "Reference" "%s"\n\t\t\t\(at )[-\d.]+ [-\d.]+ ([-\d.]+)\)' % re.escape(ref)).search(text, start)
    x, y = float(v.group(1)) + dx, float(v.group(2))
    text = text[:r.start()] + f"{r.group(1)}{x:.3f} {y:.3f} {r.group(2)})" + text[r.end():]
    open(path, "w").write(text)


def _board_only(path, refs):
    """Out of the BOM and placement files: copper-only parts (test pads), and
    the hand-fitted Extended parts (HAND_SMD), so JLC places Basic parts only."""
    text = open(path).read()
    for ref in refs:
        k = text.index(f'(property "Reference" "{ref}"')
        start = text.rfind("\n\t(symbol\n", 0, k)
        head = text[start:k]
        head = head.replace("(in_bom yes)", "(in_bom no)").replace("(in_pos_files yes)", "(in_pos_files no)")
        text = text[:start] + head + text[k:]
    open(path, "w").write(text)


def _upgrade_format(path):
    """kicad-sch-api writes the KiCad 9 file format; let KiCad 10 resave both
    files so the editor doesn't announce a conversion on every open."""
    cli = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
    for cmd in (["sch", "upgrade", path], ["sym", "upgrade", DOWSY_SYM]):
        subprocess.run([cli, *cmd], check=True, capture_output=True)


PROJECT_LIBS = ("dowsy", "kifab", "jlcpcb")
KIFAB_SYM = os.path.join(HERE, "lib", "kifab", "kifab.kicad_sym")
DOWSY_SYM = os.path.join(HERE, "lib", "dowsy", "dowsy.kicad_sym")


def _top_blocks(text, start):
    """(name, start, end) of each (symbol "...") directly inside the list at `start`."""
    blocks, depth, i, in_str, esc, open_at = [], 0, start, False, False, None
    while i < len(text):
        ch = text[i]
        if in_str:
            esc = (ch == "\\") and not esc
            if ch == '"' and not esc:
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "(":
            depth += 1
            if depth == 2:
                open_at = i
        elif ch == ")":
            if depth == 2 and text.startswith('(symbol "', open_at):
                name = text[open_at + 9: text.index('"', open_at + 9)]
                blocks.append((name, open_at, i + 1))
            depth -= 1
            if depth == 0:
                break
        i += 1
    return blocks


def _vendor_symbols(path):
    """Make the schematic self-contained, as kifab requires.

    KiCad-library symbols (Device:R, ...) are copied into the project library
    lib/dowsy/dowsy.kicad_sym; power symbols switch to the project's kifab
    library. The schematic is repointed at them, so a clone of the repo needs
    no global libraries and ERC finds no library mismatches.
    """
    text = open(path).read()
    kifab = open(KIFAB_SYM).read()
    kifab_blocks = {n: kifab[a:b] for n, a, b in _top_blocks(kifab, 0)}
    lib_at = text.index("(lib_symbols")
    vendored = {}
    for name, a, b in reversed(_top_blocks(text, lib_at)):
        lib, _, sym = name.partition(":")
        if lib in PROJECT_LIBS:
            continue
        block = text[a:b]
        if lib == "power" and sym in kifab_blocks:
            new_id = f"kifab:{sym}"
            block = kifab_blocks[sym].replace(f'(symbol "{sym}"', f'(symbol "{new_id}"', 1)
        else:
            new_id = f"dowsy:{sym}"
            vendored[sym] = block.replace(f'(symbol "{name}"', f'(symbol "{sym}"', 1)
            block = block.replace(f'(symbol "{name}"', f'(symbol "{new_id}"', 1)
        text = text[:a] + block + text[b:]
        text = text.replace(f'(lib_id "{name}")', f'(lib_id "{new_id}")')
    open(path, "w").write(text)

    os.makedirs(os.path.dirname(DOWSY_SYM), exist_ok=True)
    body = "\n".join(vendored[k] for k in sorted(vendored))
    open(DOWSY_SYM, "w").write(
        '(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "dowsy_schematic_py")\n'
        f"\t{body}\n)\n"
    )


def _hide_fields(path, names):
    """Keep supplier fields in the file but off the drawing."""
    text = open(path).read()
    for name in names:
        text = re.sub(
            r'(\(property "%s" "[^"]*"\s*\(at [^)]*\)\s*\(effects)' % re.escape(name),
            r"\1 (hide yes)",
            text,
        )
    open(path, "w").write(text)


if __name__ == "__main__":
    main()
