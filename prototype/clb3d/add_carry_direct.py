#!/usr/bin/env python3
"""Fairness control: let a carry chain continue from one CLB into the CLB above it.

Usage: add_carry_direct.py IN.xml OUT.xml [--xing PS]

Adds <directlist><direct clb.cout -> clb.cin, one tile up/></directlist> (zero delay, the
VPR default, same as the stock VTR k6 carry-chain archs). This is the CLB-to-CLB carry link
every commercial FPGA has. CONTROL ONLY: directlist is outside our arch-edit scope.

For a CLB that spans two dies (h3d), the chain enters on die 0 and leaves on die 1, so the
hop to the next CLB also has to come back down. To charge that honestly, clb.cin is moved to
die 1 (next to clb.cout) and the clb.cin -> half[0].cin link pays one die crossing (--xing).
"""
import re, sys
src, dst = sys.argv[1], sys.argv[2]
xing = float(sys.argv[sys.argv.index('--xing') + 1]) if '--xing' in sys.argv else 137.0
x = open(src).read()
if 'name="carry_up"' in x:                      # two-die CLB
    x, n = re.subn(r'(<loc side="bottom" pin_layer="0"[^>]*>[^<]*?) clb\.cin<', r'\1<', x); assert n == 1
    x, n = re.subn(r'(<loc side="top" pin_layer="1"[^>]*>[^<]*?clb\.cout)<', r'\1 clb.cin<', x); assert n == 1
    x, n = re.subn(r'<direct name="carry_in" input="clb\.cin" output="half\[0\]\.cin">',
                   f'<direct name="carry_in" input="clb.cin" output="half[0].cin" layer_crossing_delay="{xing}e-12">', x)
    assert n == 1
assert '<directlist>' not in x
x = x.replace('</architecture>', '  <directlist>\n    <direct name="carry_link" from_pin="clb.cout" to_pin="clb.cin" '
              'x_offset="0" y_offset="1" z_offset="0"/>\n  </directlist>\n</architecture>')
open(dst, 'w').write(x)
