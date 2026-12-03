"""Generate the project's own footprints into lib/dowsy/dowsy.pretty.

Run with KiCad's bundled Python (it ships pcbnew):

    $KPY make_footprints.py

- Logo_StarstuckLab_<h>mm: the Starstuck Lab star-and-sapling mark as filled
  silkscreen, traced from lib/dowsy/art/starstucklab_logo_black_white.svg.
- QR_dowsy_starstucklab_com: a QR code to the project site, white silk on the
  light modules so the dark ones are bare solder mask.
- IndieSemiC_ISC-SX1262-B: the LoRa SPI module, castellated, IPEX antenna.
- SRBI-S09: the probe rail's buck-boost module (drawn from photos: UNVERIFIED).
- RJ11_8P_MJ5964B: the 8-port probe block, from JLC's footprint.
- Copies of the KiCad-library footprints the board uses (JST-XH, pin header,
  M3 hole, ESP-12E) and their 3D models, so the project is self-contained
  (kifab requires it): lib/dowsy/dowsy.pretty and lib/dowsy/dowsy.3dshapes.
"""

import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LIB = os.path.join(HERE, "lib", "dowsy", "dowsy.pretty")

mm = pcbnew.FromMM
io = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP)


def V(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def save(fp, name):
    fp.SetFPID(pcbnew.LIB_ID("dowsy", name))
    os.makedirs(LIB, exist_ok=True)  # a .pretty library is just a folder
    io.FootprintSave(LIB, fp)
    print("wrote", os.path.join("lib/dowsy/dowsy.pretty", name + ".kicad_mod"))


# ------------------------------------------------------------ logo
from logo_svg import logo_polygon  # noqa: E402

QR_URL = "https://dowsy.starstucklab.com"
QR_MODULE, QR_QUIET = 0.5, 3   # mm per module; light modules of border


def logo(height=5.0, layer=pcbnew.F_SilkS):
    poly = logo_polygon()
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    s = height / (max(ys) - min(ys))
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    fp = pcbnew.FOOTPRINT(pcbnew.BOARD())
    shape = pcbnew.PCB_SHAPE(fp)
    shape.SetShape(pcbnew.SHAPE_T_POLY)
    shape.SetPolyPoints([V((x - cx) * s, (y - cy) * s) for x, y in poly])
    shape.SetFilled(True)
    shape.SetWidth(0)
    shape.SetLayer(layer)
    fp.Add(shape)
    fp.Reference().SetText("LOGO**")
    fp.Reference().SetVisible(False)
    fp.Value().SetText("Starstuck Lab")
    fp.Value().SetLayer(pcbnew.F_Fab)
    fp.Value().SetVisible(False)
    fp.SetLibDescription("Starstuck Lab mark (star with sapling), filled silkscreen")
    fp.SetKeywords("logo starstuck lab")
    fp.SetAttributes(pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM
                     | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    name = f"Logo_StarstuckLab_{height:g}mm"
    save(fp, name)
    return name


# ------------------------------------------------------------ vendored KiCad footprints
SHARE = "/Applications/KiCad/KiCad.app/Contents/SharedSupport"
VENDORED = (
    ("Connector_JST", "JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical"),
    ("Connector_PinHeader_2.54mm", "PinHeader_1x06_P2.54mm_Vertical"),
    ("Connector_PinHeader_2.54mm", "PinHeader_1x03_P2.54mm_Vertical"),
    ("MountingHole", "MountingHole_3.2mm_M3"),
    ("RF_Module", "ESP-12E"),
)


def vendor(lib, name):
    """Copy a KiCad-library footprint into dowsy.pretty, with its 3D model."""
    import re
    import shutil

    text = open(f"{SHARE}/footprints/{lib}.pretty/{name}.kicad_mod").read()
    shapes = os.path.join(HERE, "lib", "dowsy", "dowsy.3dshapes")
    os.makedirs(shapes, exist_ok=True)

    def model(m):
        src = m.group(1).replace("${KICAD10_3DMODEL_DIR}", f"{SHARE}/3dmodels")
        base = os.path.basename(src)
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(shapes, base))
        return f'(model "${{KIPRJMOD}}/lib/dowsy/dowsy.3dshapes/{base}"'

    text = re.sub(r'\(model "([^"]+)"', model, text)
    os.makedirs(LIB, exist_ok=True)
    open(os.path.join(LIB, f"{name}.kicad_mod"), "w").write(text)
    print("wrote", os.path.join("lib/dowsy/dowsy.pretty", name + ".kicad_mod"))


# ------------------------------------------------------------ probe jack
JACK = "RJ11_DS1133-S40BPX"


def jack():
    """The JLC footprint of the Connfly DS1133-S40BPX 6P4C jack (C77856), with
    pads grown to JLC's 0.25 mm minimum annular ring: contacts 1.3 -> 1.5 mm
    on a 0.85 mm drill, locating pegs 3.0 -> 3.1 mm on 2.5 mm. kifab keeps the
    vendored original untouched (kifab.lock); its 3D model is reused."""
    import re

    src = os.path.join(HERE, "lib", "jlcpcb", "jlcpcb.pretty", "RJ11-TH_DS1133-S40BPX.kicad_mod")
    text = open(src).read()
    text = text.replace("(size 1.300 1.300)", "(size 1.500 1.500)")
    text = text.replace("(size 3.000 3.000)", "(size 3.100 3.100)")
    text = re.sub(r"^\(module \S+", f"(module dowsy:{JACK}", text)
    assert text.count("(size 1.500 1.500)") == 4 and text.count("(size 3.100 3.100)") == 2
    open(os.path.join(LIB, f"{JACK}.kicad_mod"), "w").write(text)
    print("wrote", os.path.join("lib/dowsy/dowsy.pretty", JACK + ".kicad_mod"))


# ------------------------------------------------------------ helpers for module footprints
def smd_pad(fp, num, x, y, w, h):
    p = pcbnew.PAD(fp)
    p.SetNumber(str(num))
    p.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    p.SetShape(pcbnew.PAD_SHAPE_RECT)
    p.SetSize(V(w, h))
    p.SetLayerSet(pcbnew.PAD.SMDMask())
    p.SetPosition(V(x, y))
    fp.Add(p)


def outline(fp, layer, x0, y0, x1, y1, width):
    lines(fp, layer, width, ((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)))


def lines(fp, layer, width, *segments):
    for (a, b) in segments:
        seg = pcbnew.PCB_SHAPE(fp)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(V(*a))
        seg.SetEnd(V(*b))
        seg.SetLayer(layer)
        seg.SetWidth(mm(width))
        fp.Add(seg)


def fab_text(fp, s, x, y, size=0.8, layer=pcbnew.F_Fab):
    t = pcbnew.PCB_TEXT(fp)
    t.SetText(s)
    t.SetLayer(layer)
    t.SetPosition(V(x, y))
    t.SetTextSize(V(size, size))
    t.SetTextThickness(mm(size * 0.15))
    fp.Add(t)


def models(fp, *steps):
    for step in steps:
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = "${KIPRJMOD}/lib/dowsy/dowsy.3dshapes/" + step
        fp.Add3DModel(m)


def finish(fp, name, value, descr, keywords, ref_y, value_y, attrs):
    fp.Reference().SetText("REF**")
    fp.Reference().SetPosition(V(0, ref_y))
    fp.Reference().SetLayer(pcbnew.F_SilkS)
    fp.Value().SetText(value)
    fp.Value().SetPosition(V(0, value_y))
    fp.Value().SetLayer(pcbnew.F_Fab)
    fp.SetLibDescription(descr)
    fp.SetKeywords(keywords)
    fp.SetAttributes(attrs)
    save(fp, name)


# ------------------------------------------------------------ LoRa module
SX1262 = "IndieSemiC_ISC-SX1262-B"


def sx1262():
    """IndieSemiC ISC-SX1262-B (SX1262 LoRa, SPI), datasheets/ISC-SX1262-B.pdf
    figure 9. Top view (shield down on our board, components up).

    Body 16 (x) x 17 (y), origin at its centre. 16 castellated pads at 2.0 mm
    pitch: pad rows 13.83 mm apart inside and 16.06 mm outside, so the pad
    inner pad edges sit at x = +/-6.915; the first pad is 2.262 mm from the top.
    The datasheet draws the pinout from the BACK (pads 1-8 on the right); seen
    from the top, as soldered, pad 1 (ANT) is top-left, 1-8 run down the left
    side and 9-16 up the right side (16 at the top). The Evelta photo agrees:
    ANT and the IPEX socket sit in the top-left corner.

    Pads are 2.0 x 1.0 mm, grown outward from the datasheet's 1.27 mm so a
    hand iron reaches the castellations. The IPEX (U.FL) socket is about
    3.4 mm from the left edge and 2.6 mm from the top (from the photo), marked
    on F.Fab; the antenna is a pigtail plugged into it, so pad 1 stays
    unconnected."""
    fp = pcbnew.FOOTPRINT(pcbnew.BOARD())
    w, h = 16.0, 17.0
    inner = 13.83 / 2                          # pad inner edges, as the datasheet's land pattern
    cx = inner + 1.0                           # 2.0 mm pads grown outward: centre 7.915
    y1 = -h / 2 + 2.262
    for n in range(1, 9):
        smd_pad(fp, n, -cx, y1 + (n - 1) * 2.0, 2.0, 1.0)
    for n in range(9, 17):
        smd_pad(fp, n, cx, y1 + (16 - n) * 2.0, 2.0, 1.0)
    outline(fp, pcbnew.F_Fab, -w / 2, -h / 2, w / 2, h / 2, 0.1)
    # Silkscreen body outline, broken where the castellated pads cross it.
    sx, sy, top = w / 2 + 0.15, h / 2 + 0.15, y1 - 0.5 - 0.3
    lines(fp, pcbnew.F_SilkS, 0.15, ((-sx, -sy), (sx, -sy)), ((-sx, sy), (sx, sy)),
          ((-sx, -sy), (-sx, top)), ((sx, -sy), (sx, top)))
    ix, iy = -w / 2 + 3.4, -h / 2 + 2.6
    outline(fp, pcbnew.F_Fab, ix - 1.5, iy - 1.5, ix + 1.5, iy + 1.5, 0.1)
    fab_text(fp, "IPEX", ix, iy + 2.6)
    dot = pcbnew.PCB_SHAPE(fp)                 # pin 1 mark, above pad 1 outside the body
    dot.SetShape(pcbnew.SHAPE_T_CIRCLE)
    dot.SetCenter(V(-cx, -h / 2 - 0.8))
    dot.SetEnd(V(-cx + 0.25, -h / 2 - 0.8))
    dot.SetFilled(True)
    dot.SetWidth(mm(0.1))
    dot.SetLayer(pcbnew.F_SilkS)
    fp.Add(dot)
    m = 0.25
    outline(fp, pcbnew.F_CrtYd, -cx - 1.0 - m, -h / 2 - m, cx + 1.0 + m, h / 2 + m, 0.05)
    models(fp, "IndieSemiC_ISC-SX1262-B.step")
    finish(fp, SX1262, "ISC-SX1262-B",
           "IndieSemiC ISC-SX1262-B LoRa module (SX1262, SPI), 16 x 17 mm, 16 castellated pads at 2.0 mm, IPEX antenna",
           "LoRa SX1262 IndieSemiC 868 SPI", 0, 2.0, pcbnew.FP_SMD)


# ------------------------------------------------------------ probe 5 V module
S09 = "SRBI-S09"


def s09():
    """SRBI-S09 automatic buck-boost module (SEPIC, 5 V set by its solder
    jumper), soldered flat by its 5 castellated half-holes.

    UNVERIFIED: no drawing is published. Drawn from the ifuturetech product
    photos (2026-12-02), scaled from a ~19 x 14 mm body. Check against a real
    module before the board is ordered (README "Before ordering").

    Top view (components up), body 19 (x) x 14 (y), origin at its centre. The
    half-holes sit on the two short edges:
      right edge (x = +9.5): 1 EN 1.5 mm from the top corner, 2 VIN+ 2.5 mm
        below it, 3 VIN- 1.5 mm from the bottom corner;
      left edge (x = -9.5): 5 VOUT- level with VIN+, 4 VOUT+ level with VIN-.
    Pads are 2.6 x 1.4 mm, 1.8 mm under the body and 0.8 mm beyond its edge,
    generous so a misjudged position still lands on the castellation."""
    fp = pcbnew.FOOTPRINT(pcbnew.BOARD())
    w, h = 19.0, 14.0
    px = w / 2 - 0.5
    for num, x, y in ((1, px, -5.5), (2, px, -3.0), (3, px, 5.5), (4, -px, 5.5), (5, -px, -3.0)):
        smd_pad(fp, num, x, y, 2.6, 1.4)
    outline(fp, pcbnew.F_Fab, -w / 2, -h / 2, w / 2, h / 2, 0.1)
    outline(fp, pcbnew.F_SilkS, -w / 2 + 2.3, -h / 2 - 0.15, w / 2 - 2.3, h / 2 + 0.15, 0.15)
    for s, x, y in (("EN", px - 3.4, -5.5), ("IN+", px - 3.8, -3.0), ("IN-", px - 3.8, 5.5),
                    ("OUT+", -px + 4.2, 5.5), ("OUT-", -px + 4.2, -3.0)):
        fab_text(fp, s, x, y, size=1.0, layer=pcbnew.F_SilkS)
    fab_text(fp, "UNVERIFIED: check vs real module", 0, 0, size=0.8)
    m = 0.25
    outline(fp, pcbnew.F_CrtYd, -w / 2 - 0.8 - m, -h / 2 - m, w / 2 + 0.8 + m, h / 2 + m, 0.05)
    models(fp, "SRBI-S09.step")
    finish(fp, S09, "SRBI-S09",
           "SRBI-S09 buck-boost 5 V module, ~19 x 14 mm, 5 castellated pads (EN, VIN+, VIN-, VOUT+, VOUT-), drawn from photos",
           "buck boost SEPIC 5V module S09", -2.0, 2.0, pcbnew.FP_SMD)


# ------------------------------------------------------------ 8-port probe block
RJ_BLOCK = "RJ11_8P_MJ5964B"


def rj_block():
    """The JLC footprint of the Heling MJ5964B-B024-HPRDS1 2 x 4 RJ11 6P4C
    block (C19943793), copied like jack(). Its contacts (1.524 mm pads on
    0.914 mm drills, 0.30 mm ring) and shield pins (2.7 on 1.6) already meet
    JLC's 0.25 mm ring. The two 3.2 mm locating pegs come as plated holes with
    no copper ring; they become non-plated holes here. Mouths face +y."""
    import re

    src = os.path.join(HERE, "lib", "jlcpcb", "jlcpcb.pretty", "RJ11-TH_MJ5964B-B024-HPRDS1.kicad_mod")
    text = open(src).read()
    peg = r'\(pad "" thru_hole circle (\(at [^)]*\)) \(size 3\.20 3\.20\) \(drill 3\.20\) \(layers [^)]*\)'
    text, n = re.subn(peg, r'(pad "" np_thru_hole circle \1 (size 3.20 3.20) (drill 3.20) (layers *.Cu *.Mask)', text)
    assert n == 2, n
    # JLC's outline runs 0.075 mm past the pegs and 0.1 mm off the shield
    # pins; clip it to KiCad's 0.15 mm pad-to-silk rule.
    from fp_silk import clip_silk
    text = clip_silk(text)
    text = re.sub(r"^\(module \S+", f"(module dowsy:{RJ_BLOCK}", text)
    if "(model" not in text:
        text = text.rstrip().rstrip(")") + (
            f'\t(model "${{KIPRJMOD}}/lib/dowsy/dowsy.3dshapes/{RJ_BLOCK}.step"\n'
            "\t\t(offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))\n)\n")
    open(os.path.join(LIB, f"{RJ_BLOCK}.kicad_mod"), "w").write(text)
    print("wrote", os.path.join("lib/dowsy/dowsy.pretty", RJ_BLOCK + ".kicad_mod"))


# ------------------------------------------------------------ project-drawn symbols
SRC_SYM = os.path.join(HERE, "lib", "src", "dowsy_src.kicad_sym")

# name: (value, footprint, datasheet, description, left pins, right pins);
# pins are (number, name, KiCad electrical type), drawn top to bottom.
SYMBOLS = {
    "ISC-SX1262-B": (
        "ISC-SX1262-B", f"dowsy:{SX1262}", "datasheets/ISC-SX1262-B.pdf",
        "IndieSemiC ISC-SX1262-B LoRa module (SX1262), SPI, 803-930 MHz, +22 dBm, 3.3 V, IPEX antenna",
        [("3", "3V3", "power_in"), ("4", "~{RESET}", "input"), ("15", "~{NSS}", "input"),
         ("12", "SCK", "input"), ("14", "MOSI", "input"), ("13", "MISO", "output"),
         ("5", "TXEN", "input"), ("11", "RXEN", "input")],
        [("1", "ANT", "passive"), ("10", "BUSY", "output"), ("6", "DIO1", "output"),
         ("7", "DIO2", "bidirectional"), ("8", "DIO3", "bidirectional"),
         ("2", "GND", "power_in"), ("9", "GND", "passive"), ("16", "GND", "passive")]),
    "SRBI-S09": (
        "SRBI-S09", f"dowsy:{S09}", "https://ifuturetech.org/product/srbi-s09-dc-dc-automatic-buck-boost-power-module-5v/",
        "SRBI-S09 automatic buck-boost module, 3-15 V in, 5 V out (solder jumper), 600 mA, EN",
        [("2", "VIN+", "power_in"), ("1", "EN", "input"), ("3", "VIN-", "power_in")],
        [("4", "VOUT+", "power_out"), ("5", "VOUT-", "passive")]),
}


def symbols():
    """Write lib/src/dowsy_src.kicad_sym: the modules KiCad has no symbol for."""
    def prop(k, v, i, y, hide=False):
        return (f'\t\t(property "{k}" "{v}" (id {i}) (at 0 {y:g} 0)\n'
                f'\t\t\t(effects (font (size 1.27 1.27)){" hide" if hide else ""}))\n')

    def pin(num, name, kind, x, y, angle):
        return (f'\t\t\t(pin {kind} line (at {x:g} {y:g} {angle}) (length 2.54)\n'
                f'\t\t\t\t(name "{name}" (effects (font (size 1.27 1.27))))\n'
                f'\t\t\t\t(number "{num}" (effects (font (size 1.27 1.27)))))\n')

    out = ['(kicad_symbol_lib\n\t(version 20211014)\n\t(generator "dowsy")\n']
    for name, (value, fpn, ds, descr, left, right) in SYMBOLS.items():
        rows = max(len(left), len(right))
        top, bot = 2.54 * (rows + 1) / 2, -2.54 * (rows + 1) / 2
        top, bot = round(top / 2.54) * 2.54, round(bot / 2.54) * 2.54
        out.append(f'\t(symbol "{name}" (in_bom yes) (on_board yes)\n')
        out.append(prop("Reference", "U", 0, top + 2.54))
        out.append(prop("Value", value, 1, bot - 2.54))
        out.append(prop("Footprint", fpn, 2, bot - 5.08, True))
        out.append(prop("Datasheet", ds, 3, bot - 7.62, True))
        out.append(prop("ki_description", descr, 4, 0, True))
        out.append(f'\t\t(symbol "{name}_0_1"\n')
        out.append(f'\t\t\t(rectangle (start -10.16 {top:g}) (end 10.16 {bot:g})\n'
                   '\t\t\t\t(stroke (width 0.254) (type default)) (fill (type background)))\n')
        for k, (num, pname, kind) in enumerate(left):
            out.append(pin(num, pname, kind, -12.7, top - 2.54 * (k + 1), 0))
        for k, (num, pname, kind) in enumerate(right):
            out.append(pin(num, pname, kind, 12.7, top - 2.54 * (k + 1), 180))
        out.append('\t\t)\n\t)\n')
    out.append(')\n')
    open(SRC_SYM, "w").write("".join(out))
    print("wrote lib/src/dowsy_src.kicad_sym")


def qr_code(url=QR_URL, module=QR_MODULE, quiet=QR_QUIET, name="QR_dowsy_starstucklab_com"):
    """A QR code as filled F.SilkS rectangles over the light modules, quiet
    zone included: on a dark solder mask the bare mask reads as the dark
    modules, so a phone sees a normal (not inverted) code. One rectangle per
    horizontal run of light modules. Version 3 at level M holds 42 bytes."""
    sys.path.insert(0, os.path.join(SHARE, "scripting", "plugins"))
    import kicad_qrcode as qrcode
    qr = qrcode.QRCode()
    qr.setTypeNumber(3)
    qr.setErrorCorrectLevel(qrcode.ErrorCorrectLevel.M)
    qr.addData(url)
    qr.make()
    n = qr.getModuleCount()
    side = n + 2 * quiet
    half = side * module / 2
    fp = pcbnew.FOOTPRINT(pcbnew.BOARD())

    def dark(r, c):
        return 0 <= r < n and 0 <= c < n and qr.isDark(r, c)

    for r in range(-quiet, n + quiet):
        c = -quiet
        while c < n + quiet:
            if dark(r, c):
                c += 1
                continue
            c0 = c
            while c < n + quiet and not dark(r, c):
                c += 1
            rect = pcbnew.PCB_SHAPE(fp)
            rect.SetShape(pcbnew.SHAPE_T_RECT)
            rect.SetStart(V((c0 + quiet) * module - half, (r + quiet) * module - half))
            rect.SetEnd(V((c + quiet) * module - half, (r + quiet + 1) * module - half))
            rect.SetFilled(True); rect.SetWidth(0); rect.SetLayer(pcbnew.F_SilkS)
            fp.Add(rect)
    fp.Reference().SetText("QR**"); fp.Reference().SetVisible(False)
    fp.Value().SetText(url); fp.Value().SetLayer(pcbnew.F_Fab); fp.Value().SetVisible(False)
    fp.SetLibDescription(f"QR code to {url}: version 3-M, {module:g} mm modules, "
                         f"{side * module:g} mm square with a {quiet}-module quiet zone")
    fp.SetKeywords("qr code url")
    fp.SetAttributes(pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    save(fp, name)
    return name


if __name__ == "__main__":
    logo(5.0)
    logo(7.5)
    logo(20.0)
    qr_code()
    for lib, name in VENDORED:
        vendor(lib, name)
    jack()
    sx1262()
    s09()
    rj_block()
    symbols()
