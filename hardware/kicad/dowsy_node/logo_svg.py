"""The Starstuck Lab mark, traced from lib/dowsy/art/starstucklab_logo_black_white.svg.

Pure Python (no KiCad), shared by make_footprints.py (silkscreen footprint)
and schematic.py (PNG on the schematic sheet).
"""

import math
import os
import re
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO_SVG = os.path.join(HERE, "lib", "dowsy", "art", "starstucklab_logo_black_white.svg")

def _path_points(d, steps=10):
    """Flatten an SVG path (M/L/H/V/C/Z, absolute or relative) to a point list."""
    toks = re.findall(r"[MmLlHhVvCcZz]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", d)
    pts, i, cmd, cur, start = [], 0, None, (0.0, 0.0), (0.0, 0.0)

    def num():
        nonlocal i
        i += 1
        return float(toks[i - 1])

    while i < len(toks):
        if re.match(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                cur = start
                continue
        rel = cmd.islower()
        c = cmd.upper()
        ox, oy = cur if rel else (0.0, 0.0)
        if c == "M":
            cur = (ox + num(), oy + num())
            start = cur
            pts.append(cur)
            cmd = "l" if rel else "L"  # implicit lineto after moveto
        elif c == "L":
            cur = (ox + num(), oy + num())
            pts.append(cur)
        elif c == "H":
            cur = ((cur[0] if rel else 0) + num(), cur[1])
            pts.append(cur)
        elif c == "V":
            cur = (cur[0], (cur[1] if rel else 0) + num())
            pts.append(cur)
        elif c == "C":
            p1 = (ox + num(), oy + num())
            p2 = (ox + num(), oy + num())
            p3 = (ox + num(), oy + num())
            p0 = cur
            for k in range(1, steps + 1):
                t = k / steps
                a, b, cc, dd = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
                pts.append((a * p0[0] + b * p1[0] + cc * p2[0] + dd * p3[0],
                            a * p0[1] + b * p1[1] + cc * p2[1] + dd * p3[1]))
            cur = p3
        else:
            raise ValueError(f"unsupported SVG path command {cmd}")
    return pts


def _area(poly):
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))


def logo_polygon(svg=LOGO_SVG):
    """The mark as one keyhole polygon: star outline with the sapling cut out."""
    root = ET.parse(svg).getroot()
    paths = {}
    for el in root.iter("{http://www.w3.org/2000/svg}path"):
        style = (el.get("style") or "") + " fill:" + (el.get("fill") or "")
        if "#000000" in style.lower():
            paths["outer"] = _path_points(el.get("d"))
        elif el.get("d", "").lstrip().startswith(("m", "M")) and "1024" not in el.get("d"):
            paths["hole"] = _path_points(el.get("d"))
    outer, hole = paths["outer"], paths["hole"]
    if (_area(outer) > 0) == (_area(hole) > 0):
        hole = hole[::-1]  # opposite winding keeps the keyhole simple
    i, j = min(((a, b) for a in range(len(outer)) for b in range(len(hole))),
               key=lambda ab: math.dist(outer[ab[0]], hole[ab[1]]))
    return outer[: i + 1] + hole[j:] + hole[: j + 1] + outer[i:]


def to_png(path, size=600):
    """Black mark on a transparent background, `size` px square."""
    from PIL import Image, ImageDraw

    poly = logo_polygon()
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    s = (size * 0.94) / max(max(xs) - min(xs), max(ys) - min(ys))
    ox = (size - (max(xs) - min(xs)) * s) / 2 - min(xs) * s
    oy = (size - (max(ys) - min(ys)) * s) / 2 - min(ys) * s
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(img).polygon([(x * s + ox, y * s + oy) for x, y in poly], fill=(0, 0, 0, 255))
    img.save(path)
    return path
