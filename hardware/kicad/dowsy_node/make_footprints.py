"""Generate the project's own footprints into lib/dowsy/dowsy.pretty.

Run with KiCad's bundled Python (it ships pcbnew):

    $KPY make_footprints.py

- Logo_StarstuckLab_<h>mm: the Starstuck Lab star-and-sapling mark as filled
  silkscreen, traced from lib/dowsy/art/starstucklab_logo_black_white.svg.
- Copies of the KiCad-library footprints the board uses (JST-XH, pin header,
  test pad, M3 hole) and their 3D models, so the project is self-contained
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
    ("Connector_JST", "JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical"),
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


if __name__ == "__main__":
    logo(5.0)
    logo(7.5)
    for lib, name in VENDORED:
        vendor(lib, name)
    jack()
