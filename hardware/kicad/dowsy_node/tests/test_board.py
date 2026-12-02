"""Mechanical and routing intent of dowsy_node.kicad_pcb.

Reads the board file directly (no pcbnew needed), and KiCad's DRC report for
the unrouted count. Run after `make route`:

    .venv/bin/python -m pytest -q tests/test_board.py
"""

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from netlist import _find, _sexp  # noqa: E402
from parts import ANTENNA_KEEPOUT, POWER_NETS, short_value  # noqa: E402

BOARD = HERE / "dowsy_node.kicad_pcb"
KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


def _xy(node):
    return float(node[1]), float(node[2])


def _rot(px, py, deg):
    """KiCad footprint rotation (degrees, counter-clockwise on screen, y down)."""
    r = math.radians(deg)
    return px * math.cos(r) + py * math.sin(r), -px * math.sin(r) + py * math.cos(r)


class Footprint:
    def __init__(self, node):
        self.lib_id = node[1]
        at = _find(node, "at")[0]
        self.x, self.y = float(at[1]), float(at[2])
        self.rot = float(at[3]) if len(at) > 3 else 0.0
        self.ref = next(p[2] for p in _find(node, "property") if p[1] == "Reference")
        self.node = node

    def to_board(self, px, py):
        dx, dy = _rot(px, py, self.rot)
        return self.x + dx, self.y + dy

    def pads(self):
        out = []
        for p in _find(self.node, "pad"):
            px, py = _xy(_find(p, "at")[0])
            size = [float(v) for v in _find(p, "size")[0][1:3]]
            drill = _find(p, "drill")
            at = _find(p, "at")[0]
            angle = float(at[3]) if len(at) > 3 else self.rot   # pad orientation on the board
            if round(angle) % 180 == 90:
                size = size[::-1]
            out.append(dict(num=p[1], kind=p[2], xy=self.to_board(px, py), size=size,
                            drill=float(drill[0][1]) if drill and len(drill[0]) > 1 else None))
        return out

    def body(self):
        """Bounding box of pads plus F.CrtYd/F.Fab graphics. JLC footprints mostly
        have no courtyard; their fab outline is the body. Silkscreen is left out:
        JLC silk outlines overhang the body and may touch a neighbour's."""
        return self.courtyard(layers=("F.CrtYd", "F.Fab"), with_pads=True)

    def courtyard(self, layers=("F.CrtYd",), with_pads=False):
        """Bounding box (x0, y0, x1, y1) of F.CrtYd graphics, or of the pads."""
        pts = []
        for kind in ("fp_line", "fp_rect", "fp_circle", "fp_poly"):
            for g in _find(self.node, kind):
                layer = _find(g, "layer")
                if not layer or layer[0][1] not in layers:
                    continue
                if kind == "fp_circle":
                    cx, cy = _xy(_find(g, "center")[0])
                    ex, ey = _xy(_find(g, "end")[0])
                    r = math.hypot(ex - cx, ey - cy)
                    pts += [(cx - r, cy - r), (cx + r, cy + r), (cx - r, cy + r), (cx + r, cy - r)]
                elif kind == "fp_poly":
                    pts += [_xy(xy) for xy in _find(_find(g, "pts")[0], "xy")]
                else:
                    pts += [_xy(_find(g, "start")[0]), _xy(_find(g, "end")[0])]
        if not pts or with_pads:
            for p in _find(self.node, "pad"):
                px, py = _xy(_find(p, "at")[0])
                w, h = [float(v) for v in _find(p, "size")[0][1:3]]
                pts += [(px - w / 2, py - h / 2), (px + w / 2, py + h / 2)]
        board = [self.to_board(x, y) for x, y in pts]
        xs, ys = [p[0] for p in board], [p[1] for p in board]
        return min(xs), min(ys), max(xs), max(ys)


@pytest.fixture(scope="module")
def pcb():
    return _sexp(BOARD.read_text())


@pytest.fixture(scope="module")
def fps(pcb):
    return {f.ref: f for f in map(Footprint, _find(pcb, "footprint"))}


@pytest.fixture(scope="module")
def outline(pcb):
    pts = []
    for kind in ("gr_line", "gr_rect"):
        for g in _find(pcb, kind):
            if _find(g, "layer")[0][1] == "Edge.Cuts":
                pts += [_xy(_find(g, "start")[0]), _xy(_find(g, "end")[0])]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _inside(pt, box, grow=0.0):
    return box[0] - grow <= pt[0] <= box[2] + grow and box[1] - grow <= pt[1] <= box[3] + grow


def _box_point_dist(box, pt):
    dx = max(box[0] - pt[0], 0, pt[0] - box[2])
    dy = max(box[1] - pt[1], 0, pt[1] - box[3])
    return math.hypot(dx, dy)


def test_outline_size(outline):
    w, h = outline[2] - outline[0], outline[3] - outline[1]
    assert w <= 103 and h <= 50, (w, h)
    # Rev C: 80 x 50 plus a 23 mm strip on the right for the E220 radio.


def _silk_texts(node):
    """(kind, text) of every visible front-silkscreen text owned by a footprint."""
    out = []
    for kind in ("property", "fp_text"):
        for t in _find(node, kind):
            layer = _find(t, "layer")
            hidden = any(isinstance(c, list) and c and c[0] == "hide" and c[-1] == "yes"
                         for c in t[1:]) or any(isinstance(c, list) and c and c[0] == "effects"
                                                and any(isinstance(e, list) and e and e[0] == "hide" and e[-1] == "yes"
                                                        for e in c[1:]) for c in t[1:])
            if layer and layer[0][1] == "F.SilkS" and not hidden:
                out.append((t[1], t[2]))
    return out


def test_silk_labels(fps):
    """Every part shows its reference and its value on the front silkscreen."""
    missing = []
    for ref, f in fps.items():
        if ref.startswith(("H", "LOGO")):
            continue
        texts = _silk_texts(f.node)
        has_ref = ("Reference", ref) in texts or ("user", ref) in texts
        values = [s for k, s in texts if k in ("Value", "user") and s not in (ref, "${REFERENCE}")]
        if not has_ref or short_value(ref) not in values:
            missing.append(ref)
    assert not missing, sorted(missing)


def test_power_track_widths(pcb):
    """Power nets are routed in the 0.5 mm net class. Only short neck-downs
    (under 1.2 mm) may be narrower: the hand-routed U5.IN-U5.EN link, and
    escapes from fine-pitch pads such as U2.GND between its two VBAT pins."""
    narrow = []
    for seg in _find(pcb, "segment"):
        net = _find(seg, "net")[0][1].lstrip("/")
        if net not in POWER_NETS:
            continue
        w = float(_find(seg, "width")[0][1])
        (x1, y1), (x2, y2) = _xy(_find(seg, "start")[0]), _xy(_find(seg, "end")[0])
        if w < 0.5 - 1e-6 and not math.hypot(x2 - x1, y2 - y1) < 1.2:
            narrow.append((net, w))
    assert not narrow, sorted(set(narrow))


def test_jp1_marked_bypass(fps):
    """Fitting JP1 with the boost populated shorts the boost: say so on the board."""
    assert any("BYPASS" in s for _, s in _silk_texts(fps["JP1"].node))


def test_no_loose_silk_dots(pcb):
    """Polarity comes from the footprints' own markings; no extra dots that
    could contradict them (final review: LED anode dots vs cathode bracket)."""
    dots = [c for c in _find(pcb, "gr_circle") if _find(c, "layer")[0][1] in ("F.SilkS", "B.SilkS")]
    assert not dots


BOOST_PARTS = ("U5", "L1", "D2", "C11", "C12", "C13")
BOOST_NETS = {"SW", "VSW", "V5", "FB", "GND"}


def _boost_area(fps):
    xs, ys = [], []
    for ref in BOOST_PARTS:
        for p in fps[ref].pads():
            xs.append(p["xy"][0]); ys.append(p["xy"][1])
    return min(xs) - 1.0, min(ys) - 1.0, max(xs) + 1.0, max(ys) + 1.0


def test_boost_return_plane_clear(pcb, fps):
    """Nothing but boost nets on the bottom layer under the boost core: the hot
    loop's return plane stays whole (final review: EN once cut across it)."""
    area = _boost_area(fps)
    bad = []
    for seg in _find(pcb, "segment"):
        if _find(seg, "layer")[0][1] != "B.Cu":
            continue
        net = _find(seg, "net")[0][1].lstrip("/")
        if net in BOOST_NETS:
            continue
        a, b = _xy(_find(seg, "start")[0]), _xy(_find(seg, "end")[0])
        for k in range(11):
            pt = (a[0] + (b[0] - a[0]) * k / 10, a[1] + (b[1] - a[1]) * k / 10)
            if _inside(pt, area):
                bad.append(net)
                break
    assert not bad, sorted(set(bad))


def test_en_cap_at_module(fps):
    """Espressif: the EN RC sits at the EN pin. C9's EN pad within 8 mm of U4 pin 2."""
    en = next(p["xy"] for p in fps["U4"].pads() if p["num"] == "2")
    c9 = [p["xy"] for p in fps["C9"].pads()]
    assert min(math.hypot(x - en[0], y - en[1]) for x, y in c9) <= 8.0


def test_vias_clear_of_pads(pcb, fps):
    """Every via clears every SMD pad by 0.1 mm, same net included: no via
    ring in a pad's solder-mask opening to wick solder."""
    vias = [_xy(_find(v, "at")[0]) for v in _find(pcb, "via")]
    close = []
    for ref, f in fps.items():
        for p in f.pads():
            if p["kind"] != "smd" or (ref == "U1" and p["num"] == "9"):
                continue
            (x, y), (w, h) = p["xy"], p["size"]
            for vx, vy in vias:
                d = math.hypot(max(abs(vx - x) - w / 2, 0), max(abs(vy - y) - h / 2, 0)) - 0.4
                if d < 0.1:
                    close.append(f"{ref}.{p['num']}")
    assert not close, sorted(set(close))


def test_back_pin_labels(pcb, fps):
    """Every pin of every hand-wired connector has a label beside it on the back
    silkscreen (wires are screwed or plugged in with the board flipped over)."""
    texts = [(_xy(_find(t, "at")[0]), t[1]) for t in _find(pcb, "gr_text")
             if _find(t, "layer") and _find(t, "layer")[0][1] == "B.SilkS"]
    missing = []
    for ref in ("J1", "J2", "J3", "J4", "J5", "J7", "J8"):
        for p in fps[ref].pads():
            if ref in ("J3", "J4") and p["num"] in ("5", "6"):
                continue    # the jacks' locating pegs: mechanical, no net
            px, py = p["xy"]
            near = [s for (x, y), s in texts if math.hypot(x - px, y - py) < 4.5]
            if not near:
                missing.append(f"{ref}.{p['num']}")
    assert not missing, missing


def test_no_part_overlap(fps):
    """No two parts' bodies (pads + outline graphics) overlap."""
    real = {r: f for r, f in fps.items() if not r.startswith(("H", "LOGO"))}
    boxes = {r: f.body() for r, f in real.items()}
    clash = []
    refs = sorted(boxes)
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            A, B = boxes[a], boxes[b]
            if A[0] < B[2] and B[0] < A[2] and A[1] < B[3] and B[1] < A[3]:
                clash.append((a, b))
    assert not clash, clash


def test_part_spacing(fps):
    """Hand-solderable: at least 0.75 mm between neighbouring parts' outlines
    (pads, fab, courtyard and silkscreen outline), the gap the 4.5 mm rows keep."""
    real = {r: f for r, f in fps.items() if not r.startswith(("H", "LOGO"))}
    boxes = {r: f.courtyard(layers=("F.CrtYd", "F.Fab", "F.SilkS"), with_pads=True) for r, f in real.items()}
    tight = []
    refs = sorted(boxes)
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            A, B = boxes[a], boxes[b]
            gap = math.hypot(max(B[0] - A[2], A[0] - B[2], 0), max(B[1] - A[3], A[1] - B[3], 0))
            if gap < 0.75:
                tight.append((a, b, round(gap, 2)))
    assert not tight, tight


def test_mounting_holes(fps, outline):
    holes = [f for f in fps.values() if f.lib_id.endswith(":MountingHole_3.2mm_M3")]
    assert len(holes) == 4
    for h in holes:
        (pad,) = h.pads()
        assert pad["drill"] == pytest.approx(3.2)
        x, y = pad["xy"]
        assert min(x - outline[0], outline[2] - x, y - outline[1], outline[3] - y) >= 3.5, h.ref
        for ref, f in fps.items():
            if f is h or not f.pads():   # the logo is silkscreen only
                continue
            assert _box_point_dist(f.body(), (x, y)) >= 1.6 + 1.0 - 1e-6, f"{ref} crowds {h.ref}"


def test_connector_edges(fps, outline):
    def gap(ref, side):
        b = fps[ref].courtyard()
        return {"top": b[1] - outline[1], "bottom": outline[3] - b[3]}[side]

    bottom = [gap(r, "bottom") for r in ("J1", "J2")]
    top = [gap(r, "top") for r in ("J3", "J4", "J5", "J7")]
    if max(bottom) > 3:  # the screw terminals may be on either long edge, the JSTs opposite
        bottom = [gap(r, "top") for r in ("J1", "J2")]
        top = [gap(r, "bottom") for r in ("J3", "J4", "J5", "J7")]
    assert max(bottom) <= 3 and max(top) <= 3, (bottom, top)


def test_antenna_keepout(pcb, fps):
    u4 = fps["U4"]
    corners = [u4.to_board(x, y) for x in ANTENNA_KEEPOUT[0::2] for y in ANTENNA_KEEPOUT[1::2]]
    box = (min(c[0] for c in corners), min(c[1] for c in corners),
           max(c[0] for c in corners), max(c[1] for c in corners))
    for seg in _find(pcb, "segment"):
        for end in ("start", "end"):
            assert not _inside(_xy(_find(seg, end)[0]), box), "track in antenna keep-out"
    for v in _find(pcb, "via"):
        assert not _inside(_xy(_find(v, "at")[0]), box), "via in antenna keep-out"
    for ref, f in fps.items():
        for p in f.pads():
            assert not _inside(p["xy"], box), f"{ref} pad in antenna keep-out"
    # The antenna strip must hang off the board (Espressif's preferred placement),
    # so no board material, let alone copper, sits under it.
    x0 = min(_xy(_find(g, "start")[0])[0] for g in _find(pcb, "gr_line") if _find(g, "layer")[0][1] == "Edge.Cuts")
    assert box[2] <= x0 + 0.01, "antenna strip is over the board"
    keepouts = []
    for z in _find(pcb, "zone"):
        k = _find(z, "keepout")
        if k:
            rules = {r[0]: r[1] for r in k[0][1:] if isinstance(r, list)}
            if rules.get("copperpour") == "not_allowed" and rules.get("tracks") == "not_allowed":
                keepouts.append(z)
        for fp_ in _find(z, "filled_polygon"):
            for xy in _find(_find(fp_, "pts")[0], "xy"):
                assert not _inside(_xy(xy), box, grow=-0.01), "zone fill in antenna keep-out"
    assert keepouts, "no copper keep-out rule area for the antenna"


def test_no_via_in_smd_pad(pcb, fps):
    """Open vias in SMD pads wick solder away from the joint. Only U1's exposed
    pad carries vias, on purpose (heat)."""
    vias = [_xy(_find(v, "at")[0]) for v in _find(pcb, "via")]
    bad = []
    for ref, f in fps.items():
        for p in f.pads():
            if p["kind"] != "smd" or (ref == "U1" and p["num"] == "9"):
                continue
            (x, y), (w, h) = p["xy"], p["size"]
            hw, hh = w / 2, h / 2                      # size already turned to the pad's orientation
            for vx, vy in vias:
                # the via's 0.8 mm copper disc overlapping the pad, not just its centre inside it
                dx, dy = max(abs(vx - x) - hw, 0), max(abs(vy - y) - hh, 0)
                if math.hypot(dx, dy) < 0.4:
                    bad.append(f"{ref}.{p['num']}")
    assert not bad, sorted(set(bad))


def test_gnd_stitching(pcb):
    """The two GND pours are tied together by more than the routed GND vias."""
    vias = [v for v in _find(pcb, "via") if _find(v, "net")[0][1] == "GND"]
    assert len(vias) >= 40, f"only {len(vias)} GND vias"


def test_all_routed():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "drc.json"
        subprocess.run([KICAD_CLI, "pcb", "drc", "--format", "json", "-o", str(out), str(BOARD)],
                       check=True, capture_output=True)
        report = json.loads(out.read_text())
    unrouted = report.get("unconnected_items", [])
    assert not unrouted, f"{len(unrouted)} unrouted connections"
