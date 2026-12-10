#!/usr/bin/env python3
"""Paired comparisons for queue_arith.sh / queue_regin.sh / queue_dieb.sh / queue_lp.sh (3D arithmetic CLB, die budget)
against the queue_stack.sh runs. Pairs with no runs print n=0."""
import re, glob, os, math
L = os.path.expanduser("~/clb3d/logs")
R = {}
for d in glob.glob(L + "/*_cw300*"):
    m = re.match(r"(sb66|stage1|h3d)_(.+)_cw300(?:_x137)?(_a\w+?)?(?:_s(\d))?$", os.path.basename(d))
    if not m:
        continue
    t = "".join(open(f, errors="ignore").read() for f in glob.glob(d + "/*.log"))
    cp = re.findall(r"Final critical path delay \(least slack\): ([\d.]+)", t)
    wl = re.findall(r"Total wirelength: (\d+)", t)
    if cp and "Circuit successfully routed" in t:
        R[(m.group(1) + (m.group(3) or ""), m.group(2), m.group(4) or "1")] = (float(cp[-1]), int(wl[-1]))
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
for a, b in [("h3d_ak16", "stage1"), ("h3d_ak16", "h3d"), ("h3d_ak16", "stage1_ak16"), ("stage1_ak16", "stage1"),
             ("h3d_ak16", "sb66"), ("h3d_ak32", "h3d_ak16"), ("h3d_ak32", "stage1"), ("h3d", "stage1"),
             ("h3d_ak16r", "stage1"), ("h3d_ak16r", "h3d_ak16"), ("h3d_ak16r", "stage1_ak16r"), ("stage1_ak16r", "stage1_ak16"),
             ("h3d_ak16r", "h3d"), ("h3d_ak16r", "sb66"),
             ("h3d_ak16r_db", "h3d_ak16r"), ("h3d_ak16r_db", "stage1_ak16r"), ("h3d_ak16r_db", "stage1"), ("h3d_ak16r_db", "sb66"),
             ("h3d_ak16r_dbs", "h3d_ak16r"), ("h3d_ak16r_dbs", "stage1_ak16r"), ("h3d_ak16r_dbs", "h3d_ak16r_db"),
             ("h3d_ak16r_lp", "h3d_ak16r"), ("h3d_ak16r_lp", "stage1_ak16r"), ("h3d_ak16r_lp", "stage1"), ("h3d_ak16r_lp", "sb66"),
             ("h3d_ak16r_lp", "h3d_ak16r_db"), ("h3d_ak16r_db_lp", "h3d_ak16r"), ("h3d_ak16r_db_lp", "stage1_ak16r"),
             ("h3d_ak16r_db_lp", "h3d_ak16r_lp")]:
    cmp(a, b)
print("runs per config:", {c: sum(1 for k in R if k[0] == c) for c in sorted({k[0] for k in R})})
