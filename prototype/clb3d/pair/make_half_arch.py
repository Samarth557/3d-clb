#!/usr/bin/env python3
"""make_half_arch.py H3D.xml STAGE1.xml OUT.xml

Packing-only arch for half-cluster pairing (step 1). It is the h3d arch with the 2-die CLB swapped for
stage1's one-die 10-FLE CLB (pb_type and tile). Every other block (layered DSP, 2-die memory, IO) is
h3d's, so those clusters can be copied straight into the final h3d netlist. Only used with --pack; the
grid should be large (e.g. 100x100) so that twice as many one-die CLBs fit.
"""
import re, sys

def element(s, start, tag):
    i = s.index(start)
    depth = 0
    for m in re.finditer(rf"<{tag}\b|</{tag}>", s[i:]):
        depth += -1 if m.group(0).startswith("</") else 1
        if depth == 0:
            return i, i + m.end()
    raise SystemExit(f"no end for {start}")

h3d, s1 = open(sys.argv[1]).read(), open(sys.argv[2]).read()
for start, tag in (('<pb_type name="clb">', "pb_type"), ('<tile name="clb"', "tile")):
    a, b = element(h3d, start, tag)
    c, d = element(s1, start, tag)
    h3d = h3d[:a] + s1[c:d] + h3d[b:]
open(sys.argv[3], "w").write(h3d)
