#!/usr/bin/env python3
# cpdie.py RUN_DIR : for each block on the critical path, its cluster index (pack order) and half (die)
import re, sys, glob, xml.etree.ElementTree as ET
d = sys.argv[1]
net = glob.glob(d + "/*.net")[0]
root = ET.parse(net).getroot()
where = {}
for ci, clb in enumerate(root.findall("block")):
    inst = clb.get("instance")
    def walk(b, half):
        for c in b.findall("block"):
            i = c.get("instance") or ""
            h = int(i[5]) if i.startswith("half[") else half
            if c.get("name") and c.get("name") != "open" and not c.findall("block"):
                where[c.get("name")] = (ci, h, inst.split("[")[0])
            walk(c, h)
    walk(clb, -1)
t = open(d + "/report_timing.setup.rpt").read()
p = re.search(r"#Path 1\n(.*?)data arrival time", t, re.S).group(1)
names = []
for l in p.splitlines():
    m = re.match(r"^(\S+)\[\d+\] \(\.(\w+) at.*?\)\s+(-?[\d.]+)\s+([\d.]+)", l)
    if m:
        b = m.group(1).rsplit('.', 1)[0]
        if not names or names[-1][0] != b: names.append((b, float(m.group(4))))
prev = None
for b, t in names:
    w = where.get(b)
    mark = ""
    if prev and w and prev[1] >= 0 and w[1] >= 0:
        mark = ("same-clb " if prev[0] == w[0] else "other-clb ") + ("XDIE" if prev[1] != w[1] else "")
    print(f"{t:7.3f} clb#{w[0] if w else '?':>5} {w[2] if w else '':6s} die {w[1] if w else '?':>2}  {mark:16s} {b[-40:]}")
    prev = w
