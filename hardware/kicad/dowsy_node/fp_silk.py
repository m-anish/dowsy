"""Clip a vendored footprint's front silkscreen lines clear of its round pads.

JLC's footprints draw outlines that run closer to pads and holes than KiCad's
0.15 mm "Pad to Silkscreen" rule, and the fab clips silk off copper anyway.
Each F.SilkS fp_line loses the part within `clear` mm (plus half its width)
of any circular pad; pieces shorter than `min_len` mm are dropped. Plain
Python, so the tests run without pcbnew.
"""
import math
import re

NUM = r"(-?[\d.]+)"
LINE = re.compile(r"\t\(fp_line \(start %s %s\) \(end %s %s\) \(layer F\.SilkS\) \(width %s\)\)\n"
                  % (NUM, NUM, NUM, NUM, NUM))
PAD = re.compile(r"\(pad \S+ (?:thru_hole|np_thru_hole|smd) circle \(at %s %s[^)]*\) \(size %s %s\)"
                 % (NUM, NUM, NUM, NUM))


def clip_silk(text, clear=0.15, min_len=0.2):
    pads = [(float(x), float(y), float(d) / 2) for x, y, d, _ in PAD.findall(text)]

    def pieces(m):
        sx, sy, ex, ey, w = (float(v) for v in m.groups())
        dx, dy = ex - sx, ey - sy
        L = math.hypot(dx, dy)
        if L == 0:
            return m.group(0)
        cuts = []
        for px, py, r in pads:
            R = r + clear + w / 2 + 0.005
            # |s + t*(e - s) - p| = R, t in [0, 1]
            fx, fy = sx - px, sy - py
            b = (fx * dx + fy * dy) / L ** 2
            c = (fx * fx + fy * fy - R * R) / L ** 2
            disc = b * b - c
            if disc > 0:
                t0, t1 = -b - math.sqrt(disc), -b + math.sqrt(disc)
                if t1 > 0 and t0 < 1:
                    cuts.append((max(t0, 0.0), min(t1, 1.0)))
        if not cuts:
            return m.group(0)
        keep, t = [], 0.0
        for a, b2 in sorted(cuts):
            if a > t:
                keep.append((t, a))
            t = max(t, b2)
        if t < 1:
            keep.append((t, 1.0))
        out = ""
        for a, b2 in keep:
            if (b2 - a) * L < min_len:
                continue
            out += ("\t(fp_line (start %.3f %.3f) (end %.3f %.3f) (layer F.SilkS) (width %s))\n"
                    % (sx + a * dx, sy + a * dy, sx + b2 * dx, sy + b2 * dy, m.group(5)))
        return out

    return LINE.sub(pieces, text)
