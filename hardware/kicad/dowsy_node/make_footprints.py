"""Generate the project's own footprints into lib/dowsy/dowsy.pretty.

Run with KiCad's bundled Python (it ships pcbnew):

    $KPY make_footprints.py

- Logo_StarstuckLab_<h>mm: the Starstuck Lab star-and-sapling mark as filled
  silkscreen, traced from lib/dowsy/art/starstucklab_logo_black_white.svg.
- EBYTE_E220-900T22D: the LoRa UART module, soldered by its header pins.
- Copies of the KiCad-library footprints the board uses (JST-XH, pin header,
  M3 hole) and their 3D models, so the project is self-contained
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
    ("MountingHole", "MountingHole_3.2mm_M3"),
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


# ------------------------------------------------------------ LoRa module
E220 = "EBYTE_E220-900T22D"


def e220():
    """EBYTE E220-900T22D (LLCC68 LoRa, UART), from the E220-T series user
    manual section 3.3 (top view, module shield up, header pins down).

    Module 21.0 x 36.0 mm. Pins 1-7 (M0, M1, RXD, TXD, AUX, VCC, GND) in a
    2.54 mm row 1.50 mm from the top edge, pin 1 2.88 mm from the right edge,
    pin 7 2.88 mm from the left. Fixing holes 8-10 (GND here) 3.00 mm from the
    bottom edge, 3.50 / 6.04 / 8.58 mm from the right edge (pin 10 nearest).
    The SMA jack is centred 5.4 mm from the left edge and stands 12.5 mm out of
    the bottom edge. Origin at pin 1. Module holes are 0.9 mm on 1.5 x 2.0 pads;
    here 1.0 mm drills on 1.7 mm pads (0.35 mm ring) take the 0.64 mm header
    pins. Soldering 8-10 too (with header pins) anchors the SMA end against
    antenna torque."""
    fp = pcbnew.FOOTPRINT(pcbnew.BOARD())
    x0, x1, y0, y1 = -18.12, 2.88, -1.50, 34.50      # body, relative to pin 1
    sma_x, sma_w, sma_l = -12.72, 6.2, 12.5

    def pad(num, x, y, square=False):
        p = pcbnew.PAD(fp)
        p.SetNumber(str(num))
        p.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
        p.SetShape(pcbnew.PAD_SHAPE_RECT if square else pcbnew.PAD_SHAPE_CIRCLE)
        p.SetSize(V(1.7, 1.7))
        p.SetDrillSize(V(1.0, 1.0))
        p.SetLayerSet(pcbnew.PAD.PTHMask())
        p.SetPosition(V(x, y))
        fp.Add(p)

    for n in range(1, 8):
        pad(n, -(n - 1) * 2.54, 0.0, square=(n == 1))
    for n, x in ((8, -5.70), (9, -3.16), (10, -0.62)):
        pad(n, x, 31.5)

    def rect(layer, xa, ya, xb, yb, width):
        for (a, b) in (((xa, ya), (xb, ya)), ((xb, ya), (xb, yb)), ((xb, yb), (xa, yb)), ((xa, yb), (xa, ya))):
            seg = pcbnew.PCB_SHAPE(fp)
            seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
            seg.SetStart(V(*a))
            seg.SetEnd(V(*b))
            seg.SetLayer(layer)
            seg.SetWidth(mm(width))
            fp.Add(seg)

    rect(pcbnew.F_Fab, x0, y0, x1, y1, 0.1)
    rect(pcbnew.F_Fab, sma_x - sma_w / 2, y1, sma_x + sma_w / 2, y1 + sma_l, 0.1)
    rect(pcbnew.F_SilkS, x0 - 0.15, y0 - 0.15, x1 + 0.15, y1 + 0.15, 0.15)
    # pin 1 mark: a short bar above pad 1, outside the outline
    bar = pcbnew.PCB_SHAPE(fp)
    bar.SetShape(pcbnew.SHAPE_T_SEGMENT)
    bar.SetStart(V(-1.0, y0 - 0.6))
    bar.SetEnd(V(1.0, y0 - 0.6))
    bar.SetLayer(pcbnew.F_SilkS)
    bar.SetWidth(mm(0.2))
    fp.Add(bar)
    # courtyard: body plus the SMA jack, 0.25 mm around
    m = 0.25
    pts = [(x0 - m, y0 - m), (x1 + m, y0 - m), (x1 + m, y1 + m),
           (sma_x + sma_w / 2 + m, y1 + m), (sma_x + sma_w / 2 + m, y1 + sma_l + m),
           (sma_x - sma_w / 2 - m, y1 + sma_l + m), (sma_x - sma_w / 2 - m, y1 + m),
           (x0 - m, y1 + m)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        seg = pcbnew.PCB_SHAPE(fp)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(V(*a))
        seg.SetEnd(V(*b))
        seg.SetLayer(pcbnew.F_CrtYd)
        seg.SetWidth(mm(0.05))
        fp.Add(seg)
    fp.Reference().SetText("REF**")
    fp.Reference().SetPosition(V((x0 + x1) / 2, 8.0))
    fp.Reference().SetLayer(pcbnew.F_SilkS)
    fp.Value().SetText("E220-900T22D")
    fp.Value().SetPosition(V((x0 + x1) / 2, 17.0))
    fp.Value().SetLayer(pcbnew.F_Fab)
    fp.SetLibDescription("EBYTE E220-900T22D LoRa UART module, 21 x 36 mm, header pins, SMA out of the bottom edge")
    fp.SetKeywords("LoRa LLCC68 E220 868 UART")
    fp.SetAttributes(pcbnew.FP_THROUGH_HOLE)
    # 3D: the module (built in FreeCAD, lib/src/E220-900T22D.FCStd) and a 50 mm
    # right-angle SMA whip screwed onto its jack. Shown: the whip turned flat,
    # parallel to the board and pointing to the board's left along the top edge
    # (how it sits inside the enclosure). Hidden alternative: whip pointing up.
    # All drawn in footprint coordinates, so no offset or rotation.
    for step, show in (("EBYTE_E220-900T22D.step", True),
                       ("Antenna_SMA_RA_868MHz_50mm_Horizontal.step", True),
                       ("Antenna_SMA_RA_868MHz_50mm_Vertical.step", False)):
        m = pcbnew.FP_3DMODEL()
        m.m_Filename = "${KIPRJMOD}/lib/dowsy/dowsy.3dshapes/" + step
        m.m_Show = show
        fp.Add3DModel(m)
    save(fp, E220)


if __name__ == "__main__":
    logo(5.0)
    logo(7.5)
    for lib, name in VENDORED:
        vendor(lib, name)
    jack()
    e220()
