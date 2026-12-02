"""Route dowsy_node.kicad_pcb with Freerouting, then pour GND on both layers.

Run with KiCad's bundled Python after pcb_layout.py:

    $KPY route.py

Specctra DSN out of pcbnew -> freerouting-cli -> SES back into pcbnew. The
hand-routed boost loop is locked in pcb_layout.py, so Freerouting keeps it.
Track widths come from the net classes pcb_layout.py writes into the project
(power nets 0.5 mm, signals 0.25 mm). Freerouting's usage analytics and GUI are
switched off for the run, so nothing about the board leaves this machine.
"""

import os
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "dowsy_node.kicad_pcb")
BUILD = os.path.join(HERE, "build")
sys.path.insert(0, HERE)
from parts import HOLES, H, W, X0, Y0  # noqa: E402
PASSES = "40"
# Freerouting 2.6.0 native CLI (the 2.5.0 build crashes on a GraalVM serialization
# bug). Installed from the GitHub release into ~/.local/opt; override with $FREEROUTING.
FREEROUTING = os.environ.get("FREEROUTING", os.path.expanduser("~/.local/opt/freerouting-cli-2.6.0/freerouting-cli"))

mm = pcbnew.FromMM

os.makedirs(BUILD, exist_ok=True)
dsn, ses = os.path.join(BUILD, "dowsy_node.dsn"), os.path.join(BUILD, "dowsy_node.ses")
for f in (dsn, ses):
    if os.path.exists(f):
        os.remove(f)

board = pcbnew.LoadBoard(BOARD)
assert pcbnew.ExportSpecctraDSN(board, dsn), "DSN export failed"
# No vias inside SMD pads: an open via in a pad wicks solder away from the
# joint (KiCad's DSN export leaves Freerouting free to do it).
text = open(dsn).read()
assert "(control" not in text
text = text.replace("    (rule\n", "    (control\n      (via_at_smd off)\n    )\n    (rule\n", 1)
# Keep vias 0.15 mm off SMD pads of their own net too, so a pad's solder-mask
# opening never reaches a via ring (Freerouting otherwise butts them together).
text = text.replace("      (clearance 50 (type smd_smd))\n",
                    "      (clearance 50 (type smd_smd))\n      (clearance 150 (type smd_via_same_net))\n", 1)
assert "(via_at_smd off)" in text


def grow_smd_pads(text, grow=150):
    """Grow every top-only (SMD) padstack by `grow` um per side, for routing only.

    Freerouting ignores same-net via-to-pad clearance and butts vias against
    SMD pads. Seen larger, pads keep vias (and other copper) 0.15 mm further
    off; traces still end at the pad centre. KiCad keeps the real pads.
    """
    import re

    def shape(m):
        kind, body = m.group(1), m.group(2)
        nums = body.split()
        layer, vals = nums[0], [float(v) for v in nums[1:]]
        if kind == "rect":
            x0, y0, x1, y1 = vals
            vals = [x0 - grow, y0 - grow, x1 + grow, y1 + grow]
        elif kind == "circle":
            vals = [vals[0] + 2 * grow] + vals[1:]
        elif kind == "path":
            vals = [vals[0] + 2 * grow] + vals[1:]
        elif kind == "polygon":       # aperture, then x y pairs of a convex rounded rect
            pts = vals[1:]
            vals = [vals[0]] + [v + (grow if v > 0 else -grow if v < 0 else 0) for v in pts]
        return f"(shape ({kind} {layer} " + " ".join(f"{v:g}" for v in vals) + "))"

    out = []
    for block in re.split(r"(?=\n    \(padstack )", text):
        if block.startswith("\n    (padstack ") and "[T]" in block.split("\n")[1]:
            block = re.sub(r"\(shape \((rect|circle|path|polygon) ([^()]*)\)\)", shape, block, flags=re.S)
        out.append(block)
    return "".join(out)


text = grow_smd_pads(text)
# Freerouting keeps copper only its default 0.2 mm clearance from the outline,
# under JLC's 0.3 mm edge rule. Hand it a rectangle pulled in by 0.12 mm.
import re
m = re.search(r"\(boundary\s*\(path pcb 0((?:\s+-?\d+)+)\)", text)
nums = [int(v) for v in m.group(1).split()]
xs, ys = nums[0::2], nums[1::2]
x0, x1, y0, y1 = min(xs) + 120, max(xs) - 120, min(ys) + 120, max(ys) - 120
inset = f"(boundary\n      (path pcb 0  {x1} {y0}  {x0} {y0}  {x0} {y1}  {x1} {y1}  {x1} {y0})"
assert len(xs) == 5, "board outline is not a rectangle"
text = text[:m.start()] + inset + text[m.end():]
open(dsn, "w").write(text)

env = dict(os.environ,
           FREEROUTING__USAGE_AND_DIAGNOSTIC_DATA__DISABLE_ANALYTICS="true",
           FREEROUTING__PROFILE__ALLOW_TELEMETRY="false",
           FREEROUTING__GUI__ENABLED="false")
log = open(os.path.join(BUILD, "freerouting.log"), "w")
subprocess.run([FREEROUTING, "-de", dsn, "-do", ses, f"--router.autorouter.max_passes={PASSES}",
                # no vias in or touching SMD pads (the DSN via_at_smd control is ignored)
                "--router.autorouter.via_in_pad=false", "--router.autorouter.via_touching_pad=false"],
               env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=1200)
assert os.path.exists(ses), "Freerouting wrote no session file (see build/freerouting.log)"
assert pcbnew.ImportSpecctraSES(board, ses), "SES import failed"

# ---------------------------------------------------------------- via nudge
# Freerouting ignores same-net via-to-pad clearance and leaves some vias touching
# an SMD pad of their own net. Move each such via 0.12 mm clear, dragging the
# track ends that meet it, but only to a spot that keeps 0.2 mm from every
# other net's copper (tracks, pads, vias); otherwise leave it for DRC/tests.
def seg_seg(a, b, c, d):
    """Distance between segments ab and cd (mm)."""
    def pt(p, q, r):
        return seg_dist(p[0], p[1], q[0], q[1], r[0], r[1])
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    if (cross(a, b, c) * cross(a, b, d) < 0) and (cross(c, d, a) * cross(c, d, b) < 0):
        return 0.0
    return min(pt(c, a, b), pt(d, a, b), pt(a, c, d), pt(b, c, d))


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    u = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return ((px - ax - u * dx) ** 2 + (py - ay - u * dy) ** 2) ** 0.5


def box_seg(box, a, b):
    """Distance from segment ab to an axis-aligned box (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    if any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in (a, b)):
        return 0.0
    edges = (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)))
    return min(seg_seg(a, b, e0, e1) for e0, e1 in edges)


def mmxy(v):
    return (pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))


R_VIA, CLEAR, PAD_GAP = 0.4, 0.2, 0.12
smd = []
for fp in board.GetFootprints():
    for pad in fp.Pads():
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
            bb = pad.GetBoundingBox()
            smd.append((pad.GetNetname(), (pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()),
                                          pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())),
                        fp.GetReference(), pad.GetNumber()))
all_pads = [(pad.GetNetname(), pad.GetBoundingBox()) for fp in board.GetFootprints() for pad in fp.Pads()]
all_pads = [(n, (pcbnew.ToMM(b.GetLeft()), pcbnew.ToMM(b.GetTop()), pcbnew.ToMM(b.GetRight()), pcbnew.ToMM(b.GetBottom())))
            for n, b in all_pads]


def gap_box(p, box):
    return ((max(box[0] - p[0], 0, p[0] - box[2])) ** 2 + (max(box[1] - p[1], 0, p[1] - box[3])) ** 2) ** 0.5


moved = kept = 0
for v in [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and not t.IsLocked()]:
    net = v.GetNetname()
    pos = mmxy(v.GetPosition())
    near = [b for n, b, ref, num in smd if n == net and not (ref == "U1" and num == "9")
            and gap_box(pos, b) - R_VIA < PAD_GAP]
    if not near:
        continue
    box = near[0]
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    ux, uy = pos[0] - cx, pos[1] - cy
    n = (ux * ux + uy * uy) ** 0.5 or 1.0
    ux, uy = ux / n, uy / n
    ends = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() == net
            and (mmxy(t.GetStart()) == pos or mmxy(t.GetEnd()) == pos)]
    others = [t for t in board.GetTracks() if t.GetNetname() != net]
    done = False
    for step in (0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8):
        for ang in (0, 30, -30, 60, -60, 90, -90, 120, -120, 150, -150, 180):
            import math
            a = math.radians(ang)
            dx, dy = ux * math.cos(a) - uy * math.sin(a), ux * math.sin(a) + uy * math.cos(a)
            new = (pos[0] + dx * step, pos[1] + dy * step)
            if any(gap_box(new, b) - R_VIA < PAD_GAP for nn, b, _, _ in smd if nn == net
                   and not (_ == "U1")):
                continue
            ok = all(gap_box(new, b) - R_VIA >= CLEAR for nn, b in all_pads if nn != net)
            for o in others if ok else ():
                if o.GetClass() == "PCB_VIA":
                    ok = ((mmxy(o.GetPosition())[0] - new[0]) ** 2 + (mmxy(o.GetPosition())[1] - new[1]) ** 2) ** 0.5 \
                        >= 2 * R_VIA + CLEAR
                else:
                    ok = seg_dist(new[0], new[1], *mmxy(o.GetStart()), *mmxy(o.GetEnd())) \
                        >= R_VIA + pcbnew.ToMM(o.GetWidth()) / 2 + CLEAR
                if not ok:
                    break
            # the dragged track ends must clear other nets too
            for e in ends if ok else ():
                far = mmxy(e.GetEnd()) if mmxy(e.GetStart()) == pos else mmxy(e.GetStart())
                hw = pcbnew.ToMM(e.GetWidth()) / 2
                for o in others:
                    if o.GetLayer() != e.GetLayer() and o.GetClass() != "PCB_VIA":
                        continue
                    if o.GetClass() == "PCB_VIA":
                        d = seg_dist(*mmxy(o.GetPosition()), far[0], far[1], new[0], new[1]) - R_VIA
                    else:
                        d = seg_seg(far, new, mmxy(o.GetStart()), mmxy(o.GetEnd())) - pcbnew.ToMM(o.GetWidth()) / 2
                    if d < hw + CLEAR:
                        ok = False
                        break
                for nn, b in all_pads if ok else ():
                    if nn != net and box_seg(b, far, new) < hw + CLEAR:
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                v.SetPosition(pcbnew.VECTOR2I(mm(new[0]), mm(new[1])))
                for e in ends:
                    if mmxy(e.GetStart()) == pos:
                        e.SetStart(pcbnew.VECTOR2I(mm(new[0]), mm(new[1])))
                    else:
                        e.SetEnd(pcbnew.VECTOR2I(mm(new[0]), mm(new[1])))
                done = True
                break
        if done:
            break
    moved += done
    kept += not done
print(f"via nudge: {moved} moved off same-net pads, {kept} left")
for v in [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA" and not t.IsLocked()]:
    pos = mmxy(v.GetPosition())
    for n, b, ref, num in smd:
        if n == v.GetNetname() and not (ref == "U1" and num == "9") and gap_box(pos, b) - R_VIA < PAD_GAP:
            print(f"  via {v.GetNetname()} at ({pos[0]:.2f}, {pos[1]:.2f}) still {gap_box(pos, b) - R_VIA:.3f} mm from {ref}.{num}")

# Dangling stubs: Freerouting (or a nudge) can leave a short unlocked track
# whose end meets nothing. Removing tracks in pcbnew breaks its SWIG track list
# for later calls, so: find them, save, cut them out of the file, reload.
def dangling_uuids():
    ends = {}
    for tr in board.GetTracks():
        if tr.GetClass() == "PCB_TRACK":
            for p in (tr.GetStart(), tr.GetEnd()):
                ends.setdefault((p.x, p.y, tr.GetLayer(), tr.GetNetCode()), []).append(tr)
    vias = {(v.GetPosition().x, v.GetPosition().y, v.GetNetCode()) for v in board.GetTracks()
            if v.GetClass() == "PCB_VIA"}
    pads = [p for fp in board.GetFootprints() for p in fp.Pads()]
    tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
    gone = []
    for tr in board.GetTracks():
        if tr.GetClass() != "PCB_TRACK" or tr.IsLocked():
            continue
        for p in (tr.GetStart(), tr.GetEnd()):
            key = (p.x, p.y, tr.GetLayer(), tr.GetNetCode())
            # Joined: another track ends here, a via or own-net pad is here, or
            # the end tees into the middle of an own-net track (Freerouting
            # does that onto the locked hand-routed boost tracks).
            joined = (len(ends.get(key, [])) > 1 or (p.x, p.y, tr.GetNetCode()) in vias
                      or any(pd.GetNetCode() == tr.GetNetCode() and pd.IsOnLayer(tr.GetLayer())
                             and pd.HitTest(p) for pd in pads)
                      or any(o.m_Uuid.AsString() != tr.m_Uuid.AsString()
                             and o.GetNetCode() == tr.GetNetCode() and o.GetLayer() == tr.GetLayer()
                             and o.HitTest(p) for o in tracks))
            if not joined:
                gone.append(tr.m_Uuid.AsString())
                break
    return gone


import re  # noqa: E402

removed = 0
while True:
    gone = dangling_uuids()
    if not gone:
        break
    board.Save(BOARD)
    text = open(BOARD).read()
    for u in gone:
        text = re.sub(r'\n\t\(segment\n(?:\t\t[^\n]*\n)*?\t\t\(uuid "%s"\)\n\t\)' % re.escape(u), "", text)
    open(BOARD, "w").write(text)
    board = pcbnew.LoadBoard(BOARD)
    removed += len(gone)
print(f"dangling stubs removed: {removed}")

gnd = board.FindNet("GND")
for layer in (pcbnew.B_Cu, pcbnew.F_Cu):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(gnd)
    z.SetLocalClearance(mm(0.3))
    z.SetMinThickness(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetZoneName(f"GND_{'B' if layer == pcbnew.B_Cu else 'F'}")
    ol = z.Outline()
    ol.NewOutline()
    for x, y in ((X0, Y0), (X0 + W, Y0), (X0 + W, Y0 + H), (X0, Y0 + H)):
        ol.Append(mm(x), mm(y))
    z.SetAssignedPriority(0)
    board.Add(z)


# ---------------------------------------------------------------- GND stitching
# Freerouting uses both layers, so the two GND pours are broken up. Tie them
# together with vias wherever a 2.5 mm grid point clears every track, pad,
# via, hole boss and the module, then drop any via that lands in no poured
# copper (an orphan island) and fill again.
VIA_D, VIA_DRILL, GAP = 0.8, 0.3, 0.3


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    u = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return ((px - ax - u * dx) ** 2 + (py - ay - u * dy) ** 2) ** 0.5


to_mm = pcbnew.ToMM
segs = [(to_mm(t.GetStart().x), to_mm(t.GetStart().y), to_mm(t.GetEnd().x), to_mm(t.GetEnd().y),
         to_mm(t.GetWidth()) / 2) for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
via_pts = [(to_mm(v.GetPosition().x), to_mm(v.GetPosition().y)) for v in board.GetTracks()
           if v.GetClass() == "PCB_VIA"]
pad_boxes = []
for fp in board.GetFootprints():
    for pad in fp.Pads():
        bb = pad.GetBoundingBox()
        pad_boxes.append((to_mm(bb.GetLeft()), to_mm(bb.GetTop()), to_mm(bb.GetRight()), to_mm(bb.GetBottom())))
u4 = next(fp for fp in board.GetFootprints() if fp.GetReference() == "U4").GetBoundingBox(False)
u4_box = (to_mm(u4.GetLeft()) - 0.5, to_mm(u4.GetTop()) - 0.5, to_mm(u4.GetRight()) + 0.5, to_mm(u4.GetBottom()) + 0.5)

r = VIA_D / 2
stitch = []
y = Y0 + 1.5
while y <= Y0 + H - 1.5:
    x = X0 + 1.5
    while x <= X0 + W - 1.5:
        ok = not (u4_box[0] <= x <= u4_box[2] and u4_box[1] <= y <= u4_box[3])
        ok = ok and all(((x - hx) ** 2 + (y - hy) ** 2) ** 0.5 > 3.4 for hx, hy in HOLES)
        ok = ok and all(seg_dist(x, y, *s[:4]) > s[4] + r + GAP for s in segs)
        ok = ok and all(((x - vx) ** 2 + (y - vy) ** 2) ** 0.5 > VIA_D + GAP for vx, vy in via_pts + stitch)
        ok = ok and all(not (b[0] - r - GAP <= x <= b[2] + r + GAP and b[1] - r - GAP <= y <= b[3] + r + GAP)
                        for b in pad_boxes)
        if ok:
            stitch.append((x, y))
        x += 2.5
    y += 2.5

added = []
for x, y in stitch:
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    v.SetWidth(mm(VIA_D))
    v.SetDrill(mm(VIA_DRILL))
    v.SetNet(gnd)
    board.Add(v)
    added.append(v)

# Connectivity first, or the filler can't tell which GND islands are orphaned.
board.BuildConnectivity()
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
zones = [z for z in board.Zones() if z.GetNetname() == "GND"]
orphans = [v for v in added
           if not any(z.HitTestFilledArea(z.GetLayer(), v.GetPosition()) for z in zones)]
for v in orphans:
    board.Remove(v)
board.BuildConnectivity()
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
print(f"stitching: {len(added) - len(orphans)} GND vias ({len(orphans)} orphans dropped)")
board.Save(BOARD)

tracks = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK"]
vias = [t for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
print(f"routed: {len(tracks)} tracks, {len(vias)} vias; saved {BOARD}")
sys.exit(0)
