#!/usr/bin/env python3
# summ.py PREFIX... : per design/config CP per seed, mean, die-crossing stats, CP die changes
import re, glob, os, sys, math, subprocess
rows = {}
for d in sorted(glob.glob("runs/*")):
    n = os.path.basename(d)
    m = re.match(r"([a-z0-9]+)_(.+?)(?:_s(\d))?$", n)
    if not m or m.group(1) not in sys.argv[1:]: continue
    t = open(d + "/vpr_stdout.log", errors="ignore").read() if os.path.exists(d + "/vpr_stdout.log") else ""
    cp = re.search(r"Final critical path delay \(least slack\): ([\d.]+)", t)
    wl = (re.findall(r"Total wirelength: ([\d,]+), average", t) or [None])[-1]
    x = re.search(r"Die crossings after packing: (\d+) of (\d+)", t)
    xd = subprocess.run(["python3", "/home/user/3d-clb/prototype/clb3d/vm_xdie.py", d], capture_output=True, text=True).stdout
    pz = re.search(r"paid wire die changes (\d+), free input-pin die changes (\d+)", xd)
    rows.setdefault(m.group(2), {}).setdefault(m.group(1), []).append(
        (m.group(3) or "1", float(cp.group(1)) if cp else None, int(wl.replace(",", "")) if wl else None,
         100 * int(x.group(1)) / int(x.group(2)) if x else None, (int(pz.group(1)) + int(pz.group(2))) if pz else None))
for des, cfg in rows.items():
    print(f"--- {des}")
    for c in sys.argv[1:]:
        r = [v for v in cfg.get(c, []) if v[1]]
        if not r: continue
        g = math.exp(sum(math.log(v[1]) for v in r) / len(r))
        xs = [v[3] for v in r if v[3] is not None]; zs = [v[4] for v in r if v[4] is not None]
        print(f"  {c:8s} CP " + " ".join(f"{v[1]:.2f}" for v in sorted(r)) + f"  geo {g:.3f}  WL {sum(v[2] for v in r)/len(r):.0f}"
              + (f"  xconn {sum(xs)/len(xs):.1f}%" if xs else "") + (f"  CPdie {sum(zs)/len(zs):.1f}" if zs else ""))
