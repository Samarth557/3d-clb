#!/usr/bin/env python3
"""aggk.py: geomean CP/WL of arch+synthesis settings vs a baseline, over the 5 local designs (50x50, 3 seeds)."""
import re, math, glob, sys
R = "/home/user/work/runs"; D = ["robot_rl", "softmax", "spmv", "stereovision2", "bgm"]
def get(arch, tag, d):
    v = []
    for p in glob.glob(f"{R}/{arch}_{d}{tag}_g50") + glob.glob(f"{R}/{arch}_{d}{tag}_g50_s[0-9]"):
        t = open(p + "/vpr_stdout.log", errors="ignore").read()
        cp = re.findall(r"Final critical path delay \(least slack\): ([\d.]+)", t); wl = re.findall(r"Total wirelength: (\d+)", t)
        if cp: v.append((float(cp[-1]), int(wl[-1])))
    return v
cfg = [(a, t) for a, t in (x.split(":") if ":" in x else (x, "") for x in sys.argv[1:])]
base = cfg[0]
rows = {}
for a, t in cfg:
    rows[(a, t)] = {d: get(a, t, d) for d in D}
print(f"{'config':24s}" + "".join(f"{d[:10]:>12s}" for d in D) + f"{'CP vs '+base[0]+base[1]:>18s}{'WL':>8s}")
for k, r in rows.items():
    m = {d: (sum(x[0] for x in v) / len(v), sum(x[1] for x in v) / len(v), len(v)) for d, v in r.items() if v}
    b = {d: (sum(x[0] for x in v) / len(v), sum(x[1] for x in v) / len(v)) for d, v in rows[base].items() if v}
    ds = [d for d in m if d in b]
    gc = math.exp(sum(math.log(m[d][0] / b[d][0]) for d in ds) / len(ds)) if ds else float("nan")
    gw = math.exp(sum(math.log(m[d][1] / b[d][1]) for d in ds) / len(ds)) if ds else float("nan")
    print(f"{k[0]+k[1]:24s}" + "".join(f"{m[d][0]:9.2f}({m[d][2]})" if d in m else f"{'-':>12s}" for d in D) + f"{100*(gc-1):+16.1f}%{100*(gw-1):+7.1f}%  n={len(ds)}")
