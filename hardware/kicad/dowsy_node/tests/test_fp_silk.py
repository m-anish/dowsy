"""make_footprints clips vendored silkscreen lines clear of round pads."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fp_silk import clip_silk

FP = """(module x
\t(fp_line (start -5.00 0.00) (end 5.00 0.00) (layer F.SilkS) (width 0.20))
\t(fp_line (start -5.00 3.00) (end 5.00 3.00) (layer F.Fab) (width 0.20))
\t(pad 1 thru_hole circle (at 0.00 0.50 0.00) (size 1.00 1.00) (layers *.Cu *.Mask)(drill 0.6))
)
"""


def lines(text):
    return [tuple(float(v) for v in m) for m in
            re.findall(r"\(fp_line \(start (\S+) (\S+)\) \(end (\S+) (\S+)\) \(layer F\.SilkS\)", text)]


def test_line_through_a_pad_keepout_is_split_round_it():
    # pad r 0.5 at 0.5 above the line: keep 0.5 + 0.15 + 0.1 = 0.75 from its
    # centre, so cut |x| < sqrt(0.75^2 - 0.5^2) = 0.559
    out = lines(clip_silk(FP, clear=0.15))
    assert len(out) == 2
    (a, b) = sorted(out)
    assert a[0] == -5.0 and b[2] == 5.0
    assert -0.62 < a[2] < -0.559 and 0.559 < b[0] < 0.62


def test_other_layers_and_clear_lines_untouched():
    out = clip_silk(FP.replace("(at 0.00 0.50 0.00)", "(at 0.00 2.00 0.00)"), clear=0.15)
    assert lines(out) == [(-5.0, 0.0, 5.0, 0.0)]
    assert "(layer F.Fab)" in out
