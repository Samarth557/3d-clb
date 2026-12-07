#!/usr/bin/env python3
"""Paired comparisons for queue_stack.sh runs (h3d / h1p / s1in vs stage1), per design and geomean."""
import re, glob, os, math
L = os.path.expanduser("~/clb3d/logs")
R = {}
for d in glob.glob(L + "/*_cw300*"):
    n = os.path.basename(d)
    m = re.match(r"(sb66|stage1|h3d|h1p|s1in)_(.+)_cw300(_x137)?(_ci)?(_g50)?(?:_s(\d))?$", n)
    if not m:
        continue
    t = "".join(open(f, errors="ignore").read() for f in glob.glob(d + "/*.log"))
    cp = re.findall(r"Final critical path delay \(least slack\): ([\d.]+)", t)
    wl = re.findall(r"Total wirelength: (\d+)", t)
    if cp and "Circuit successfully routed" in t:
        R[(m.group(1) + (m.group(4) or "") + (m.group(5) or ""), m.group(2), m.group(6) or "1")] = (float(cp[-1]), int(wl[-1]))
def cmp(a, b):
    rs = [(math.log(R[k][0] / R[(b, k[1], k[2])][0]), math.log(R[k][1] / R[(b, k[1], k[2])][1]), k[1]) for k in R if k[0] == a and (b, k[1], k[2]) in R]
    if len(rs) < 2:
        print(f"{a:12s} vs {b:12s} n={len(rs)}"); return
    n = len(rs); mc = sum(r[0] for r in rs) / n; mw = sum(r[1] for r in rs) / n
    se = math.sqrt(sum((r[0] - mc) ** 2 for r in rs) / (n - 1) / n)
    print(f"{a:12s} vs {b:12s} n={n:2d} CP {100*(math.exp(mc)-1):+5.1f}% (+-{196*se:.1f})  WL {100*(math.exp(mw)-1):+5.1f}%")
    per = {}
    for c, w, d in rs: per.setdefault(d, []).append(c)
    print("    " + "  ".join(f"{d[:12]} {100*(math.exp(sum(v)/len(v))-1):+.1f}" for d, v in sorted(per.items())))
for a, b in [("h3d", "stage1"), ("h1p", "stage1"), ("s1in", "stage1"), ("h3d", "h1p"), ("h3d", "sb66"), ("stage1", "sb66"),
             ("h3d_ci", "stage1_ci"), ("h3d_g50", "stage1_g50"), ("s1in_g50", "stage1_g50"), ("h3d_g50", "sb66_g50")]:
    cmp(a, b)
fails = sorted(f"{k}" for k in glob.glob(L + "/h3d_*") if not os.path.basename(k) in {f"{a}" for a in []})
print("runs per config:", {c: sum(1 for k in R if k[0] == c) for c in sorted({k[0] for k in R})})
