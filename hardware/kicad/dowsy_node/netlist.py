"""Read a KiCad / SKiDL netlist (.net, S-expression) into plain Python.

Shared by check_netlist.py (drawing == circuit) and tests/test_circuit.py.
Power flags (#FLG) and power symbols (#PWR) are ignored.
"""

import re
from pathlib import Path


def _sexp(text):
    """Parse an S-expression into nested lists of strings."""
    tokens = re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+', text)
    stack = [[]]
    for t in tokens:
        if t == "(":
            stack.append([])
        elif t == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]


def _find(node, key):
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == key]


def _root(netfile):
    return _sexp(Path(netfile).read_text())


def nets(netfile):
    """{net name: frozenset((ref, pin number))}, without unconnected nets."""
    out = {}
    for net in _find(_find(_root(netfile), "nets")[0], "net"):
        name = _find(net, "name")[0][1].lstrip("/")
        nodes = frozenset(
            (_find(n, "ref")[0][1], _find(n, "pin")[0][1])
            for n in _find(net, "node")
            if not _find(n, "ref")[0][1].startswith("#")
        )
        # KiCad names a lone pin's net "unconnected-(...)"; that is no connection.
        if nodes and not name.startswith("unconnected-"):
            out[name] = nodes
    return out


def components(netfile):
    """{ref: {"value": str, "footprint": str, "fields": {name: value}}}."""
    out = {}
    for comp in _find(_find(_root(netfile), "components")[0], "comp"):
        ref = _find(comp, "ref")[0][1]
        if ref.startswith("#"):
            continue
        fields = {}
        for fs in _find(comp, "fields"):
            for f in _find(fs, "field"):
                name = _find(f, "name")[0][1]
                vals = [v for v in f[1:] if isinstance(v, str)]
                fields[name] = vals[0] if vals else ""
        fp = _find(comp, "footprint")
        val = _find(comp, "value")
        out[ref] = {
            "value": val[0][1] if val and len(val[0]) > 1 else "",
            "footprint": fp[0][1] if fp and len(fp[0]) > 1 else "",
            "fields": fields,
        }
    return out


def net_of(netmap, ref, pin):
    """Name of the net that (ref, pin) is on, or None if unconnected."""
    for name, nodes in netmap.items():
        if (ref, str(pin)) in nodes:
            return name
    return None
