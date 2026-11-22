#!/usr/bin/env python3
"""The in-CLB layer crossing against the cheapest hop through the routing, at each crossing delay
in delays_crossings.json (the sets of run_crossings.sh and run_pinpath.sh).

In-CLB crossing path (split fabric): a feedback connection to an FLE on the other layer,
  xbar_fb + clb_crossing.
Cheapest routing hop (stacked fabric, the baseline): an FLE output into a neighbouring CLB over
  one L4 hop, l4 + cb + xbar_pin; with a layer change it also pays the stacked fabric's
  route_crossing.
The FLE output stage (ble) is common to both and left out. A ratio above 1 means crossing inside
the CLB is cheaper than leaving it. Delays in ps.
Usage: hop_ratio.py [JSON]
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
POINTS = [  # label, split set, stacked set
    ("1.0x (SPICE)", "3d20own_w100", "3d10stack_w100"),
    ("1.36x", "3d20own_w100_k136", "3d10stack_w100_k136"),
    ("1.49x", "3d20own_w100_k149", "3d10stack_w100_k149"),
    ("1.62x", "3d20own_w100_k162", "3d10stack_w100_k162"),
    ("1.62x + pins", "3d20own_w100_k162pin", "3d10stack_w100_k162"),
    ("1.75x", "3d20own_w100_k175", "3d10stack_w100_k175"),
    ("2.0x", "3d20own_w100_k200", "3d10stack_w100_k200"),
    ("2.24x", "3d20own_w100_k224", "3d10stack_w100_k224"),
    ("2.72x", "3d20own_w100_k272", "3d10stack_w100_k272"),
    ("3.0x", "3d20own_w100_k300", "3d10stack_w100_k300"),
]


def main():
    d = json.load(open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "delays_crossings.json")))
    print(f"{'crossing':16}{'clb_crossing':>13}{'in-CLB path':>13}{'routing hop':>13}{'hop + layer':>13}"
          f"{'hop / in-CLB':>14}{'(+ layer) / in-CLB':>20}")
    for label, sp, st in POINTS:
        s, t = d[sp], d[st]
        inclb = s["xbar_fb"] + s["clb_crossing"]
        hop = t["l4"] + t["cb"] + t["xbar_pin"]
        hopx = hop + t["route_crossing"]
        print(f"{label:16}{s['clb_crossing']:13.0f}{inclb:13.0f}{hop:13.0f}{hopx:13.0f}{hop / inclb:14.2f}{hopx / inclb:20.2f}")


if __name__ == "__main__":
    main()
