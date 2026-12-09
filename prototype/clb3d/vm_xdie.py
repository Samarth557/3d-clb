#!/usr/bin/env python3
"""vm_xdie.py RUN_DIR [...]: one line per routed hop of the critical path, to see where die changes happen.
Each line: hop delay, the wires used as <type>@die, the input pin die, and the sink.
'*' marks a wire entered from the other die (paid 3D crossing), '+' an input pin reached from the other
die (free input connection box)."""
import re, sys
from pathlib import Path
ROW = re.compile(r"^(.*?)\s+(-?[\d.]+)\s+(-?[\d.]+)$")
LAY = re.compile(r"\((\d+),(\d+),(\d+)")
for d in sys.argv[1:]:
    t = Path(d, "report_timing.setup.rpt").read_text(errors="ignore")
    m = re.search(r"#Path 1\n(.*?)data arrival time", t, re.S)
    if not m:
        print(f"== {d}: no path"); continue
    cp = re.search(r"data arrival time\s+([\d.]+)", t[m.start():]).group(1)
    print(f"== {Path(d).name}  arrival {cp} ns")
    hop, segs, last, t0, nx, nc = [], [], None, None, 0, 0
    for line in m.group(1).splitlines():
        r = ROW.match(line.strip())
        if not r: continue
        txt, inc, tot = r.group(1), float(r.group(2)), float(r.group(3))
        if txt.startswith("| (OPIN"):
            lay = [int(z) for *_, z in LAY.findall(txt)]
            last = lay[-1] if lay else None; t0 = tot; segs = [f"OPIN@{last}"]
        elif txt.startswith(("| (CHAN", "| (IPIN")) and t0 is not None:
            lay = [int(z) for *_, z in LAY.findall(txt)]
            kind = "IPIN" if "IPIN" in txt else (re.search(r"\) (L\d+|[A-Za-z0-9_]+) ", txt) or re.search(r"CHAN\w", txt)).group(0).strip(") ")
            mark = ""
            if lay and last is not None and lay[0] != last:
                mark = "+" if kind == "IPIN" else "*"; nx += kind != "IPIN"; nc += kind == "IPIN"
            segs.append(f"{mark}{kind}@{lay[0] if lay else '?'}({inc:.3f})")
            if lay: last = lay[-1]
            if kind == "IPIN": hop = segs
        elif not txt.startswith("|") and hop:
            sink = txt.split(" (")[0][-40:]
            print(f"  {tot - t0:6.3f}  {' '.join(hop)}  -> {sink}")
            hop, t0 = [], None
    print(f"  paid wire die changes {nx}, free input-pin die changes {nc}")
