#!/usr/bin/env python3
"""One line per run: routed?, critical path, wirelength, and layer crossings on the critical path.

Each argument is a folder holding one run's VPR log (vpr_stdout.log, openfpgashell.log or vpr.out) and report_timing.setup.rpt
(written with --timing_report_detail detailed), and internal_layers.tsv if the arch has a
CLB spanning layers (written by the split-3d-clb VPR).

Crossings on Path 1 (the critical path):
  route_x  layer changes in the inter-block routing (pin to wire, wire to wire, wire to pin)
  clb_x    in-CLB crossings: "intra 'clb' routing" steps of at least 0.99 x --clb-xing-ns
           (a crossing step is its base delay + the crossing; steps without one are <= 0.11 ns,
           so this needs a crossing delay above ~0.115 ns)
Whole design:
  clb_edges  used in-CLB connections that pay the crossing delay (internal_layers.tsv), all nets
  CLBs, LUT/CLB  clusters and LUTs per cluster (packing density)
  sat%       V-variants only: share of (cluster, direction) bundles with every wire used.
             Bundle width B comes from the run name (_b<N>), else 4.

Usage: clb3d_report.py [--clb-xing-ns 0.549] RUN_DIR [RUN_DIR ...]
       clb3d_report.py --summary RUN_DIR [...]   # mean/min/max CP and mean WL over seeds (_s<N>)
       clb3d_report.py --geomean d1,d2,... RUN_DIR [...]   # per config: geomean over designs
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
        if text.startswith("| (intra 'clb'") and incr >= 0.99 * clb_xing_ns:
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


def tsv_edges(tsv, name, xing):
    """Used in-CLB edges that pay the crossing delay. VPR's audit also lists edges from the
    CLB's own pins (ids below the root pin count), which it puts on layer 0 whatever their
    pin_layer, and clock edges; neither pays a crossing, so both are dropped."""
    root = 101 + (4 if "v3c" in name else 0)   # I0[40] I1[40] O[20] (+X[4]) clk
    for line in open(tsv):
        f = line.rstrip("\n").split("\t")
        if f[0] == "edge" and int(f[3]) >= root and float(f[7]) >= 0.99 * xing * 1e-9:
            yield f


def run_result(d):
    txt = "\n".join(f.read_text(errors="ignore") for n in ("vpr_stdout.log", "openfpgashell.log", "vpr.out")
                    for f in sorted(Path(d).rglob(n)))
    cp = re.findall(r"Final critical path delay \(least slack\): ([\d.]+) ns", txt)
    wl = re.findall(r"Total wirelength: (\d+)", txt)
    if "Circuit successfully routed" in txt and cp and wl:
        return float(cp[-1]), int(wl[-1])
    return None


def geomean(designs, dirs):
    """Per config: geomean CP and WL vs sb66 over the designs both routed, after averaging seeds.
    Ratios are against sb66 at the same channel width and grid."""
    import math
    per = {}      # (config, design) -> list of (cp, wl) over seeds
    failed = {}   # config -> designs with a failed seed
    for d in map(Path, dirs):
        design = next((x for x in sorted(designs, key=len, reverse=True) if f"_{x}_cw" in d.name), None)
        if design is None:
            continue
        config = re.sub(r"_s\d+$", "", d.name.replace(f"_{design}_", "_", 1))
        r = run_result(d)
        if r is None:
            failed.setdefault(config, set()).add(design)
        else:
            per.setdefault((config, design), []).append(r)
    configs = sorted({c for c, _ in per} | set(failed))

    def base_of(c):  # sb66 at the same channel width and grid
        cw = re.search(r"_cw\d+", c).group(0)
        g = re.search(r"_g\d+", c)
        return "sb66" + cw + ("_ci" if c.endswith("_ci") or "_ci_" in c else "") + (g.group(0) if g else "")

    def mean(c, x, k):
        v = per[(c, x)]
        return sum(r[k] for r in v) / len(v)

    def gmean(vals):
        return math.exp(sum(map(math.log, vals)) / len(vals))

    # Each config is compared with sb66 on the designs BOTH routed (n_des), so configs that
    # were only run on some designs (e.g. spmv-only sweeps) don't shrink everyone's set.
    print(f"{'config':32s} {'n_des':>5s} {'CP_geo':>7s} {'vs_sb66':>7s} {'WL_geo':>9s} {'vs_sb66':>7s}  failed")
    for c in configs:
        base = base_of(c)
        ds = [x for x in designs if (c, x) in per and (base, x) in per
              and x not in failed.get(c, ()) and x not in failed.get(base, ())]
        if not ds:
            print(f"{c:32s} {0:5d} {'-':>7s} {'-':>7s} {'-':>9s} {'-':>7s}  {' '.join(sorted(failed.get(c, ())))}")
            continue
        cp, wl = gmean([mean(c, x, 0) for x in ds]), gmean([mean(c, x, 1) for x in ds])
        bcp, bwl = gmean([mean(base, x, 0) for x in ds]), gmean([mean(base, x, 1) for x in ds])
        print(f"{c:32s} {len(ds):5d} {cp:7.3f} {100 * (cp / bcp - 1):+6.1f}% {wl:9.0f} {100 * (wl / bwl - 1):+6.1f}%  "
              f"{' '.join(sorted(failed.get(c, ())))}")


def summary(dirs):
    groups = {}
    for d in map(Path, dirs):
        txt = "\n".join(f.read_text(errors="ignore") for n in ("vpr_stdout.log", "openfpgashell.log", "vpr.out")
                        for f in sorted(d.rglob(n)))
        cp = re.findall(r"Final critical path delay \(least slack\): ([\d.]+) ns", txt)
        wl = re.findall(r"Total wirelength: (\d+)", txt)
        if "Circuit successfully routed" in txt and cp and wl:
            groups.setdefault(re.sub(r"_s\d+$", "", d.name), []).append((float(cp[-1]), int(wl[-1])))
    print(f"{'config (over seeds)':40s} {'n':>2s} {'CP_mean':>8s} {'CP_min':>7s} {'CP_max':>7s} {'WL_mean':>9s}")
    for name in sorted(groups):
        v = groups[name]
        cps = [c for c, _ in v]
        print(f"{name:40s} {len(v):>2d} {sum(cps) / len(v):8.3f} {min(cps):7.3f} {max(cps):7.3f} "
              f"{sum(w for _, w in v) / len(v):9.0f}")


def main():
    args = sys.argv[1:]
    if args[:1] == ["--summary"]:
        return summary(args[1:])
    if args[:1] == ["--geomean"]:
        return geomean(args[1].split(","), args[2:])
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
        edges = sum(1 for f in tsv_edges(tsv, d.name, xing)) if tsv else "-"
        clbs = re.findall(r"Netlist clb blocks:\s*(\d+)", txt)
        luts = re.findall(r"^\s*lut6\s*:\s*(\d+)", txt, re.M)
        density = f"{int(luts[-1]) / int(clbs[-1]):.1f}" if clbs and luts and int(clbs[-1]) else "-"
        sat = "-"
        if tsv and re.match(r"v\d", d.name):
            m = re.search(r"_b(\d+)", d.name)
            width = int(m.group(1)) if m else 4
            used = {}
            for f in tsv_edges(tsv, d.name, xing):
                used.setdefault((f[1], f[5], f[6]), set()).add(f[4])
            nclb = int(clbs[-1]) if clbs else 0
            if width and nclb:
                sat = f"{100 * sum(len(v) >= width for v in used.values()) / (2 * nclb):.1f}"
        print(f"{d.name:40s} {routed:>6s} {cp[-1] if cp else '-':>7s} {wl[-1] if wl else '-':>9s} "
              f"{rx:>7} {cx:>5} {edges:>9} {clbs[-1] if clbs else '-':>6} {density:>7} {sat:>5}")


if __name__ == "__main__":
    main()
