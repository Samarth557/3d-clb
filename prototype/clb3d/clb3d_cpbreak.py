#!/usr/bin/env python3
"""Critical-path breakdown: where the delay of Path 1 goes, per run and averaged per config.

Reads report_timing.setup.rpt (written with --timing_report_detail detailed) from each RUN_DIR.
Buckets (ns):
  route     inter-block routing: OPIN/CHAN/IPIN steps (wires, CBs, SB hops, 3D SB hops)
  xdie      the part of `route` spent on steps that change die (count in xd#). xd# splits into
            xs# (a wire entered from the other die: 3D SB hop or inter-die output driver, which
            costs ~0.137 ns more than a same-die hop in the stock template) and xc# (an input
            pin fed from the other die's wire: the template's inter-die input CB, same 106 ps as
            same-die, i.e. free unless INDIE=1)
  clb       intra-CLB routing without a die crossing (crossbar, feedback, output mux)
  clbx      intra-CLB steps of >= 0.99 x --xing (die crossing inside the CLB: bundle,
            LUT-as-wire + bundle, split feedback); count in cx#
  lut ff    LUT delay; FF clock-to-Q + setup
  dsp mem   multiplier / memory primitive delays plus their intra-block routing
  other     io and anything else (the clock network cancels out and is left out)
Usage: clb3d_cpbreak.py [--xing-ns 0.137] [--by-config] RUN_DIR [...]
       --by-config: average over designs too (run name minus its design and seed)
       (config = run name without _s<N>; runs of one config are averaged)
"""
import re
import sys
from pathlib import Path

ROW = re.compile(r"^(.*?)\s+(-?[\d.]+)\s+(-?[\d.]+)$")
LAYER = re.compile(r"\((\d+),(\d+),(\d+)")
KEYS = ("route", "xdie", "clb", "clbx", "lut", "ff", "dsp", "mem", "other")


def path_one(text):
    m = re.search(r"#Path 1\n(.*?)(?:\n#Path 2|\Z)", text, re.S)
    if not m:
        return "", "", 0.0
    body = m.group(1)
    start = re.search(r"Startpoint\s*:\s*(\S+)", body)
    arrival, rest = (body.split("data arrival time", 1) + [""])[:2]
    setup = re.search(r"cell setup time\s+(-?[\d.]+)", rest)
    return arrival, start.group(1) if start else "", -float(setup.group(1)) if setup else 0.0


def breakdown(rpt, xing):
    arrival, start, setup = path_one(rpt.read_text(errors="ignore"))
    b = dict.fromkeys(KEYS, 0.0)
    b["ff"] += setup
    xd = cx = xs = 0
    started = False   # the launch clock network cancels against the capture clock: skip it
    tcq = 0.0
    last_layer = None
    for line in arrival.splitlines():
        if not started:
            if line.startswith(start + " "):
                started = True
                b["ff"] += tcq
            else:
                m = ROW.match(line.strip())
                tcq = float(m.group(2)) if m and "Tcq" in m.group(1) else 0.0
            continue
        m = ROW.match(line.strip())
        if not m:
            continue
        text, incr = m.group(1), float(m.group(2))
        if text.startswith("| (primitive"):
            p = re.search(r"primitive '([^']+)'", text).group(1)
            if p == ".names":
                b["lut"] += incr
            elif p == ".latch":
                b["ff"] += incr
            elif "mult" in p or "dsp" in p:
                b["dsp"] += incr
            elif "ram" in p:
                b["mem"] += incr
            else:
                b["other"] += incr
        elif text.startswith("| (intra"):
            blk = re.search(r"intra '([^']+)'", text).group(1)
            if blk.startswith("clb"):
                if incr >= 0.99 * xing:
                    b["clbx"] += incr
                    cx += 1
                else:
                    b["clb"] += incr
            elif "dsp" in blk:
                b["dsp"] += incr
            elif "ram" in blk:
                b["mem"] += incr
            else:
                b["other"] += incr
        elif text.startswith(("| (OPIN", "| (CHAN", "| (IPIN")):
            b["route"] += incr
            layers = [int(z) for _, _, z in LAYER.findall(text)]
            if layers:
                if not text.startswith("| (OPIN") and last_layer is not None and layers[0] != last_layer:
                    b["xdie"] += incr
                    xd += 1
                    xs += not text.startswith("| (IPIN")
                last_layer = layers[-1]
        elif text.startswith("| (inter-block"):
            b["route"] += incr
    return b, xd, cx, xs


def main():
    args = sys.argv[1:]
    xing = 0.137
    by_config = False
    while args[:1] in (["--xing-ns"], ["--by-config"]):
        if args[0] == "--by-config":
            by_config, args = True, args[1:]
        else:
            xing, args = float(args[1]), args[2:]
    hdr = f"{'run':40s} {'CP':>6s} " + " ".join(f"{k:>6s}" for k in KEYS) + f" {'xs#':>4s} {'xc#':>4s} {'cx#':>4s}"
    print(hdr)
    groups = {}
    for d in map(Path, args):
        rpt = next(iter(sorted(d.rglob("report_timing.setup.rpt"))), None)
        if not rpt:
            continue
        b, xd, cx, xs = breakdown(rpt, xing)
        cp = sum(v for k, v in b.items() if k != "xdie")
        print(f"{d.name:40s} {cp:6.2f} " + " ".join(f"{b[k]:6.2f}" for k in KEYS) + f" {xs:4d} {xd - xs:4d} {cx:4d}")
        key = re.sub(r"_s\d+$", "", d.name)
        if by_config:
            key = re.sub(r"^([a-z0-9]+)_.*?_(cw\d+)", r"\1_\2", key)
        groups.setdefault(key, []).append((cp, b, xs, xd - xs, cx))
    if len(groups) > 1 or any(len(v) > 1 for v in groups.values()):
        print("\nshare of CP (%), averaged over the runs of each config")
        print(f"{'config':40s} {'n':>2s} " + " ".join(f"{k:>6s}" for k in KEYS) + f" {'xs#':>4s} {'xc#':>4s} {'cx#':>4s}")
        for name in sorted(groups):
            v = groups[name]
            sh = {k: sum(100 * r[1][k] / r[0] for r in v if r[0]) / len(v) for k in KEYS}
            print(f"{name:40s} {len(v):2d} " + " ".join(f"{sh[k]:6.1f}" for k in KEYS)
                  + "".join(f" {sum(r[i] for r in v) / len(v):4.1f}" for i in (2, 3, 4)))


if __name__ == "__main__":
    main()
