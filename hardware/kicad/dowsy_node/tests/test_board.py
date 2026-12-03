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
from parts import ANTENNA_KEEPOUT, POWER_NETS, RJ_PORT_PADS, SUPPLY_NETS, short_value  # noqa: E402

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
            net = _find(p, "net")
            out.append(dict(num=p[1], kind=p[2], xy=self.to_board(px, py), size=size,
                            drill=float(drill[0][1]) if drill and len(drill[0]) > 1 else None,
                            net=net[0][-1].lstrip("/") if net else ""))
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
    assert w <= 100 and h <= 100, (w, h)    # JLC's 100 x 100 base price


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
        if ref.startswith(("H", "LOGO", "QR")):
            continue
        texts = _silk_texts(f.node)
        has_ref = ("Reference", ref) in texts or ("user", ref) in texts
        values = [s for k, s in texts if k in ("Value", "user") and s not in (ref, "${REFERENCE}")]
        if not has_ref or short_value(ref) not in values:
            missing.append(ref)
    assert not missing, sorted(missing)


def test_power_track_widths(pcb):
    """Power nets are routed in the 0.5 mm net class; 3V3 and GND (GND is
    poured on both layers; 3V3 peaks ~0.4 A) in the 0.3 mm Supply class. Only
    short neck-downs (under 1.2 mm) may be narrower: escapes from fine-pitch
    pads such as U2.GND between its two VBAT pins."""
    narrow = []
    for seg in _find(pcb, "segment"):
        net = _find(seg, "net")[0][1].lstrip("/")
        need = 0.5 if net in POWER_NETS else 0.3 if net in SUPPLY_NETS else None
        if need is None:
            continue
        w = float(_find(seg, "width")[0][1])
        (x1, y1), (x2, y2) = _xy(_find(seg, "start")[0]), _xy(_find(seg, "end")[0])
        if w < need - 1e-6 and not math.hypot(x2 - x1, y2 - y1) < 1.2:
            narrow.append((net, w))
    assert not narrow, sorted(set(narrow))


def test_no_loose_silk_dots(pcb):
    """Polarity comes from the footprints' own markings; no extra dots that
    could contradict them (final review: LED anode dots vs cathode bracket)."""
    dots = [c for c in _find(pcb, "gr_circle") if _find(c, "layer")[0][1] in ("F.SilkS", "B.SilkS")]
    assert not dots


def _pad(fps, ref, num):
    return next(p["xy"] for p in fps[ref].pads() if p["num"] == num)


def _nearest(fps, ref, xy):
    return min(math.hypot(p["xy"][0] - xy[0], p["xy"][1] - xy[1]) for p in fps[ref].pads())


def test_decoupling_at_pins(fps):
    """Each supply pin has its capacitor beside it: the 4809's VCC/AVCC pads,
    the SX1262's VDD and the ESP-12F's VCC."""
    for cap, ref, pad, limit in (("C7", "U7", "14", 3.0), ("C8", "U7", "42", 3.0), ("C9", "U7", "28", 3.0),
                                 ("C14", "U6", "3", 4.0), ("C18", "U8", "8", 4.0),
                                 # and the ESP's 22 uF bulk for its WiFi bursts (spec: "near it")
                                 ("C17", "U8", "8", 6.0)):
        d = _nearest(fps, cap, _pad(fps, ref, pad))
        assert d <= limit, f"{cap} is {d:.1f} mm from {ref}.{pad}"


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
    # The RJ11 contacts (J3, J4) sit 1 mm apart: they share one pinout legend
    # instead (test_port_legends).
    for ref in ("J1", "J2", "J5", "J7", "J8", "J9"):
        for p in fps[ref].pads():
            px, py = p["xy"]
            near = [s for (x, y), s in texts if math.hypot(x - px, y - py) < 4.5]
            if not near:
                missing.append(f"{ref}.{p['num']}")
    assert not missing, missing


OVERLAP_OK = {("J3", "J4")}   # J4, the single-probe build's jack, sits under the block by design


def test_no_part_overlap(fps):
    """No two parts' bodies (pads + outline graphics) overlap."""
    real = {r: f for r, f in fps.items() if not r.startswith(("H", "LOGO", "QR"))}
    boxes = {r: f.body() for r, f in real.items()}
    clash = []
    refs = sorted(boxes)
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            A, B = boxes[a], boxes[b]
            if (a, b) not in OVERLAP_OK and A[0] < B[2] and B[0] < A[2] and A[1] < B[3] and B[1] < A[3]:
                clash.append((a, b))
    assert not clash, clash


def test_part_spacing(fps):
    """Hand-solderable: at least 0.75 mm between neighbouring parts' outlines
    (pads, fab, courtyard and silkscreen outline), the gap the 4.5 mm rows keep."""
    real = {r: f for r, f in fps.items() if not r.startswith(("H", "LOGO", "QR"))}
    boxes = {r: f.courtyard(layers=("F.CrtYd", "F.Fab", "F.SilkS"), with_pads=True) for r, f in real.items()}
    tight = []
    refs = sorted(boxes)
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            A, B = boxes[a], boxes[b]
            gap = math.hypot(max(B[0] - A[2], A[0] - B[2], 0), max(B[1] - A[3], A[1] - B[3], 0))
            if gap < 0.75 and (a, b) not in OVERLAP_OK:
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


def _keepout_box(fps):
    corners = [fps["U8"].to_board(x, y) for x in ANTENNA_KEEPOUT[0::2] for y in ANTENNA_KEEPOUT[1::2]]
    return (min(c[0] for c in corners), min(c[1] for c in corners),
            max(c[0] for c in corners), max(c[1] for c in corners))


def test_antenna_keepout(pcb, fps, outline):
    box = _keepout_box(fps)
    for seg in _find(pcb, "segment"):
        for end in ("start", "end"):
            assert not _inside(_xy(_find(seg, end)[0]), box), "track in antenna keep-out"
    for v in _find(pcb, "via"):
        assert not _inside(_xy(_find(v, "at")[0]), box), "via in antenna keep-out"
    for ref, f in fps.items():
        for p in f.pads():
            assert not _inside(p["xy"], box), f"{ref} pad in antenna keep-out"
    # The antenna end reaches the board edge (flush or overhanging), so no
    # copper sits beyond it either.
    reach = (outline[0] - box[0], outline[1] - box[1], box[2] - outline[2], box[3] - outline[3])
    assert max(reach) >= -0.01, f"antenna keep-out {box} doesn't reach a board edge {outline}"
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


def _segments(pcb):
    for seg in _find(pcb, "segment"):
        yield (_find(seg, "net")[0][1].lstrip("/"), _xy(_find(seg, "start")[0]),
               _xy(_find(seg, "end")[0]), float(_find(seg, "width")[0][1]))


def test_mcu_power_pins_hand_routed(pcb, fps):
    """Freerouting cannot leave the 4809's 0.28 mm supply pads (0.5 mm pitch)
    with a power track. pcb_layout.py pre-routes them: each 3V3 pad runs at
    0.3 mm (the Supply class) to its capacitor; each GND pad necks inward to a
    via under the chip (rev D Task 5)."""
    segs = list(_segments(pcb))
    near = lambda a, b, d: math.hypot(a[0] - b[0], a[1] - b[1]) <= d
    for pad, cap in (("14", "C7"), ("28", "C9"), ("42", "C8")):
        u = _pad(fps, "U7", pad)
        c = next(p["xy"] for p in fps[cap].pads() if p["net"].lstrip("/") == "3V3")
        necks = [s for s in segs if s[0] == "3V3" and s[3] <= 0.3 and (near(s[1], u, 0.5) or near(s[2], u, 0.5))]
        assert necks, f"no neck-down at U7.{pad}"
        runs = [s for s in segs if s[0] == "3V3" and s[3] >= 0.3 and (near(s[1], c, 0.05) or near(s[2], c, 0.05))]
        assert runs, f"no 0.3 mm track from U7.{pad} to {cap}"
    vias = [_xy(_find(v, "at")[0]) for v in _find(pcb, "via") if _find(v, "net")[0][1] == "GND"]
    for pad in ("15", "29", "43"):
        u = _pad(fps, "U7", pad)
        assert any(near(v, u, 1.6) for v in vias), f"no GND via at U7.{pad}"


def test_radio_reset_escape(pcb, fps):
    """RF_RESET is on the SX1262's far side, boxed in by 3V3, TXEN and C14:
    pcb_layout.py gives it a stub and a via within 2 mm of U6.4, so it can
    run back under the module on B.Cu (rev D Task 5)."""
    u = _pad(fps, "U6", "4")
    vias = [_xy(_find(v, "at")[0]) for v in _find(pcb, "via") if _find(v, "net")[0][1] == "/RF_RESET"]
    assert any(math.hypot(v[0] - u[0], v[1] - u[1]) <= 2.0 for v in vias)


def test_min_track_width(pcb):
    """No track under the JLC rules' 0.127 mm (Freerouting necks fine-pitch
    pin entries to 0.10-0.12 mm; route.py widens them)."""
    thin = sorted({float(_find(s, "width")[0][1]) for s in _find(pcb, "segment")
                   if float(_find(s, "width")[0][1]) < 0.127 - 1e-6})
    assert not thin, thin


def test_net_classes():
    """Signals route at 0.2 mm, 3V3/GND at 0.3 mm, power at 0.5 mm, all with
    0.2 mm clearance (the JLC rules' track-to-pad minimum), so the 4809's 48
    pins and 24 probe nets fit on two layers."""
    pro = json.loads((BOARD.parent / "dowsy_node.kicad_pro").read_text())
    cls = {c["name"]: c for c in pro["net_settings"]["classes"]}
    assert {n: cls[n]["track_width"] for n in ("Default", "Supply", "Power")} == {
        "Default": pytest.approx(0.2), "Supply": pytest.approx(0.3), "Power": pytest.approx(0.5)}
    assert all(c["clearance"] == pytest.approx(0.2) for c in cls.values())
    pats = {(p["netclass"], p["pattern"]) for p in pro["net_settings"]["netclass_patterns"]}
    assert ("Supply", "/3V3") in pats and ("Supply", "GND") in pats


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


def _clearance(a, b):
    """Edge-to-edge gap of two pads, each taken as a circle round its larger side."""
    (ax, ay), (bx, by) = a["xy"], b["xy"]
    return math.hypot(ax - bx, ay - by) - max(a["size"]) / 2 - max(b["size"]) / 2


def test_alt_jack_clear_of_block(fps):
    """Review Focus 3: J4 overlaps J3 by design; its pads must clear J3's pads
    of other nets by >= 0.25 mm (same-net pads may coincide)."""
    tight = []
    for a in fps["J4"].pads():
        for b in fps["J3"].pads():
            if a["net"] and a["net"] == b["net"]:
                continue
            if _clearance(a, b) < 0.25:
                tight.append((f"J4.{a['num']}", f"J3.{b['num']}", round(_clearance(a, b), 2)))
    assert not tight, tight


def test_alt_jack_on_port_1(fps):
    """J4 carries port 1's nets and opens on the same edge, near port 1's mouth."""
    port1 = [p for p in fps["J3"].pads() if p["num"] in RJ_PORT_PADS[1]]
    px = sum(p["xy"][0] for p in port1) / 4
    assert abs(fps["J4"].x - px) <= 4.0, (fps["J4"].x, px)


def test_radio_apart_from_wifi(fps):
    """The SX1262 sits at least 15 mm from the ESP-12F's antenna."""
    d = _box_point_dist(_keepout_box(fps), (fps["U6"].x, fps["U6"].y))
    assert d >= 15.0, f"U6 is {d:.1f} mm from U8's antenna"


def _port_x(fps, n):
    return sum(p["xy"][0] for p in fps["J3"].pads() if p["num"] in RJ_PORT_PADS[n]) / 4


def test_probe_resistors_by_port(fps):
    """Spec: the probe resistors in a neat row behind the block, grouped per
    port in port order: each port's R3n/R4n/R5n upright, side by side, in
    line with its mouth, behind the block."""
    block_back = fps["J3"].body()[3]
    rows = {}
    for n in range(1, 9):
        group = [fps[f"R{k}{n}"] for k in (3, 4, 5)]
        assert all(round(f.rot) % 180 == 90 for f in group), n
        assert len({round(f.y, 2) for f in group}) == 1, f"port {n} group not in one row"
        assert group[0].x < group[1].x < group[2].x, n
        assert abs(group[1].x - _port_x(fps, n)) <= 3.0, f"port {n} group off its mouth"
        assert group[0].y > block_back, n
        rows.setdefault(round(group[0].y, 2), []).append(n)
    for ports in rows.values():
        xs = [fps[f"R4{n}"].x for n in ports]
        assert xs == sorted(xs), ports


def test_port_legends(pcb, fps):
    """Spec: port numbers at the block's mouths and the pinout legend once.
    The block covers the front silkscreen at its mouths, so the numbers go on
    the back there, one per mouth column (lower port / upper port); each
    resistor group carries its port number on the front."""
    back = [(_xy(_find(t, "at")[0]), t[1]) for t in _find(pcb, "gr_text")
            if _find(t, "layer")[0][1] == "B.SilkS"]
    front = [(_xy(_find(t, "at")[0]), t[1]) for t in _find(pcb, "gr_text")
             if _find(t, "layer")[0][1] == "F.SilkS"]
    for n in range(1, 5):
        label = f"{n}/{n + 4}"
        hits = [xy for xy, s in back if s == label]
        assert len(hits) == 1 and abs(hits[0][0] - _port_x(fps, n)) <= 2.0, label
    for n in range(1, 9):
        r4 = fps[f"R4{n}"]
        assert any(s == str(n) and math.hypot(x - r4.x, y - r4.y) <= 6.0 for (x, y), s in front), n
    legends = [s for _, s in back + front if "TRIG" in s and "ECHO" in s]
    assert len(legends) == 1, legends


QR_URL = "https://dowsy.starstucklab.com"
QR_MODULE, QR_QUIET = 0.5, 3     # mm per module; light modules of border


def _silk_shapes(f, layer):
    """Board-coordinate boxes (x0, y0, x1, y1) of a footprint's filled
    fp_rect / fp_poly graphics on one layer."""
    out = []
    for kind in ("fp_rect", "fp_poly"):
        for g in _find(f.node, kind):
            if _find(g, "layer")[0][1] != layer:
                continue
            if kind == "fp_rect":
                pts = [_xy(_find(g, "start")[0]), _xy(_find(g, "end")[0])]
            else:
                pts = [_xy(p) for p in _find(_find(g, "pts")[0], "xy")]
            bpts = [f.to_board(x, y) for x, y in pts]
            xs, ys = [p[0] for p in bpts], [p[1] for p in bpts]
            out.append((min(xs), min(ys), max(xs), max(ys)))
    return out


def test_back_logo_centred_and_large(fps, outline):
    """The Starstuck Lab mark sits in the middle of the back, about 20 mm tall."""
    logo = fps["LOGO1"]
    assert _find(logo.node, "layer")[0][1] == "B.Cu"
    boxes = _silk_shapes(logo, "B.SilkS")
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    cx, cy = (outline[0] + outline[2]) / 2, (outline[1] + outline[3]) / 2
    assert abs((x0 + x1) / 2 - cx) < 0.5 and abs((y0 + y1) / 2 - cy) < 0.5, ((x0 + x1) / 2, (y0 + y1) / 2)
    assert y1 - y0 >= 19.0, y1 - y0


def test_back_qr_code(fps, outline):
    """A QR code to the project site in a corner of the back, dark modules as
    bare solder mask inside white silk, and reading correctly from the back."""
    sys.path.insert(0, "/Applications/KiCad/KiCad.app/Contents/SharedSupport/scripting/plugins")
    qrcode = pytest.importorskip("kicad_qrcode")
    qr = qrcode.QRCode()
    qr.setTypeNumber(3)
    qr.setErrorCorrectLevel(qrcode.ErrorCorrectLevel.M)
    qr.addData(QR_URL)
    qr.make()
    n = qr.getModuleCount()

    f = fps["QR1"]
    assert _find(f.node, "layer")[0][1] == "B.Cu"
    boxes = _silk_shapes(f, "B.SilkS")
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    side = (n + 2 * QR_QUIET) * QR_MODULE
    assert x1 - x0 == pytest.approx(side, abs=0.01) and y1 - y0 == pytest.approx(side, abs=0.01)
    # in a corner (the M3 hole takes the very corner): within 10 mm of two
    # adjacent board edges
    near = [x0 - outline[0] <= 10, outline[2] - x1 <= 10, y0 - outline[1] <= 10, outline[3] - y1 <= 10]
    assert (near[0] or near[1]) and (near[2] or near[3]), (x0, y0, x1, y1)

    def light(bx, by):
        return any(b[0] - 1e-6 <= bx <= b[2] + 1e-6 and b[1] - 1e-6 <= by <= b[3] + 1e-6 for b in boxes)

    wrong = []
    for r in range(-QR_QUIET, n + QR_QUIET):
        for c in range(-QR_QUIET, n + QR_QUIET):
            # seen from the back the board's x runs right to left
            bx = x1 - (c + QR_QUIET + 0.5) * QR_MODULE
            by = y0 + (r + QR_QUIET + 0.5) * QR_MODULE
            dark = 0 <= r < n and 0 <= c < n and qr.isDark(r, c)
            if light(bx, by) == dark:
                wrong.append((r, c))
    assert not wrong, f"{len(wrong)} modules wrong, first {wrong[:5]}"
