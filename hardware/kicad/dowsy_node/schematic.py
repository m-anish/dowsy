"""Draw dowsy_node.kicad_sch from the SKiDL circuit in circuit.py.

circuit.py owns the connectivity; this file owns the drawing. With ~65 parts a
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
SRC_SYM = os.path.join(HERE, "lib", "src", "dowsy_src.kicad_sym")   # project-drawn symbols (E220)
os.environ.setdefault("KICAD_SYMBOL_DIR", KICAD_SYMBOLS)

import kicad_sch_api as ksa  # noqa: E402

import circuit  # noqa: E402,F401  (builds the SKiDL circuit)
import logo_svg  # noqa: E402
from parts import BOARD_ONLY, DNP, HAND_SMD  # noqa: E402

default_circuit = builtins.default_circuit  # SKiDL installs it as a builtin
ksa.get_symbol_cache().add_library_path(JLC_SYM)
ksa.get_symbol_cache().add_library_path(SRC_SYM)

G = 2.54     # schematic grid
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
        self.sch.set_paper_size("A3")
        self.placed = {}      # ref -> (lib_id, (x, y), rot)
        self.n_pwr = 0
        self.n_flg = 0
        self.parts = {p.ref: p for p in default_circuit.parts}
        self.label_angles = {}  # (name, x, y) -> intended angle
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


# Blocks: (title, x0, y0, x1, y1, rows of (y offset, refs)). A3 is 420 x 297 mm.
BLOCKS = [
    ("SOLAR INPUT & CHARGER  (CN3058E, 81 mA, 0-50 degC window)", 10, 12, 150, 105,
     [(36, ["J1", "D1", "DZ1", "C1", "U1"], 5), (75, ["R1", "R2", "R3", "RT1", "R4", "LED1", "C2"], 6)]),
    ("BATTERY & 3V3  (reverse-polarity FET, RT9080, 2.93 V supervisor)", 150, 12, 275, 105,
     [(36, ["J2", "F1", "Q1", "C3", "C4"], 6), (75, ["U2", "C5", "C6", "U3"], 3)]),
    ("ESP32-C3-WROOM-02", 275, 12, 410, 152,
     [(50, ["U4", "C7", "C8"], 6), (105, ["R5", "C9", "SW1", "SW2", "R6"], 3), (135, ["R7", "R8", "LED2", "R9"], 6)]),
    ("SENSOR SWITCH & 5.1 V BOOST  (soft-start, MT3608, 0R bypass)", 10, 105, 165, 200,
     [(130, ["Q2", "R10", "R11", "C10", "C11"], 6), (172, ["U5", "L1", "D2", "R12", "R13", "C12", "C13", "JP1"], 5)]),
    ("ULTRASONIC PROBES  (AJ-SR04M / JSN-SR04T)", 165, 105, 275, 200,
     [(130, ["J3", "R14", "R16", "R17"], 6), (172, ["J4", "R15", "R18", "R19"], 6)]),
    ("SENSING  (all on VSW)", 275, 152, 410, 200,
     [(178, ["J5", "R20", "R22", "R23", "C15"], 6)]),
    ("PROGRAMMING", 10, 200, 50, 262,
     [(220, ["J8"], 6)]),
    ("LoRa RADIO  (E220-900T22D, 865-867 MHz)  &  RELAY OUTPUT", 50, 200, 165, 262,
     [(217, ["U6", "C16", "C14"], 6), (247, ["J7", "Q3", "D3", "R21"], 6)]),
]

NOTES = [
    "NOTES",
    "1. SENSE_EN_N is open-drain: low = sensors on, high-Z = off (R10 holds Q2's gate at VBAT). Never drive it high.",
    "2. Soft-start: R11/C10 ramp Q2 on over ~1 ms; off takes ~10 ms (R10 x C10), so stop the probes before releasing SENSE_EN_N.",
    "3. Boost: Vout = 0.6 V x (1 + R12/R13) = 0.6 V x (1 + 75k/10k) = 5.10 V.",
    "4. Echo dividers 10k/15k: 5.1 V -> 3.06 V. Bypass build: fit JP1 0R, leave off U5, L1, D2; R16/R18 -> 1k, leave off R17/R19.",
    "5. Charger: I = 1011 x 1.205 V / R1 = 81 mA. RT1 sits beside J2 (it senses the cell). FB is a Kelvin trace to the J2 side of VBAT.",
    "6. Sleep path: only U2, U3 and U1's BAT/FB pins draw from VBAT while SENSE_EN_N is released. U3 watches VBAT (not 3V3) and holds EN below 2.93 V.",
    "7. Radio: IO2 drives M0+M1. Released (ESP32 asleep) R9 holds them high: mode 3, 5 uA sleep. Low = mode 0. Set channel 15/16 (865/866 MHz).",
    "8. Relay: IO4 high turns Q3 on and pulls RELAY- low. R21 keeps it off through reset and sleep. VIN is the J1 input after D1.",
    "9. Drawn by schematic.py from circuit.py (SKiDL); check_netlist.py proves the two agree.",
]


def main():
    s = Sheet()
    for title, x0, y0, x1, y1, rows in BLOCKS:
        s.box(title, x0, y0, x1, y1)
        for y, refs, gap in rows:
            end = s.row(refs, x0 + 2 * G, y, gap * G)
            assert end - gap * G <= x1 + 1, f"{title}: row {refs} ends at {end - gap * G:.0f} > {x1}"
    missing = set(s.parts) - set(s.placed) - {r for r in s.parts if r.startswith("#")}
    assert not missing, f"not drawn: {sorted(missing)}"

    # power flags, out of the way at the foot of the sensing block
    for k, net in enumerate(("VBAT", "VSW", "V5", "3V3", "GND")):
        s.flag(net, ((114 + 4 * k) * G, 76 * G))
    s.text("ERC power flags", (114 * G, 74 * G), size=1.0)

    for k, line in enumerate(NOTES):
        s.text(line, (170, 207 + k * 4.2), size=1.6 if k == 0 else 1.27, bold=(k == 0))

    png = logo_svg.to_png(os.path.join(HERE, "lib", "dowsy", "art", "starstucklab_logo.png"), 600)
    data = base64.b64encode(open(png, "rb").read()).decode()
    s.sch.add_image((395, 250), scale=0.24, data=data)
    s.text("Starstuck Lab", (365, 251), size=2.0, bold=True)

    s.sch.set_title_block(
        title="dowsy node rev C (LoRa, solar, 2 x ultrasonic, relay out)",
        date="2026-12-02", rev="C", company="Starstuck Lab",
        comments={1: "ESP32-C3 + E220 LoRa: tank node (solar), motor node or coordinator (5 V adapter)",
                  2: "Rev A minus the 4-20 mA port; 5.1 V probe boost with 0R bypass",
                  3: "Generated from circuit.py; ERC and netlist checked"})

    out = os.path.join(HERE, "dowsy_node.kicad_sch")
    s.sch.save(out)
    _hide_fields(out, ("LCSC Part", "MPN"))
    _vendor_symbols(out)
    _upgrade_format(out)
    _dnp(out, sorted(DNP))
    _board_only(out, sorted(BOARD_ONLY | HAND_SMD))
    _hide_flag_values(out)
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
