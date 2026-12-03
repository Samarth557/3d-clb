#!/usr/bin/env python3
"""One line per run: routed?, critical path, wirelength, and layer crossings on the critical path.

Each argument is a folder holding one run's VPR log (vpr_stdout.log, openfpgashell.log or vpr.out) and report_timing.setup.rpt
(written with --timing_report_detail detailed), and internal_layers.tsv if the arch has a
CLB spanning layers (written by the split-3d-clb VPR).

Crossings on Path 1 (the critical path):
  route_x  layer changes in the inter-block routing (pin to wire, wire to wire, wire to pin)
  clb_x    in-CLB crossings: "intra 'clb' routing" steps slower than --clb-xing-ns / 2
           (only an in-CLB layer crossing adds that much; normal crossbar steps are < 0.11 ns)
Whole design:
  clb_edges  used in-CLB connections that pay the crossing delay (internal_layers.tsv), all nets
  CLBs, LUT/CLB  clusters and LUTs per cluster (packing density)
  sat%       V-variants only: share of (cluster, direction) bundles with every wire used.
             Bundle width B comes from the run name (_b<N>), else 4.

Usage: clb3d_report.py [--clb-xing-ns 0.549] RUN_DIR [RUN_DIR ...]
"""
import re
import sys
from pathlib import Path

ROW = re.compile(r"^(.*?)\s+(-?[\d.]+)\s+(-?[\d.]+)$")
LAYER = re.compile(r"\((\d+),(\d+),(\d+)")


def path_one(text):
    m = re.search(r"#Path 1\n(.*?)(?:\n#Path 2|\Z)", text, re.S)
    return m.group(1).split("data arrival time", 1)[0] if m else ""


def crossings(rpt, clb_xing_ns):
    route_x = clb_x = 0
    last = None
    for line in path_one(rpt.read_text(errors="ignore")).splitlines():
        m = ROW.match(line.strip())
        if not m:
            continue
        text, incr = m.group(1), float(m.group(2))
        if text.startswith("| (intra 'clb'") and incr > clb_xing_ns / 2:
            clb_x += 1
        if text.startswith(("| (OPIN", "| (IPIN", "| (CHAN")):
            layers = [int(z) for _, _, z in LAYER.findall(text)]
            if not layers:
                continue
            if text.startswith("| (OPIN"):
                last = layers[0]
            elif last is not None and layers[0] != last:
                route_x += 1
            last = layers[-1]
    return route_x, clb_x


def main():
    args = sys.argv[1:]
    xing = 0.549
    if args[:1] == ["--clb-xing-ns"]:
        xing, args = float(args[1]), args[2:]
    print(f"{'run':40s} {'routed':>6s} {'CP_ns':>7s} {'WL':>9s} {'route_x':>7s} {'clb_x':>5s} {'clb_edges':>9s}"
          f" {'CLBs':>6s} {'LUT/CLB':>7s} {'sat%':>5s}")
    for d in map(Path, args):
        logs = [f for n in ("vpr_stdout.log", "openfpgashell.log", "vpr.out") for f in sorted(d.rglob(n))]
        if not logs:
            print(f"{d.name:40s} no VPR log")
            continue
        txt = "\n".join(f.read_text(errors="ignore") for f in logs)
        routed = "yes" if "Circuit successfully routed" in txt else "NO"
        cp = re.findall(r"Final critical path delay \(least slack\): ([\d.]+) ns", txt)
        wl = re.findall(r"Total wirelength: (\d+)", txt)
        rpt = next(iter(sorted(d.rglob("report_timing.setup.rpt"))), None)
        rx, cx = crossings(rpt, xing) if rpt and routed == "yes" else ("-", "-")
        tsv = next(iter(sorted(d.rglob("internal_layers.tsv"))), None)
        # Only edges that pay the crossing delay (VPR's report also lists root-pin edges that
        # it places on layer 0 by default; those carry no crossing delay).
        edges = sum(1 for l in open(tsv) if l.startswith("edge\t")
                    and float(l.split("\t")[7]) >= xing * 1e-9 / 2) if tsv else "-"
        clbs = re.findall(r"Netlist clb blocks:\s*(\d+)", txt)
        luts = re.findall(r"^\s*lut6\s*:\s*(\d+)", txt, re.M)
        density = f"{int(luts[-1]) / int(clbs[-1]):.1f}" if clbs and luts and int(clbs[-1]) else "-"
        sat = "-"
        if tsv and re.match(r"v\d", d.name):
            m = re.search(r"_b(\d+)", d.name)
            width = int(m.group(1)) if m else 4
            used = {}
            for l in open(tsv):
                f = l.rstrip("\n").split("\t")
                if f[0] == "edge" and float(f[7]) >= xing * 1e-9 / 2:
                    used.setdefault((f[1], f[5], f[6]), set()).add(f[4])
            nclb = int(clbs[-1]) if clbs else 0
            if width and nclb:
                sat = f"{100 * sum(len(v) >= width for v in used.values()) / (2 * nclb):.1f}"
        print(f"{d.name:40s} {routed:>6s} {cp[-1] if cp else '-':>7s} {wl[-1] if wl else '-':>9s} "
              f"{rx:>7} {cx:>5} {edges:>9} {clbs[-1] if clbs else '-':>6} {density:>7} {sat:>5}")


if __name__ == "__main__":
    main()
