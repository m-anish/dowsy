"""The project's own footprints for rev D's modules, read from lib/dowsy/dowsy.pretty.

Run after `make footprints`:

    .venv/bin/python -m pytest -q tests/test_footprints.py
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from netlist import _find, _sexp  # noqa: E402

LIB = HERE / "lib" / "dowsy" / "dowsy.pretty"


def pads_of(name):
    """{pad number: dict(x, y, w, h, drill)} of a footprint in dowsy.pretty."""
    node = _sexp((LIB / f"{name}.kicad_mod").read_text())
    out = {}
    for p in _find(node, "pad"):
        at = _find(p, "at")[0]
        w, h = (float(v) for v in _find(p, "size")[0][1:3])
        if len(at) > 3 and round(float(at[3])) % 180 == 90:
            w, h = h, w
        d = _find(p, "drill")
        drill = None
        if d and len(d[0]) > 1:
            drill = min(float(v) for v in d[0][1:] if v not in ("oval",))
        if p[1] in out:          # keep the first of any repeated number
            continue
        out[p[1]] = dict(x=float(at[1]), y=float(at[2]), w=w, h=h, drill=drill, kind=p[2])
    return out


def test_sx1262_pad_order():
    """Review Focus 2: the datasheet draws the module from the back. Top view:
    pad 1 top-left, 1-8 down the left side, 9-16 up the right (16 at the top),
    2.0 mm pitch, inner pad edges 13.83 mm apart (the datasheet land pattern;
    the pads are grown outward for hand soldering)."""
    pads = pads_of("IndieSemiC_ISC-SX1262-B")
    assert sorted(pads, key=int) == [str(n) for n in range(1, 17)]
    left = [pads[str(n)] for n in range(1, 9)]
    right = [pads[str(n)] for n in range(16, 8, -1)]
    assert all(p["x"] < 0 for p in left) and all(p["x"] > 0 for p in right)
    for col in (left, right):
        ys = [p["y"] for p in col]
        assert all(abs((b - a) - 2.0) < 0.01 for a, b in zip(ys, ys[1:]))
    inner = (right[0]["x"] - right[0]["w"] / 2) - (left[0]["x"] + left[0]["w"] / 2)
    assert abs(inner - 13.83) < 0.05
    assert abs(left[0]["y"] - right[0]["y"]) < 0.01


def test_s09_pads_generous():
    """Review Focus 1: drawn from photos, so the pads are long enough to forgive
    a misjudged pad position."""
    pads = pads_of("SRBI-S09")
    assert sorted(pads) == ["1", "2", "3", "4", "5"]
    assert all(max(p["w"], p["h"]) >= 2.4 for p in pads.values())


def test_rj_block_ports():
    from parts import RJ_PORT_PADS
    pads = pads_of("RJ11_8P_MJ5964B")
    assert sorted(RJ_PORT_PADS) == list(range(1, 9))
    for port, nums in RJ_PORT_PADS.items():
        assert len(set(nums)) == 4 and set(nums) <= set(pads), port
    plated = [p for p in pads.values() if p["kind"] == "thru_hole"]
    assert plated
    for p in plated:
        assert (min(p["w"], p["h"]) - p["drill"]) / 2 >= 0.25 - 1e-6, p


def test_esp_vendored():
    pads = pads_of("ESP-12E")
    assert {str(n) for n in range(1, 23)} <= set(pads)


def _silk_pad_gaps(name):
    """(gap mm, line, pad) for each front-silk line against each round pad."""
    import math
    node = _sexp((LIB / f"{name}.kicad_mod").read_text())
    pads = []
    for p in _find(node, "pad"):
        at, size = _find(p, "at")[0], _find(p, "size")[0]
        pads.append((float(at[1]), float(at[2]), float(size[1]) / 2))
    out = []
    for ln in _find(node, "fp_line"):
        if _find(ln, "layer")[0][1] != "F.SilkS":
            continue
        (sx, sy), (ex, ey) = (tuple(float(v) for v in _find(ln, k)[0][1:3]) for k in ("start", "end"))
        w = float((_find(ln, "width") or _find(_find(ln, "stroke")[0], "width"))[0][1])
        for px, py, r in pads:
            dx, dy = ex - sx, ey - sy
            L2 = dx * dx + dy * dy
            u = 0 if L2 == 0 else max(0, min(1, ((px - sx) * dx + (py - sy) * dy) / L2))
            d = math.hypot(px - sx - u * dx, py - sy - u * dy) - r - w / 2
            out.append((d, (sx, sy, ex, ey), (px, py)))
    return out


def test_rj_block_silk_clears_pads():
    """KiCad's 'Pad to Silkscreen' rule: 0.15 mm. JLC's outline ran 0.075 mm
    past the locating pegs and 0.1 mm off the shield pins."""
    close = [(round(d, 3), ln, p) for d, ln, p in _silk_pad_gaps("RJ11_8P_MJ5964B") if d < 0.15]
    assert not close, close
