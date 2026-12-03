"""route.py grows SMD pads for Freerouting; fine-pitch pads must stay apart."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dsn_pads import add_via_keepouts, grow_smd_pads

TQFP = """
    (padstack Oval[T]Pad_1800.000000x280.000000_um
      (shape (path F.Cu 280 -760 0 760 0))
      (attach off)
    )
    (padstack Rect[T]Pad_1000.000000x600.000000_um
      (shape (rect F.Cu -500 -300 500 300))
      (attach off)
    )
    (padstack Rect[T]Pad_1800.000000x280.000000_um
      (shape (rect F.Cu -900 -140 900 140))
      (attach off)
    )
    (padstack Round[A]Pad_1500.000000_um
      (shape (circle F.Cu 1500))
      (shape (circle B.Cu 1500))
      (attach off)
    )
"""


def shapes(text):
    return re.findall(r"\(shape \((\w+) F\.Cu ([^()]*)\)\)", text)


def test_fine_pitch_oval_keeps_its_width():
    """A 0.28 mm TQFP pad at 0.5 mm pitch grown to 0.58 mm would overlap its
    neighbours, and Freerouting could not escape the 4809 (rev D Task 5)."""
    kind, body = shapes(grow_smd_pads(TQFP))[0]
    vals = [float(v) for v in body.split()]
    assert kind == "path"
    assert vals[0] == 280                      # width unchanged
    assert vals[1:] == [-910, 0, 910, 0]       # lengthened by 0.15 mm each end


def test_fine_pitch_rect_grows_only_along_its_length():
    kind, body = shapes(grow_smd_pads(TQFP))[2]
    assert [float(v) for v in body.split()] == [-1050, -140, 1050, 140]


def test_ordinary_pad_grows_all_round():
    kind, body = shapes(grow_smd_pads(TQFP))[1]
    assert [float(v) for v in body.split()] == [-650, -450, 650, 450]


def test_through_hole_pad_untouched():
    assert "(shape (circle F.Cu 1500))" in grow_smd_pads(TQFP)


STRUCTURE = """  (structure
    (layer F.Cu (type signal))
    (via "Via[0-1]_800:300_um")
    (rule (width 200))
  )
"""


def test_via_keepout_rings_a_fine_pitch_pad():
    # U7.25 at board mm (132.05, 149.11)-(133.85, 149.39); DSN is um with y negated.
    out = add_via_keepouts(STRUCTURE, [(132.05, 149.11, 133.85, 149.39)], margin=0.15)
    for layer in ("F.Cu", "B.Cu"):
        assert f'(via_keepout "" (rect {layer} 131900 -149540 134000 -148960))' in out


def test_via_keepouts_sit_inside_the_structure():
    out = add_via_keepouts(STRUCTURE, [(0, 0, 1, 1)], margin=0)
    assert out.index("via_keepout") < out.index('(via "Via')
    assert out.count("via_keepout") == 2
