"""Edits to the Specctra DSN that route.py hands Freerouting."""
import re


def grow_smd_pads(text, grow=150, narrow=400):
    """Grow every top-only (SMD) padstack by `grow` um per side, for routing only.

    Freerouting ignores same-net via-to-pad clearance and butts vias against
    SMD pads. Seen larger, pads keep vias (and other copper) 0.15 mm further
    off; traces still end at the pad centre. KiCad keeps the real pads.

    A pad side narrower than `narrow` um belongs to a fine-pitch part (the
    4809's 0.28 mm pads at 0.5 mm pitch): widening it would merge the pad with
    its neighbours, so such pads only grow along their length.
    """
    def ends(pts, axes):
        """Push each coordinate on a growing axis away from the centre."""
        return [v + (grow if v > 0 else -grow if v < 0 else 0) if axes[i % 2] else v
                for i, v in enumerate(pts)]

    def shape(m):
        kind, body = m.group(1), m.group(2)
        nums = body.split()
        layer, vals = nums[0], [float(v) for v in nums[1:]]
        if kind == "rect":
            x0, y0, x1, y1 = vals
            gx = grow if x1 - x0 >= narrow else 0
            gy = grow if y1 - y0 >= narrow else 0
            vals = [x0 - gx, y0 - gy, x1 + gx, y1 + gy]
        elif kind == "circle":
            vals = [vals[0] + 2 * grow] + vals[1:]
        elif kind == "path":          # width, then the end points of an oval
            if vals[0] >= narrow:
                vals = [vals[0] + 2 * grow] + vals[1:]
            else:
                vals = [vals[0]] + ends(vals[1:], (True, True))
        elif kind == "polygon":       # aperture, then x y pairs of a convex rounded rect
            pts = vals[1:]
            xs, ys = pts[0::2], pts[1::2]
            axes = (max(xs) - min(xs) >= narrow, max(ys) - min(ys) >= narrow)
            vals = [vals[0]] + ends(pts, axes)
        return f"(shape ({kind} {layer} " + " ".join(f"{v:g}" for v in vals) + "))"

    out = []
    for block in re.split(r"(?=\n    \(padstack )", text):
        if block.startswith("\n    (padstack ") and "[T]" in block.split("\n")[1]:
            block = re.sub(r"\(shape \((rect|circle|path|polygon) ([^()]*)\)\)", shape, block, flags=re.S)
        out.append(block)
    return "".join(out)


def add_via_keepouts(text, rects, margin=0.15, layers=("F.Cu", "B.Cu")):
    """Add a via keep-out around each board-mm rect (x0, y0, x1, y1).

    Freerouting ignores the DSN's smd_via_same_net clearance, so on fine-pitch
    pads it parks vias touching their own pad. A keep-out `margin` mm past the
    pad stops that. DSN coordinates are um with y negated.
    """
    lines = []
    for x0, y0, x1, y1 in rects:
        a, b = round((x0 - margin) * 1000), round(-(y1 + margin) * 1000)
        c, d = round((x1 + margin) * 1000), round(-(y0 - margin) * 1000)
        lines += [f'    (via_keepout "" (rect {layer} {a} {b} {c} {d}))' for layer in layers]
    at = text.index('    (via "')
    return text[:at] + "".join(line + "\n" for line in lines) + text[at:]
