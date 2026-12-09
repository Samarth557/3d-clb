#!/usr/bin/env python3
# shim: yowasp yosys 0.45 (same version as the VM) can only open paths relative to the cwd
import os, re, sys
here = os.getcwd()
rel = lambda m: os.path.relpath(m.group(0), here)
args = []
for a in sys.argv[1:]:
    if a.endswith(".ys") and os.path.isfile(a):
        s = open(a).read()
        s = re.sub(r"(?<![\w.+])/(?:home|tmp|usr)/[^\s;\"']+", rel, s)
        open(a[:-3] + "_rel.ys", "w").write(s); a = a[:-3] + "_rel.ys"
    elif a.startswith("/"):
        a = os.path.relpath(a, here)
    args.append(a)
os.execv("/tmp/y45/bin/yowasp-yosys", ["yowasp-yosys"] + args)
