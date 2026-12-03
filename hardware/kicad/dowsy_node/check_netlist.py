"""Confirm the drawn schematic has exactly the connectivity circuit.py describes.

Exports KiCad's netlist of dowsy_node.kicad_sch with kicad-cli and compares
every net's set of (reference, pin) with SKiDL's dowsy_node.net. Exit 1 on any
difference. Power flags (#FLG) and power symbols (#PWR) are ignored.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"

from netlist import nets  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as tmp:
        drawn = Path(tmp) / "drawn.net"
        subprocess.run(
            [KICAD_CLI, "sch", "export", "netlist", "-o", str(drawn),
             str(HERE / "dowsy_node.kicad_sch")],
            check=True, capture_output=True,
        )
        a, b = nets(HERE / "dowsy_node.net"), nets(drawn)
    bad = False
    for name in sorted(set(a) | set(b)):
        if a.get(name) != b.get(name):
            bad = True
            print(f"MISMATCH {name}: skidl={sorted(a.get(name, []))} drawn={sorted(b.get(name, []))}")
    print(f"{len(a)} nets in SKiDL, {len(b)} in the drawing:", "DIFFERENT" if bad else "identical")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
