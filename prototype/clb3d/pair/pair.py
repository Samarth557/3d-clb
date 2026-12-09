#!/usr/bin/env python3
"""pair.py HALF.net CRIT.tsv OUT.net [options]   -- half-cluster pairing for the h3d 3D CLB

Step 1 (VPR, before this script) packed the design with make_half_arch.py's arch: every CLB is a one-die
10-FLE cluster (a "half"), and the packer wrote each connection's criticality and budget flag
(--pack_criticality_file, --pack_die_budget on). This script:

  2. Die split. Every half gets die 0 or die 1. Cost of a connection between two halves on different dies:
        crit ** EXP   (+ TIGHT if its slack budget does not cover a crossing)
     Connections to fixed pins pull too: DSP/memory inputs and IO sit on die 0, DSP/memory outputs on die 1.
     Carry chains fix some dies: a half whose chain goes on into another half must be half 0 (die 0) and
     its successor half 1 (die 1) of the same tile, because h3d's chain only climbs half 0 -> half 1.
     Search: greedy start, then sweeps of single moves (within the balance limit) and best-gain swaps,
     until nothing improves. The two dies keep (almost) the same number of halves, so tiles stay full.
  3. Pairing. One die-0 half and one die-1 half share a tile (same x, y). Chain pairs first, then each
     die-0 half takes the die-1 half it shares the most nets with (wirelength), then the rest in order.
  4. Writes OUT.net for the h3d arch: half 0 / half 1 of each clb hold the two halves' FLEs unchanged;
     DSP, memory and IO clusters are copied as packed. VPR then places and routes it
     (--net_file OUT.net --place --route --verify_file_digests off).
"""
import argparse, collections, random, re, sys
import xml.etree.ElementTree as ET

p = argparse.ArgumentParser()
p.add_argument("net"); p.add_argument("crit"); p.add_argument("out")
p.add_argument("--exp", type=float, default=8.0)
p.add_argument("--tight", type=float, default=1.0, help="extra cost of cutting a budget-tight connection")
p.add_argument("--fixed", type=float, default=1.0, help="weight multiplier for pulls from DSP/memory/IO pins")
p.add_argument("--tol", type=float, default=0.005, help="allowed die imbalance (fraction of halves)")
p.add_argument("--random", action="store_true", help="control: random die split (same balance, same pairing)")
p.add_argument("--seed", type=int, default=1)
a = p.parse_args()
random.seed(a.seed)

root = ET.parse(a.net).getroot()
tops = root.findall("block")
kind = [b.get("instance").split("[")[0] for b in tops]

def port(b, sec, name):
    e = b.find(f"{sec}/port[@name='{name}']")
    return e.text.split() if e is not None and e.text else []

# ---- atoms -> top block, and which pins of DSP/memory/IO they meet
owner = {}
def leaves(b, t):
    kids = b.findall("block")
    if not kids:
        if b.get("name") not in (None, "open"): owner[b.get("name")] = t
    for k in kids: leaves(k, t)
for t, b in enumerate(tops): leaves(b, t)
halves = [t for t in range(len(tops)) if kind[t] == "clb"]
H = {t: i for i, t in enumerate(halves)}

# ---- carry chains: half A's cout net feeds half B's cin
cout_net = {t: port(tops[t], "outputs", "cout") for t in halves}
cin_net = {t: port(tops[t], "inputs", "cin") for t in halves}
coutmap = {}
for t in halves:
    for i, tok in enumerate(port(tops[t], "outputs", "cout")):
        if tok != "open": coutmap[t] = True
net_of_cout = {}   # net name driven by a half's cout: we only know the internal text, so use atoms
# The cout net's name is the driving atom's output net; find it from the next half's cin port (a net name).
cin_nets = {t: [x for x in cin_net[t] if x != "open"] for t in halves}
forced_die, pairs = {}, []
# A half with a used cout drives a net; its partner is the half whose cin carries that net. The driver of a
# cin net is an adder in another half: look it up via the criticality file's driver->sink rows below.
crit_rows = []
for line in open(a.crit):
    if line.startswith("#"): continue
    f = line.rstrip("\n").split("\t")
    crit_rows.append((f[0], f[1], float(f[2]), int(f[3]) if len(f) > 3 else 0))

adj = collections.defaultdict(lambda: collections.defaultdict(float))   # half -> half -> cut cost
share = collections.defaultdict(lambda: collections.defaultdict(int))    # half -> half -> connections (WL)
pull = collections.defaultdict(lambda: [0.0, 0.0])                       # half -> cost if on die 0 / die 1
# Directional pin dies: inputs of DSP/memory and IO pads on die 0; outputs of DSP/memory on die 1.
for src, dst, c, tight in crit_rows:
    ts, td = owner.get(src), owner.get(dst)
    if ts is None or td is None or ts == td: continue
    w = c ** a.exp + (a.tight if tight == 1 else 0.0)
    ks, kd = kind[ts], kind[td]
    if ks == "clb" and kd == "clb":
        adj[ts][td] += w; adj[td][ts] += w
        share[ts][td] += 1; share[td][ts] += 1
    elif ks == "clb" and kd in ("complex_dsp", "spram", "io"):
        pull[ts][1] += a.fixed * w          # sink pin on die 0: being on die 1 costs
    elif kd == "clb" and ks in ("complex_dsp", "spram"):
        pull[td][0] += a.fixed * w          # source pin on die 1: being on die 0 costs
    elif kd == "clb" and ks == "io":
        pull[td][1] += a.fixed * w

# chain links: a cin net that is not a constant comes from the cout of another half
cin_driver = {}
for src, dst, c, tight in crit_rows:
    ts, td = owner.get(src), owner.get(dst)
    if ts is not None and td is not None and ts != td and kind[ts] == kind[td] == "clb":
        if cin_nets.get(td) and any(n not in ("$false", "$true") for n in cin_nets[td]) and \
           any(x != "open" for x in cout_net[ts]) and ".k[" in src and ".k[" in dst:
            cin_driver.setdefault(td, set()).add(ts)
conflicts = 0
for b, drivers in cin_driver.items():
    if len(drivers) != 1: conflicts += 1; continue
    (aa,) = drivers
    pairs.append((aa, b))
    for t, d in ((aa, 0), (b, 1)):
        if forced_die.get(t, d) != d: conflicts += 1
        forced_die[t] = d
in_pair = {t for pr in pairs for t in pr}
for t in halves:   # a chain that starts here (constant cin) needs half 0; a chain leaving to logic needs half 1
    if t in in_pair: continue
    if cin_nets[t]: forced_die[t] = 0
    elif any(x != "open" for x in cout_net[t]): forced_die[t] = 1
if conflicts: print(f"pair.py: WARNING {conflicts} carry-chain conflicts", file=sys.stderr)

# ---- die split
N = len(halves)
die = {}
def cost_on(t, d):
    return pull[t][d] + sum(w for u, w in adj[t].items() if u in die and die[u] != d)
order = sorted(halves, key=lambda t: -(sum(adj[t].values()) + sum(pull[t])))
cnt = [0, 0]
for t, d in forced_die.items(): die[t] = d; cnt[d] += 1
limit = (N + 1) // 2 + max(1, int(a.tol * N))
for t in order:
    if t in die: continue
    if a.random:
        d = random.randint(0, 1)
    else:
        c0, c1 = cost_on(t, 0), cost_on(t, 1)
        d = 0 if (c0 < c1 or (c0 == c1 and cnt[0] <= cnt[1])) else 1
    if cnt[d] >= limit: d = 1 - d
    die[t] = d; cnt[d] += 1

def total_cut():
    s = sum(pull[t][die[t]] for t in halves)
    s += sum(w for t in halves for u, w in adj[t].items() if t < u and die[t] != die[u])
    return s
start_cut = total_cut()
def gain(t):   # cost saved by moving t to the other die
    d = die[t]
    g = pull[t][d] - pull[t][1 - d]
    for u, w in adj[t].items():
        g += w if die[u] != d else -w
    return g
if not a.random:
    for sweep in range(30):
        moved = 0
        for t in sorted(halves, key=lambda t: -gain(t)):
            if t in forced_die: continue
            g = gain(t)
            if g <= 1e-12: continue
            d = die[t]
            if cnt[1 - d] + 1 > limit: continue
            die[t] = 1 - d; cnt[d] -= 1; cnt[1 - d] += 1; moved += 1
        # swaps keep the balance: best positive-gain half of each die
        for _ in range(N):
            best = {0: None, 1: None}
            for t in halves:
                if t in forced_die: continue
                g = gain(t)
                if best[die[t]] is None or g > best[die[t]][0]: best[die[t]] = (g, t)
            if not best[0] or not best[1]: break
            (g0, t0), (g1, t1) = best[0], best[1]
            if g0 + g1 - 2 * adj[t0].get(t1, 0.0) <= 1e-12: break
            die[t0], die[t1] = 1, 0; moved += 1
        if not moved: break
end_cut = total_cut()

# ---- pairing
side = {0: [t for t in halves if die[t] == 0], 1: [t for t in halves if die[t] == 1]}
partner = {}
for x, y in pairs: partner[x], partner[y] = y, x
free1 = set(t for t in side[1] if t not in partner)
for t in sorted((t for t in side[0] if t not in partner), key=lambda t: -sum(share[t].values())):
    cands = [(n, u) for u, n in share[t].items() if u in free1]
    if cands:
        u = max(cands)[1]; partner[t] = u; partner[u] = t; free1.discard(u)
rest0 = [t for t in side[0] if t not in partner]
rest1 = sorted(free1)
tiles = []
done = set()
for t in side[0]:
    if t in partner and t not in done: tiles.append((t, partner[t])); done |= {t, partner[t]}
for i in range(max(len(rest0), len(rest1))):
    tiles.append((rest0[i] if i < len(rest0) else None, rest1[i] if i < len(rest1) else None))

# ---- write
def retext(e, subs):
    for el in e.iter():
        if el.tag == "port" and el.text:
            toks = el.text.split()
            for old, new in subs: toks = [x.replace(old, new) for x in toks]
            el.text = " ".join(toks)

def make_half(t, h):
    if t is None:
        return ET.Element("block", {"name": "open", "instance": f"half[{h}]"})
    b = tops[t]
    hb = ET.Element("block", {"name": b.get("name"), "instance": f"half[{h}]", "mode": "default"})
    I = port(b, "inputs", "I")
    cin = [x for x in port(b, "inputs", "cin")]
    O = port(b, "outputs", "O"); cout = port(b, "outputs", "cout"); clk = port(b, "clocks", "clk")
    ins = ET.SubElement(hb, "inputs"); outs = ET.SubElement(hb, "outputs"); clks = ET.SubElement(hb, "clocks")
    def P(parent, name, toks): e = ET.SubElement(parent, "port", {"name": name}); e.text = " ".join(toks)
    P(ins, "I", [f"clb.I{h}[{j}]->in{h}" if x != "open" else "open" for j, x in enumerate(I)])
    P(ins, "BI", ["open"] * 4)
    if not cin or cin[0] == "open": P(ins, "cin", ["open"])
    else: P(ins, "cin", ["clb.cin[0]->carry_in" if h == 0 else "half[0].cout[0]->carry_up"])
    P(outs, "O", [x.replace("->clbouts1", "->outs") for x in O])
    P(outs, "BO", ["open"] * 4)
    P(outs, "cout", cout if cout else ["open"])
    P(clks, "clk", ["clb.clk[0]->clks" if clk and clk[0] != "open" else "open"])
    for k in b.findall("block"):
        k = ET.fromstring(ET.tostring(k))
        retext(k, [("clb.I[", "half.I["), ("clb.cin[", "half.cin["), ("clb.clk[", "half.clk[")])
        hb.append(k)
    return hb, I, cin, O, cout, clk

new = ET.Element("block", dict(root.attrib))
for sec in ("inputs", "outputs", "clocks"):
    e = root.find(sec)
    if e is not None: new.append(e)
idx = 0
for t in range(len(tops)):          # non-CLB clusters as packed
    if kind[t] == "clb": continue
    b = ET.fromstring(ET.tostring(tops[t])); b.set("instance", f"{kind[t]}[{idx}]"); new.append(b); idx += 1
for t0, t1 in tiles:
    parts = [make_half(t0, 0), make_half(t1, 1)]
    hb = [x if isinstance(x, ET.Element) else x[0] for x in parts]
    info = [None if isinstance(x, ET.Element) else x for x in parts]
    name = (tops[t0] if t0 is not None else tops[t1]).get("name")
    cb = ET.Element("block", {"name": name, "instance": f"clb[{idx}]", "mode": "default"}); idx += 1
    ins = ET.SubElement(cb, "inputs"); outs = ET.SubElement(cb, "outputs"); clks = ET.SubElement(cb, "clocks")
    def P(parent, name, toks): e = ET.SubElement(parent, "port", {"name": name}); e.text = " ".join(toks)
    for h in (0, 1):
        P(ins, f"I{h}", info[h][1] if info[h] else ["open"] * 40)
    c0 = info[0][2] if info[0] else []
    P(ins, "cin", c0 if c0 and c0[0] != "open" else ["open"])
    O = []
    for h in (0, 1):
        o = info[h][3] if info[h] else ["open"] * 10
        O += [f"half[{h}].O[{k}]->outs{h}" if x != "open" else "open" for k, x in enumerate(o)]
    P(outs, "O", O)
    c1 = info[1][4] if info[1] else []
    P(outs, "cout", ["half[1].cout[0]->carry_out"] if c1 and c1[0] != "open" and (t1 not in partner or True) and
      not (t1 in partner and False) else ["open"])
    clk_net = next((x[5][0] for x in info if x and x[5] and x[5][0] != "open"), "open")
    P(clks, "clk", [clk_net])
    for b in hb: cb.append(b)
    new.append(cb)
ET.indent(new, "\t")
ET.ElementTree(new).write(a.out, xml_declaration=True, encoding="unicode")
xcut = sum(1 for t in halves for u in adj[t] if t < u and die[t] != die[u])
print(f"pair.py: {N} halves -> {len(tiles)} tiles ({cnt[0]}/{cnt[1]} on die 0/1), {len(pairs)} carry pairs, "
      f"cut cost {start_cut:.1f} -> {end_cut:.1f}, half pairs split across dies {xcut} of "
      f"{sum(1 for t in halves for u in adj[t] if t < u)}")
