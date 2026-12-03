"""Find copper necks in a zone fill thinner than the fab's minimum width.

KiCad fills a zone by deflating and re-inflating it by half its minimum
thickness. Where two of the re-inflated discs only just overlap, a lens-shaped
neck far thinner than that minimum survives, and DRC reports it as
"connection_width" without saying where. On the fill's boundary such a neck is
two copper-concave vertices close together across copper, but far apart along
the boundary (the second test rules out a bend round a single cut-out).
Plain Python, so the tests run without pcbnew; route.py feeds it the fill.
"""
import math


def _concave(chain, hole):
    """Copper-concave vertices of a closed chain, with their distance along it."""
    n = len(chain)
    cum = [0.0]
    for j in range(1, n):
        cum.append(cum[-1] + math.dist(chain[j - 1], chain[j]))
    per = cum[-1] + math.dist(chain[-1], chain[0])
    area = sum(chain[j][0] * chain[(j + 1) % n][1] - chain[(j + 1) % n][0] * chain[j][1] for j in range(n))
    out = []
    for j in range(n):
        a, b, c = chain[j - 1], chain[j], chain[(j + 1) % n]
        cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if abs(cr) < 1e-12:
            continue
        # A turn against an outline's winding is concave copper; a hole has
        # copper outside, so there a turn with its winding is.
        if (cr * area > 0) if hole else (cr * area < 0):
            out.append((b, cum[j], per))
    return out


def pinches(polys, inside, width=0.127, along=0.5):
    """Necks in a fill. polys: [(outline, [hole, ...]), ...], each chain a list
    of (x, y) mm. inside(pt) says whether a point is copper. Returns
    [(x, y, neck width), ...] for necks under `width`, one per spot."""
    verts = []
    for pi, (outline, holes) in enumerate(polys):
        for ci, chain in enumerate([outline] + list(holes)):
            for p, s, per in _concave(chain, hole=ci > 0):
                verts.append((p, (pi, ci), s, per))
    grid = {}
    for k, (p, _, _, _) in enumerate(verts):
        grid.setdefault((math.floor(p[0] / width), math.floor(p[1] / width)), []).append(k)
    found = []
    for k, (p, key, s, per) in enumerate(verts):
        gx, gy = math.floor(p[0] / width), math.floor(p[1] / width)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for m in grid.get((gx + dx, gy + dy), ()):
                    if m <= k:
                        continue
                    q, key2, s2, _ = verts[m]
                    d = math.dist(p, q)
                    if d >= width:
                        continue
                    if key2 == key and min(abs(s2 - s), per - abs(s2 - s)) < along:
                        continue
                    mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                    if inside(mid):
                        found.append((mid[0], mid[1], d))
    spots = []
    for x, y, d in sorted(found, key=lambda f: f[2]):
        if all(math.dist((x, y), (sx, sy)) >= width for sx, sy, _ in spots):
            spots.append((x, y, d))
    return spots
