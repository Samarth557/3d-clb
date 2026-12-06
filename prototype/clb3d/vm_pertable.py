#!/usr/bin/env python3
"""Per-design CP/WL table of Round 4 runs on the VM (stage1 vs h1p question). Prints a paste-ready block."""
import re, glob, os
L = os.path.expanduser("~/clb3d/logs")
CFG = ["sb66", "pins3d", "v1p", "stage1", "h1", "h1p", "h1d", "h0"]
rows = {}
for d in glob.glob(L + "/*_cw300*"):
    n = os.path.basename(d)
    if "_ci" in n or "_b" in re.sub(r"_bwave", "", n) or re.search(r"_x(549|300|800)", n):
        continue
    t = "".join(open(f, errors="ignore").read() for f in glob.glob(d + "/*.log"))
    cp = re.findall(r"Final critical path delay \(least slack\): ([\d.]+)", t)
    wl = re.findall(r"Total wirelength: (\d+)", t)
    cl = dict(re.findall(r"Netlist (clb2d|clb) blocks:\s*(\d+)", t))
    m = re.match(r"([a-z0-9]+)_(.+)_cw300(.*)$", n)
    if not (cp and m) or m.group(1) not in CFG:
        continue
    g = "g50" if "_g50" in m.group(3) else "g100"
    rows.setdefault((g, m.group(2)), {}).setdefault(m.group(1), []).append((float(cp[-1]), int(wl[-1]), cl))
for g in ("g100", "g50"):
    print(f"== {g}  CP ns (mean over seeds) / WL k; h1p: clb,clb2d clusters")
    print(f"{'design':26s}" + "".join(f"{c:>13s}" for c in CFG))
    for (gg, des), v in sorted(rows.items()):
        if gg != g:
            continue
        line = f"{des[:26]:26s}"
        for c in CFG:
            r = v.get(c)
            line += f"{sum(x[0] for x in r)/len(r):7.2f}/{sum(x[1] for x in r)/len(r)/1000:4.0f}k" if r else f"{'-':>13s}"
        h = v.get("h1p")
        if h:
            line += f"  h1p {h[0][2].get('clb','?')},{h[0][2].get('clb2d','?')}"
        print(line)
