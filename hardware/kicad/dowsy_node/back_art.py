"""Place the back-side art: the Starstuck Lab mark and the QR code.

Both are silkscreen-only footprints, so placing them changes no copper: run as
a script it edits the routed board in place (no re-route), and pcb_layout.py
calls place_back_art() when it builds the board from scratch.

    $KPY back_art.py [board.kicad_pcb]
"""
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "lib", "dowsy", "dowsy.pretty")
LOGO = "Logo_StarstuckLab_20mm"
QR = "QR_dowsy_starstucklab_com"
# Logo at the board's centre (X0 + W/2, Y0 + H/2). The QR code's 17.5 mm square
# sits in the bottom-right corner: clear of J8's pin names above it and of the
# M3 hole at (196, 181) to its right.
LOGO_AT = (150.0, 142.5)
QR_AT = (181.75, 172.75)

ART = {"LOGO1": (LOGO, LOGO_AT), "QR1": (QR, QR_AT)}


def place_back_art(board):
    io = pcbnew.PCB_IO_MGR.FindPlugin(pcbnew.PCB_IO_MGR.KICAD_SEXP)
    for fp in list(board.GetFootprints()):
        if fp.GetReference() in ART:
            board.Remove(fp)
    for ref, (name, (x, y)) in ART.items():
        fp = io.FootprintLoad(LIB, name)
        fp.SetFPID(pcbnew.LIB_ID("dowsy", name))
        fp.SetReference(ref)
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
        board.Add(fp)
        # Flipped left-right, it reads correctly when the board is turned over.
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "dowsy_node.kicad_pcb")
    board = pcbnew.LoadBoard(path)
    place_back_art(board)
    board.Save(path)
    print("back art placed:", ", ".join(f"{r} {n} at {a}" for r, (n, a) in ART.items()))
