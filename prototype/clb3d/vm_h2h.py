#!/usr/bin/env python3
"""Head-to-head report for queue_h2h.sh: every config ran in one queue on one VPR binary (run names end in _hh).
Configs: sb66 (stock 3D SB 66%), split (the split CLB we forked), split_ak16r (split CLB + our adder flow),
h3d_ak16r (our 3D arithmetic CLB, no layer pass), h3d_ak16r_lp (our final design: + layer pass)."""
import re, glob, os, math
L = os.path.expanduser("~/clb3d/logs")
R = {}
REV = {}
for d in glob.glob(L + "/*_hh*"):
    m = re.match(r"(sb66|split|h3d)_(.+)_cw300(?:_x137)?(_ak16r)?(_lp)?_hh(?:_s(\d))?$", os.path.basename(d))
    if not m:
        continue
    t = "".join(open(f, errors="ignore").read() for f in glob.glob(d + "/*.log"))
    cp = re.findall(r"Final critical path delay \(least slack\): ([\d.]+)", t)
    wl = re.findall(r"Total wirelength: (\d+)", t)
    rv = re.search(r"Revision: (\S+)", t)
    if rv: REV.setdefault(rv.group(1), set()).add(m.group(1) + (m.group(3) or "") + (m.group(4) or ""))
    if cp and "Circuit successfully routed" in t:
        R[(m.group(1) + (m.group(3) or "") + (m.group(4) or ""), m.group(2), m.group(5) or "1")] = (float(cp[-1]), int(wl[-1]))
CF = ["sb66", "split", "split_ak16r", "h3d_ak16r", "h3d_ak16r_lp"]
des = sorted({k[1] for k in R})
g = lambda v: math.exp(sum(map(math.log, v)) / len(v))
print("--- geomean over seeds per design: CP ns / WL k")
print(f"{'design':26s}" + "".join(f"{c:>20s}" for c in CF))
for d in des:
    row = f"{d[:26]:26s}"
    for c in CF:
        v = [R[k] for k in R if k[0] == c and k[1] == d]
        row += f"{g([x[0] for x in v]):9.3f} /{g([x[1] for x in v]) / 1000:6.1f}k({len(v)})" if v else f"{'-':>20s}"
    print(row)
def cmp(a, b, why):
    rs = [(math.log(R[k][0] / R[(b, k[1], k[2])][0]), math.log(R[k][1] / R[(b, k[1], k[2])][1]), k[1]) for k in R if k[0] == a and (b, k[1], k[2]) in R]
    if len(rs) < 2:
        print(f"{a:13s} vs {b:13s} n={len(rs)}   [{why}]"); return
    n = len(rs); mc = sum(r[0] for r in rs) / n; mw = sum(r[1] for r in rs) / n
    se = math.sqrt(sum((r[0] - mc) ** 2 for r in rs) / (n - 1) / n)
    print(f"{a:13s} vs {b:13s} n={n:2d} CP {100*(math.exp(mc)-1):+5.1f}% (+-{196*se:.1f})  WL {100*(math.exp(mw)-1):+5.1f}%   [{why}]")
    per = {}
    for c, w, d in rs: per.setdefault(d, []).append(c)
    print("    " + "  ".join(f"{d[:12]} {100*(math.exp(sum(v)/len(v))-1):+.1f}" for d, v in sorted(per.items())))
print("\n--- paired comparisons (same design + seed; +-: 95% interval of the mean)")
for a, b, why in [("h3d_ak16r_lp", "split", "final design vs the split CLB as forked"),
                  ("h3d_ak16r_lp", "split_ak16r", "final design vs split CLB with the same adder flow"),
                  ("h3d_ak16r_lp", "sb66", "final design vs stock 3D"),
                  ("h3d_ak16r", "split_ak16r", "block only: same adder flow, no layer pass"),
                  ("h3d_ak16r_lp", "h3d_ak16r", "layer pass only"),
                  ("split_ak16r", "split", "adder flow on the split CLB"),
                  ("split", "sb66", "reference (Dec 5: -1.0% CP / -10.7% WL)")]:
    cmp(a, b, why)
print("\nVPR revision per config (must be one line, same binary for all):", {r: sorted(c) for r, c in REV.items()})
print("runs per config:", {c: sum(1 for k in R if k[0] == c) for c in CF})
