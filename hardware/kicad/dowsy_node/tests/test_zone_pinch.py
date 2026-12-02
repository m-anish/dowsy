"""route.py cuts pour necks thinner than JLC's 0.127 mm out of the GND fills."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zone_pinch import pinches


def inside_poly(pt, outline, holes=()):
    def pip(p, poly):
        x, y = p
        c = False
        for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                c = not c
        return c
    return pip(pt, outline) and not any(pip(pt, h) for h in holes)


def test_thin_neck_between_two_lobes_is_found():
    neck = [(0, 0), (1, 0), (1, 0.475), (1.3, 0.475), (1.3, 0), (2.3, 0), (2.3, 1),
            (1.3, 1), (1.3, 0.525), (1, 0.525), (1, 1), (0, 1)]
    found = pinches([(neck, [])], lambda p: inside_poly(p, neck))
    assert found
    assert all(0.99 <= x <= 1.31 and abs(y - 0.5) < 0.01 and w < 0.127 for x, y, w in found)


def test_wide_neck_is_left_alone():
    neck = [(0, 0), (1, 0), (1, 0.4), (1.3, 0.4), (1.3, 0), (2.3, 0), (2.3, 1),
            (1.3, 1), (1.3, 0.6), (1, 0.6), (1, 1), (0, 1)]
    assert pinches([(neck, [])], lambda p: inside_poly(p, neck)) == []


def test_thin_strip_between_two_holes_is_found():
    out = [(0, 0), (2, 0), (2, 2), (0, 2)]
    holes = [[(0.2, 0.2), (0.98, 0.2), (0.98, 1.8), (0.2, 1.8)],
             [(1.02, 0.2), (1.8, 0.2), (1.8, 1.8), (1.02, 1.8)]]
    found = pinches([(out, holes)], lambda p: inside_poly(p, out, holes))
    assert found
    assert all(abs(x - 1.0) < 0.01 and w < 0.127 for x, y, w in found)


def test_bend_round_a_hole_corner_is_not_a_neck():
    # one hole: its own corners sit close together along the boundary only
    out = [(0, 0), (2, 0), (2, 2), (0, 2)]
    holes = [[(0.5, 0.5), (0.55, 0.5), (0.55, 1.5), (0.5, 1.5)]]
    assert pinches([(out, holes)], lambda p: inside_poly(p, out, holes)) == []
