#!/usr/bin/env python3
# prep_arch.py IN OUT GRID : size the fixed layout to GRIDxGRID and apply LaZagna's delay update
# (update_arch_delay, ratio 0.739, base L4_driver: 3D_SB_switch Tdel = 185.8258*0.739/2 ps), as on the VM.
import re, sys
s = open(sys.argv[1]).read(); g = sys.argv[3]
s = re.sub(r'(<fixed_layout name="[^"]*") width="\d+" height="\d+"', rf'\1 width="{g}" height="{g}"', s)
s, n = re.subn(r'(<switch type="mux" name="3D_SB_switch"[^>]*Tdel=")[^"]*"', r'\g<1>%.6ge-12"' % (185.8258 * 0.739 / 2), s)
assert n == 1
open(sys.argv[2], "w").write(s)
