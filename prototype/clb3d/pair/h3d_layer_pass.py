#!/usr/bin/env python3
"""h3d_layer_pass.py H3D.net CRIT.tsv OUT.net [--exp 8] [--tight 1] [--fixed 1]

Post-pack layer pass for the h3d 3D CLB. VPR packs h3d normally (20 related LUTs per tile, which is what
keeps h3d's wirelength low), but it picks the half, and so the die, of each LUT almost arbitrarily. This
pass keeps every LUT in its cluster and only re-decides which half (die) it sits in.

Cost, summed over atom connections (criticality and budget flag from --pack_criticality_file):
    (crit ** EXP + TIGHT * budget_tight)  x  [the two LUTs end up on different dies]
for connections inside one cluster (they would use the 4-wire bundle, one crossing) and between clusters
(the routed wire or input pin crosses). DSP/memory inputs and IO pull towards die 0, DSP/memory outputs
towards die 1 (as in pair.py).

Legal moves per cluster: move one LUT (FLE in LUT mode) into a free slot of the other half, or swap two.
Kept per half: <= 10 FLEs, <= 40 distinct outside nets (its own input pins), and <= 4 distinct LUTs feeding
the other half (the bundle). Adder FLEs (carry chain) never move. Clusters that send an input pin through
the bundle are left as packed. Sweeps over all clusters until a sweep gains nothing.
The rewritten .net is placed and routed by VPR (--net_file OUT.net --place --route).
"""
import argparse, collections, re, sys
import xml.etree.ElementTree as ET

ap = argparse.ArgumentParser()
ap.add_argument("net"); ap.add_argument("crit"); ap.add_argument("out")
ap.add_argument("--exp", type=float, default=8.0)
ap.add_argument("--tight", type=float, default=1.0)
ap.add_argument("--fixed", type=float, default=1.0)
ap.add_argument("--sweeps", type=int, default=10)
ap.add_argument("--bundle", type=int, default=4)
ap.add_argument("--pins", type=int, default=40)
ap.add_argument("--debug-range", default="", help="lo:hi: rewrite only changed clusters number lo..hi-1 (debug)")
a = ap.parse_args()

tree = ET.parse(a.net); root = tree.getroot()
tops = root.findall("block")
kind = [b.get("instance").split("[")[0] for b in tops]
def ports(e, sec):
    s = e.find(sec)
    return {} if s is None else {p.get("name"): (p.text or "").split() for p in s}

class Fle:
    __slots__ = ("el", "c", "h", "s", "fixed", "src", "ext_out", "clk", "id")
fles, owner = [], {}            # owner: atom name -> Fle, or ("top", t) for non-CLB blocks
clusters = {}                    # t -> dict
for t, b in enumerate(tops):
    if kind[t] != "clb":
        for e in b.iter("block"):
            if e.get("name") not in (None, "open") and e.find("block") is None: owner[e.get("name")] = ("top", t)
        continue
    top_in = ports(b, "inputs")
    halves = {}
    for hb in b.findall("block"):
        h = int(hb.get("instance")[5])
        halves[h] = hb
    cl = {"t": t, "frozen": False, "slots": {0: [None] * 10, 1: [None] * 10}, "halves": halves}
    hp = {h: (ports(hb, "inputs"), ports(hb, "outputs")) for h, hb in halves.items() if hb.get("name") != "open"}
    for h, (hin, hout) in hp.items():
        if any(x.startswith("half[") and ".I[" in x for x in hout.get("BO", [])): cl["frozen"] = True
    def resolve(h, tok):
        if tok == "open": return None
        m = re.fullmatch(r"half\.I\[(\d+)\]->crossbar", tok)
        if m:
            pin = hp[h][0]["I"][int(m.group(1))]
            mm = re.fullmatch(r"clb\.I(\d)\[(\d+)\]->in\d", pin)
            return ("ext", top_in[f"I{mm.group(1)}"][int(mm.group(2))])
        m = re.fullmatch(r"fle\[(\d+)\]\.out\[0\]->crossbar", tok)
        if m: return ("fle", h, int(m.group(1)))
        m = re.fullmatch(r"half\.BI\[(\d+)\]->crossbar", tok)
        if m:
            bi = hp[h][0]["BI"][int(m.group(1))]
            mm = re.fullmatch(r"half\[(\d)\]\.BO\[(\d+)\]->bundle_\w+", bi)
            o = int(mm.group(1)); bo = hp[o][1]["BO"][int(mm.group(2))]
            m2 = re.fullmatch(r"fle\[(\d+)\]\.out\[0\]->bundle_sel", bo)
            if m2: return ("fle", o, int(m2.group(1)))
            cl["frozen"] = True; return ("pinbundle", tok)
        raise SystemExit(f"unknown token {tok}")
    raw = []
    for h, hb in halves.items():
        if hb.get("name") == "open": continue
        for fe in hb.findall("block"):
            s = int(re.fullmatch(r"fle\[(\d+)\]", fe.get("instance")).group(1))
            if fe.get("name") == "open": continue
            f = Fle(); f.el, f.c, f.h, f.s = fe, t, h, s
            # Adder FLEs (carry chain) and FF-only FLEs (LUT used as a wire: VPR's post-route pin fix-up
            # cannot re-route those after a move) stay where they are.
            f.fixed = fe.get("mode") != "n1_lut6" or any(e.get("name") == "open" and e.get("mode") == "wire"
                                                          for e in fe.iter("block"))
            fin = ports(fe, "inputs")
            f.src = [resolve(h, x) for x in fin.get("in", [])]
            f.ext_out = hp[h][1]["O"][s] != "open"
            f.clk = ports(fe, "clocks").get("clk", ["open"])[0] != "open"
            f.id = len(fles); fles.append(f); raw.append(f)
            cl["slots"][h][s] = f
            for e in fe.iter("block"):
                if e.get("name") not in (None, "open") and e.find("block") is None: owner[e.get("name")] = f
    # turn ("fle", h, k) into Fle objects
    for f in raw:
        f.src = [cl["slots"][x[1]][x[2]] if x and x[0] == "fle" else x for x in f.src]
    cl["fles"] = raw
    cl["had"] = {h: any(f.h == h for f in raw) for h in (0, 1)}
    clusters[t] = cl

# ---- weights
adj = collections.defaultdict(lambda: collections.defaultdict(float))
pull = collections.defaultdict(lambda: [0.0, 0.0])
for line in open(a.crit):
    if line.startswith("#"): continue
    x = line.rstrip("\n").split("\t")
    s, d, c = owner.get(x[0]), owner.get(x[1]), float(x[2])
    tight = len(x) > 3 and x[3] == "1"
    if s is None or d is None or s is d: continue
    w = c ** a.exp + (a.tight if tight else 0.0)
    if w <= 0: continue
    sf, df = isinstance(s, Fle), isinstance(d, Fle)
    if sf and df: adj[s.id][d.id] += w; adj[d.id][s.id] += w
    elif sf and not df:
        if kind[d[1]] in ("complex_dsp", "spram", "io"): pull[s.id][1] += a.fixed * w
    elif df and not sf:
        if kind[s[1]] in ("complex_dsp", "spram"): pull[d.id][0] += a.fixed * w
        elif kind[s[1]] == "io": pull[d.id][1] += a.fixed * w

def gain(f, nh):   # cost saved if f sits on half nh instead of f.h (others fixed)
    if nh == f.h: return 0.0
    g = pull[f.id][f.h] - pull[f.id][nh]
    for u, w in adj[f.id].items():
        uh = fles[u].h
        g += (w if uh != f.h else 0.0) - (w if uh != nh else 0.0)
    return g
def total():
    s = sum(pull[f.id][f.h] for f in fles)
    s += sum(w for f in fles for u, w in adj[f.id].items() if f.id < u and fles[u].h != f.h)
    return s

def legal(cl):
    for h in (0, 1):
        members = [f for f in cl["fles"] if f.h == h]
        if len(members) > 10: return False
        if not members and cl["had"][h]: return False   # never empty a half (VPR's post-route sync trips on it)
        ext = {x[1] for f in members for x in f.src if x and not isinstance(x, Fle) and x[0] == "ext"}
        if len(ext) > a.pins: return False
        up = {x.id for f in cl["fles"] if f.h != h for x in f.src if isinstance(x, Fle) and x.h == h}
        if len(up) > a.bundle: return False
    return True

start = total()
moves = swaps = 0
for sweep in range(a.sweeps):
    gained = 0.0
    for cl in clusters.values():
        if cl["frozen"]: continue
        mov = [f for f in cl["fles"] if not f.fixed]
        while True:
            best = (1e-9, None)
            for f in mov:
                g = gain(f, 1 - f.h)
                if g > best[0]:
                    f.h = 1 - f.h
                    if legal(cl): best = (g, (f,))
                    f.h = 1 - f.h
            for i, f in enumerate(mov):
                for f2 in mov[i + 1:]:
                    if f.h == f2.h: continue
                    g = gain(f, f2.h) + gain(f2, f.h) - 2 * adj[f.id].get(f2.id, 0.0)
                    if g > best[0]:
                        f.h, f2.h = f2.h, f.h
                        if legal(cl): best = (g, (f, f2))
                        f.h, f2.h = f2.h, f.h
            if best[1] is None: break
            if len(best[1]) == 1: best[1][0].h ^= 1; moves += 1
            else: f, f2 = best[1]; f.h, f2.h = f2.h, f.h; swaps += 1
            gained += best[0]
    if gained <= 1e-9: break
end = total()

if a.debug_range:
    lo, hi = map(int, a.debug_range.split(":"))
    k = 0
    for cl in clusters.values():
        if any(cl["slots"][f.h][f.s] is not f for f in cl["fles"]):
            if not (lo <= k < hi):
                for f in cl["fles"]: f.h = next(h for h in (0, 1) if f in cl["slots"][h])
            k += 1
# ---- rewrite
def P(parent, name, toks): e = ET.SubElement(parent, "port", {"name": name}); e.text = " ".join(toks)
changed = 0
for t, cl in clusters.items():
    if cl["frozen"] or all(f.h == f.s // 100 + (f.h) and False for f in cl["fles"]):
        pass
    b = tops[t]
    # did anything move?
    orig = {f.id: f for f in cl["fles"]}
    moved = [f for f in cl["fles"] if cl["slots"][f.h][f.s] is not f]
    if not moved: continue
    changed += 1
    slots = {0: [None] * 10, 1: [None] * 10}
    for f in cl["fles"]:
        if cl["slots"][f.h][f.s] is f: slots[f.h][f.s] = f
    for f in moved:
        k = slots[f.h].index(None); slots[f.h][k] = f; f.s = k
    top_in = ports(b, "inputs"); top_out = ports(b, "outputs"); top_clk = ports(b, "clocks")
    newI = {0: [], 1: []}; bo = {0: [], 1: []}
    for h in (0, 1):
        for f in slots[h]:
            if f is None: continue
            for x in f.src:
                if x and not isinstance(x, Fle) and x[0] == "ext" and x[1] not in newI[h]: newI[h].append(x[1])
                if isinstance(x, Fle) and x.h != h and x not in bo[x.h]: bo[x.h].append(x)
    old_halves = cl["halves"]
    for hb in list(b.findall("block")): b.remove(hb)
    ins, outs = b.find("inputs"), b.find("outputs")
    for p in ins:
        n = p.get("name")
        if n in ("I0", "I1"):
            h = int(n[1]); p.text = " ".join(newI[h] + ["open"] * (40 - len(newI[h])))
    for p in outs:
        if p.get("name") == "O":
            p.text = " ".join(f"half[{h}].O[{s}]->outs{h}" if slots[h][s] is not None and slots[h][s].ext_out else "open"
                              for h in (0, 1) for s in range(10))
    for h in (0, 1):
        members = [f for f in slots[h] if f is not None]
        oh = old_halves.get(h)
        if not members:
            b.append(ET.Element("block", {"name": "open", "instance": f"half[{h}]"})); continue
        oldname = oh.get("name") if oh is not None else None
        names = {e.get("name") for f in members for e in f.el.iter("block")}
        hb = ET.SubElement(b, "block", {"name": oldname if oldname in names and oldname != "open" else members[0].el.get("name"),
                                         "instance": f"half[{h}]", "mode": "default"})
        hi, ho, hc = ET.SubElement(hb, "inputs"), ET.SubElement(hb, "outputs"), ET.SubElement(hb, "clocks")
        oin = ports(oh, "inputs") if oh is not None and oh.get("name") != "open" else {}
        oout = ports(oh, "outputs") if oh is not None and oh.get("name") != "open" else {}
        P(hi, "I", [f"clb.I{h}[{j}]->in{h}" if j < len(newI[h]) else "open" for j in range(40)])
        o = 1 - h; dirn = "up" if o == 0 else "down"   # BI of half h comes from half o
        P(hi, "BI", [f"half[{o}].BO[{j}]->bundle_{'up' if h == 1 else 'down'}" if j < len(bo[o]) else "open" for j in range(a.bundle)])
        P(hi, "cin", oin.get("cin", ["open"]))
        P(ho, "O", [f"fle[{s}].out[0]->outs" if slots[h][s] is not None and slots[h][s].ext_out else "open" for s in range(10)])
        P(ho, "BO", [f"fle[{bo[h][j].s}].out[0]->bundle_sel" if j < len(bo[h]) else "open" for j in range(a.bundle)])
        P(ho, "cout", oout.get("cout", ["open"]))
        P(hc, "clk", ["clb.clk[0]->clks" if any(f.clk for f in members) else "open"])
        for s in range(10):
            f = slots[h][s]
            if f is None:
                hb.append(ET.Element("block", {"name": "open", "instance": f"fle[{s}]"})); continue
            f.el.set("instance", f"fle[{s}]")
            toks = []
            for x in f.src:
                if x is None: toks.append("open")
                elif isinstance(x, Fle):
                    toks.append(f"fle[{x.s}].out[0]->crossbar" if x.h == h else f"half.BI[{bo[x.h].index(x)}]->crossbar")
                else: toks.append(f"half.I[{newI[h].index(x[1])}]->crossbar")
            f.el.find("inputs/port[@name='in']").text = " ".join(toks)
            hb.append(f.el)
ET.indent(root, "\t")
tree.write(a.out, xml_declaration=True, encoding="unicode")
cut = sum(1 for f in fles for u in adj[f.id] if f.id < u and fles[u].h != f.h)
print(f"h3d_layer_pass: {len(fles)} FLEs in {len(clusters)} clusters ({sum(c['frozen'] for c in clusters.values())} frozen); "
      f"{moves} moves, {swaps} swaps, {changed} clusters changed; cut cost {start:.1f} -> {end:.1f}; weighted pairs split {cut}")
