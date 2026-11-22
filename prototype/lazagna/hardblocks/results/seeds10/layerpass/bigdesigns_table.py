#!/usr/bin/env python3
"""Experiment F table: lstm and dla_like.small, a separate test outside the 10 designs
(bigdesigns_rule.txt, run_newdesigns.sh). Same ratios and columns as layerpass_table.py (per design,
mean CPD over seeds routed in both files; geomean over designs).
Usage: bigdesigns_table.py [OUT]   (OUT: run_newdesigns.sh's output; default: bigdesigns/)
"""
import os
import sys

import layerpass_table as lt


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(lt.HERE, "bigdesigns")
    for clock, sub in (("ideal", "ideal"), ("routed", "route")):
        print(f"== {clock} clocks")
        print(lt.HEAD)
        for tag in ("k100", "k162pin"):
            f = {"off": f"{out}/{tag}_{sub}/split/results_columns.csv",
                 "stack": f"{out}/{tag}_{sub}/stack/results_columns.csv",
                 "on": f"{out}/on/{tag}_{sub}/split/results_columns.csv"}
            lt.row(f"{tag} big: off / stacked", f["off"], f["stack"])
            lt.row(f"{tag} big: on / stacked", f["on"], f["stack"])
            lt.row(f"{tag} big: on / off", f["on"], f["off"])
            for kind, path in f.items():
                failed = lt.load(path)[1]
                if failed:
                    print(f"{'':30}{kind} runs that failed: {', '.join(failed)}")
        print()


if __name__ == "__main__":
    main()
