"""Every silkscreen label (reference, value, legend) clears every pad.

Run with KiCad's bundled Python after route.py (it ships pcbnew):

    $KPY check_silk.py

Uses KiCad's own text outlines and pad shapes, so it measures the strokes that
get printed, not estimated boxes. JLC clips silkscreen within 0.15 mm of a
pad, so a label closer than that loses strokes. Exit 1 on any hit.
"""

import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
CLEAR = 0.15  # mm, JLC silkscreen-to-pad clearance

board = pcbnew.LoadBoard(os.path.join(HERE, "dowsy_node.kicad_pcb"))
pads = []
for fp in board.GetFootprints():
    for p in fp.Pads():
        for layer, silk in ((pcbnew.F_Cu, pcbnew.F_SilkS), (pcbnew.B_Cu, pcbnew.B_SilkS)):
            if p.IsOnLayer(layer):
                shape = pcbnew.SHAPE_POLY_SET(p.GetEffectivePolygon(layer))
                shape.Inflate(pcbnew.FromMM(CLEAR), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, pcbnew.FromMM(0.01))
                pads.append((silk, f"{fp.GetReference()}.{p.GetNumber()}", shape))

texts = [t for t in board.GetDrawings() if t.GetClass() == "PCB_TEXT"]
for fp in board.GetFootprints():
    texts.append(fp.Reference())
    texts += [t for t in fp.GraphicalItems() if t.GetClass() == "PCB_TEXT"]

hits = []
for t in texts:
    if t.GetLayer() not in (pcbnew.F_SilkS, pcbnew.B_SilkS) or not t.IsVisible():
        continue
    outline = pcbnew.SHAPE_POLY_SET()
    t.TransformTextToPolySet(outline, 0, pcbnew.FromMM(0.01), pcbnew.ERROR_INSIDE)
    for silk, name, shape in pads:
        if silk != t.GetLayer():
            continue
        overlap = pcbnew.SHAPE_POLY_SET(outline)
        overlap.BooleanIntersection(shape)
        if overlap.Area() > 0:
            hits.append(f"'{t.GetText()}' within {CLEAR} mm of pad {name}")
for h in hits:
    print(h)
print(f"{len(texts)} texts checked against {len(pads)} pads: {len(hits)} too close")
sys.exit(1 if hits else 0)
