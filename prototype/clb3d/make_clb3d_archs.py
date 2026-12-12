#!/usr/bin/env python3
"""Build the clb3d step-1 architectures from LaZagna's stock 3D SB template.

Every arch here is the stock template (arch_files/templates/dsp_bram/vtr_arch_dsp_bram.xml)
with changes ONLY in <layout>, <models>, <tiles> and <complexblocklist> (golden rule).
<device>, <switchlist>, <segmentlist> and <directlist> are checked byte-for-byte against
the template, and the script stops if any of them differ.

Archs (one file each, written to OUT_DIR):
  split  Ryu Tran's split CLB, as in his "split CLB on stacked's routing" ablation
         (--n3d 20 --local-inputs): 20 FLEs, 10 per layer. Each layer's crossbar takes that
         layer's 40 input pins and all 20 FLE outputs; feedback from the other layer pays the
         crossing delay. All pins sit on their own layer and also reach the other layer
         (layer_offset="1").
  v1     Split crossbar + feedback bundle. Each layer is a child pb_type "half" (10 FLEs) with
         its own crossbar over its own 40 pins + its own 10 FLE outputs + B bundle wires from
         the other half. Each half picks B of its FLE outputs (B:10 mux) to send up/down.
         Only the bundle wires cross layers inside the CLB. Pins as in split.
  v1p    v1 whose bundle can also carry a raw input pin of its half (bundle mux over the 10 FLE
         outputs + 40 input pins, --pin-bundle-mux-ps, default 50 ps, an assumption). In v1 VPR's
         cluster router reaches a LUT on the other die from a pin on this die by using a free LUT
         as a wire + the bundle (~0.6 ns at 137 ps); v1p makes that ~0.26 ns.
  h1p    h1 with the v1p CLB.
  v2     v1, with input pins on their own layer only (no layer_offset). Outputs still reach both.
  v3a    v2, with output pins on their own layer only too. Layers meet only in the 3D switch
         blocks and the bundle.
  v3b    v3a + a 2:1 output mux per pin: pin O[k] (layer 0) takes FLE k of either half, and so
         does O[10+k] (layer 1). Any FLE can leave on either layer; the far leg pays a crossing.
  v3c    v3a + X express outputs per half: pins on the OTHER layer, each fed by a 10:1 mux over
         all of this half's FLEs (pays a crossing).
  pins3d Control: the stock 10-FLE CLB and layout, with every CLB pin also reaching the other
         layer (layer_offset="1"). Same pin reach as split/v1, no split CLB. Tiles only.
Heterogeneous layouts (Round 4). Hard-block counts equal the template's; every DSP/memory pin
reaches both layers, and under/over each hard block sits "clb2d", the stock 10-FLE CLB on one
layer with every pin reaching both layers (so LUT capacity per column also equals the template's):
  h1     v1 CLB; ALL DSP/memory on layer 1 at 2x column density, clb2d under each of them.
  h0     Control for h1: v1 CLB; the template's DSP/memory columns on layer 0, the same number
         shifted by 4 columns on layer 1, clb2d on the other layer of each. Hard blocks over
         logic on both layers, no logic/hard-block layer split.
  h1d    h1 with the layered DSP (after the 2-die DSP shared by S, 2026-12-03, ported to our
         template's models and delays): the DSP tile spans both layers; layer 0 holds optional
         input registers + the multiplier(s), layer 1 optional output registers; the l0->l1 edge
         pays --xing-ps. Inputs + clk on layer 0 only, results on layer 1 reaching both layers
         (as in their tile). DSP columns at startx 2 repeatx 4 (same DSP count as the template,
         each DSP now on both layers); memory on layer 1 at 2x density over clb2d.
  s1in   stage1 with every CLB pin (inputs too) reaching both layers (cause 3: pin reach).
  s1t    s1in, with the die-0 even columns (under the hard blocks) as a second CLB type clb2d
         (cause 2: two CLB types; pack with --balance_block_type_utilization on).
  h1e    h1p with nothing (EMPTY) under the hard blocks: one CLB type, paired (cause 1: pairing).
         Holds 2/3 of the LUTs; fine while the design fits.
  h3d2   h3d with the CLB's input pins on their own die only (like v2); outputs reach both.
  h3d    All-3D hetero fabric: v1p CLB everywhere, the layered DSP (multiplier die 0, output
         regs die 1) at startx 2 repeatx 8, a 2-die memory tile (address/data-in pins die 0,
         data-out die 1) at startx 6 repeatx 8. No 2D CLB. LUT capacity equals the template's;
         hard-block sites are half the template's (each now uses both dies).
  stage1 Our Stage 1 hetero arch on this VPR: stock CLB, outputs and IO inpads reach both
         layers, layer 0 logic only, all DSP/memory on layer 1 at 2x density.

Delays: template LUT/FF/crossbar delays. Crossbars wider than the stock 50 inputs are slowed
with Ryu's measured scale for the 60-input split crossbar (1.043 pins / 1.023 feedback),
interpolated linearly in the number of crossbar inputs. In-CLB crossing = --xing-ps
(default 549 ps, his laid-out number; his SPICE number is 339 ps). Bundle select mux =
--bundle-mux-ps (default 30 ps, an assumption). Needs the split-3d-clb VPR patch
(layer_span, pin_layer, instance_layer_offsets, layer_crossing_delay).

Usage: python3 make_clb3d_archs.py TEMPLATE.xml OUT_DIR [--xing-ps 549] [--bundle 4]
           [--express 2] [--bundle-mux-ps 30] [--only split,v1,...]
"""
import argparse
import re
import sys
from pathlib import Path

N_HALF = 10            # FLEs per layer
IN_HALF = 40           # input pins per layer
STOCK_XBAR_IN = 50     # stock crossbar: 40 pins + 10 feedback
XBAR_PIN_PS, XBAR_FB_PS = 95.0, 75.0      # template crossbar delays
TILE_AREA_10 = 53894                      # template clb tile area (10 FLEs)
SIDES = ("left", "top", "right", "bottom")
FROZEN = ("device", "switchlist", "segmentlist", "directlist")
ALL = ("split", "v1", "v2", "v3a", "v3b", "v3c", "pins3d", "h1", "h0", "stage1", "h1d", "v1p", "h1p",
       "s1in", "s1t", "h1e", "h3d", "h3d2")


def xbar_delays(n_inputs):
    """Crossbar pin/feedback delays (ps), scaled with crossbar width (Ryu's 60-input scale)."""
    k = (n_inputs - STOCK_XBAR_IN) / 10.0
    return XBAR_PIN_PS * (1 + 0.043 * k), XBAR_FB_PS * (1 + 0.023 * k)


def section(xml, tag):
    m = re.search(rf"<{tag}\b.*?</{tag}>", xml, re.S)
    return m.group(0) if m else ""


def element(xml, start_pattern, tag="pb_type"):
    """The full text of the first element matching start_pattern, nested tags included."""
    m = re.search(start_pattern, xml)
    if not m:
        sys.exit(f"ERROR: not found: {start_pattern}")
    depth, i = 0, m.start()
    tok = re.compile(rf"<{tag}\b[^>]*?(/?)>|</{tag}>")
    for t in tok.finditer(xml, m.start()):
        if t.group(0).startswith("</"):
            depth -= 1
        elif t.group(1) != "/":
            depth += 1
        if depth == 0:
            return xml[i:t.end()]
    sys.exit("ERROR: unbalanced " + tag)


def runs(low, high):
    """Split pins low..high-1 into four runs, one per side, longer runs first."""
    size, extra = divmod(high - low, 4)
    out = []
    for s in range(4):
        n = size + (s < extra)
        out.append((low, low + n - 1) if n else None)
        low += n
    return out


def pinlocations(in_reach, out_reach, express=0, mux_outputs=False):
    """Tile pin locations. Layer L holds inputs I<L>[0:39] and outputs O[10L:10L+9].
    Express outputs X: the first `express` belong to half 0 and sit on layer 1, the rest on 0."""
    lines = ['<pinlocations pattern="custom">']
    for layer in (0, 1):
        ins = runs(0, IN_HALF)
        outs = runs(layer * N_HALF, (layer + 1) * N_HALF)
        xs = runs((1 - layer) * express, (2 - layer) * express) if express else [None] * 4
        for s, side in enumerate(SIDES):
            ipins = [f"clb.I{layer}[{ins[s][0]}:{ins[s][1]}]"] if ins[s] else []
            opins = [f"clb.O[{outs[s][0]}:{outs[s][1]}]"] if outs[s] else []
            opins += [f"clb.X[{xs[s][0]}:{xs[s][1]}]"] if xs[s] else []
            if layer == 0 and s == 0:
                ipins = ["clb.clk"] + ipins
            # VPR allows one <loc> per side/pin_layer/layer_offset, so merge groups with the same reach.
            groups = [(ipins + opins, in_reach)] if in_reach == out_reach else [(ipins, in_reach), (opins, out_reach)]
            for pins, reach in groups:
                if pins:
                    r = ' layer_offset="1"' if reach else ""
                    lines.append(f'          <loc side="{side}" pin_layer="{layer}"{r}>{" ".join(pins)}</loc>')
    lines.append("        </pinlocations>")
    return "\n".join(lines)


def clb_tile(in_reach, out_reach, express=0):
    xports = f'\n        <output name="X" num_pins="{2 * express}" equivalent="none"/>' if express else ""
    return f'''<tile name="clb" layer_span="2" area="{2 * TILE_AREA_10}">
      <sub_tile name="clb">
        <equivalent_sites>
          <site pb_type="clb"/>
        </equivalent_sites>
        <input name="I0" num_pins="{IN_HALF}" equivalent="full"/>
        <input name="I1" num_pins="{IN_HALF}" equivalent="full"/>
        <output name="O" num_pins="{2 * N_HALF}" equivalent="none"/>{xports}
        <clock name="clk" num_pins="1"/>
        <fc in_type="frac" in_val="0.15" out_type="frac" out_val="0.10"/>
        {pinlocations(in_reach, out_reach, express)}
      </sub_tile>
    </tile>'''


def fle_block(template, num_pb, offsets=None):
    fle = element(template, r'<pb_type name="fle" num_pb="10">')
    attr = f' instance_layer_offsets="{offsets}"' if offsets else ""
    return fle.replace('<pb_type name="fle" num_pb="10">', f'<pb_type name="fle" num_pb="{num_pb}"{attr}>', 1)


def clb_split(template, xing):
    """Ryu's split CLB with local inputs (one crossbar per layer, full cross-layer feedback)."""
    n = 2 * N_HALF
    pin_ps, fb_ps = xbar_delays(IN_HALF + n)
    offsets = " ".join(["0"] * N_HALF + ["1"] * N_HALF)
    every = f"fle[{n - 1}:0].out"
    xbars = []
    for L in (0, 1):
        sinks = f"fle[{(L + 1) * N_HALF - 1}:{L * N_HALF}].in"
        xbars.append(f'''<complete name="crossbar{L}" input="clb.I{L} {every}" output="{sinks}" layer_crossing_delay="{xing}e-12">
          <delay_constant max="{pin_ps:.4g}e-12" in_port="clb.I{L}" out_port="{sinks}"/>
          <delay_constant max="{fb_ps:.4g}e-12" in_port="{every}" out_port="{sinks}"/>
        </complete>''')
    arith = 'name="cin"' in element(template, r'<pb_type name="fle" num_pb="10">')
    carry, cports = "", ""
    if arith:  # same chain as h3d: 10 bits per die, clb.cin -> die 0 FLEs -> (137 ps crossing) -> die 1 FLEs -> clb.cout
        h = N_HALF
        cports = '\n      <input name="cin" num_pins="1"/>\n      <output name="cout" num_pins="1"/>'
        links = [("carry_link0", f"fle[{h - 2}:0].cout", f"fle[{h - 1}:1].cin", ""),
                 ("carry_up", f"fle[{h - 1}:{h - 1}].cout", f"fle[{h}:{h}].cin", f' layer_crossing_delay="{xing}e-12"'),
                 ("carry_link1", f"fle[{n - 2}:{h}].cout", f"fle[{n - 1}:{h + 1}].cin", ""),
                 ("carry_in", "clb.cin", "fle[0:0].cin", ""),
                 ("carry_out", f"fle[{n - 1}:{n - 1}].cout", "clb.cout", "")]
        carry = "".join(f'''
        <direct name="{nm}" input="{i}" output="{o}"{x}>
          <pack_pattern name="chain" in_port="{i}" out_port="{o}"/>
        </direct>''' for nm, i, o, x in links)
    return f'''<pb_type name="clb">
      <input name="I0" num_pins="{IN_HALF}" equivalent="full"/>
      <input name="I1" num_pins="{IN_HALF}" equivalent="full"/>
      <output name="O" num_pins="{n}" equivalent="none"/>{cports}
      <clock name="clk" num_pins="1"/>
      <!-- clb3d split: Ryu Tran's split CLB (20 FLEs, 10 per layer, local inputs) -->
      {fle_block(template, n, offsets)}
      <interconnect>
        {xbars[0]}
        {xbars[1]}
        <complete name="clks" input="clb.clk" output="fle[{n - 1}:0].clk">
        </complete>
        <direct name="clbouts1" input="{every}" output="clb.O"/>{carry}
      </interconnect>
    </pb_type>'''


def clb_halves(template, xing, bundle, bundle_mux_ps, out_mode, express, pin_bundle_ps=0):
    """Two child 'half' pb_types (one per layer), each with its own crossbar, joined by a bundle."""
    n = N_HALF
    pin_ps, fb_ps = xbar_delays(IN_HALF + n + bundle)
    f = f"fle[{n - 1}:0]"
    if bundle:
        b_ports = (f'\n        <input name="BI" num_pins="{bundle}"/>', f'\n        <output name="BO" num_pins="{bundle}"/>')
        b_in = " half.BI"
        b_delay = f'\n            <delay_constant max="{fb_ps:.4g}e-12" in_port="half.BI" out_port="{f}.in"/>'
        if pin_bundle_ps:   # v1p: the bundle mux also sees this half's input pins
            mux_ps = pin_bundle_ps
            b_sel = (f'\n          <complete name="bundle_sel" input="{f}.out half.I" output="half.BO">'
                     f'\n            <delay_constant max="{mux_ps}e-12" in_port="{f}.out" out_port="half.BO"/>'
                     f'\n            <delay_constant max="{mux_ps}e-12" in_port="half.I" out_port="half.BO"/>'
                     '\n          </complete>')
        else:
            b_sel = (f'\n          <complete name="bundle_sel" input="{f}.out" output="half.BO">'
                     f'\n            <delay_constant max="{bundle_mux_ps}e-12" in_port="{f}.out" out_port="half.BO"/>'
                     '\n          </complete>')
    else:  # no bundle: two independent halves sharing one site (control case)
        b_ports, b_in, b_delay, b_sel = ("", ""), "", "", ""
    arith = 'name="cin"' in element(template, r'<pb_type name="fle" num_pb="10">')
    c_ports = c_ic = ""
    if arith:  # carry chain (add_arith.py template): 10 bits per half, continued across the dies
        c_ports = ('\n        <input name="cin" num_pins="1"/>', '\n        <output name="cout" num_pins="1"/>')
        c_ic = f'''
          <direct name="carry_link" input="fle[{n - 2}:0].cout" output="fle[{n - 1}:1].cin">
            <pack_pattern name="chain" in_port="fle[{n - 2}:0].cout" out_port="fle[{n - 1}:1].cin"/>
          </direct>
          <direct name="carry_in" input="half.cin" output="fle[0:0].cin">
            <pack_pattern name="chain" in_port="half.cin" out_port="fle[0:0].cin"/>
          </direct>
          <direct name="carry_out" input="fle[{n - 1}:{n - 1}].cout" output="half.cout">
            <pack_pattern name="chain" in_port="fle[{n - 1}:{n - 1}].cout" out_port="half.cout"/>
          </direct>'''
    else:
        c_ports = ("", "")
    half = f'''<pb_type name="half" num_pb="2" instance_layer_offsets="0 1">
        <input name="I" num_pins="{IN_HALF}"/>{b_ports[0]}{c_ports[0]}
        <output name="O" num_pins="{n}"/>{b_ports[1]}{c_ports[1]}
        <clock name="clk" num_pins="1"/>
        {fle_block(template, n)}
        <interconnect>
          <complete name="crossbar" input="half.I{b_in} {f}.out" output="{f}.in">
            <delay_constant max="{pin_ps:.4g}e-12" in_port="half.I" out_port="{f}.in"/>{b_delay}
            <delay_constant max="{fb_ps:.4g}e-12" in_port="{f}.out" out_port="{f}.in"/>
          </complete>{b_sel}
          <complete name="clks" input="half.clk" output="{f}.clk">
          </complete>
          <direct name="outs" input="{f}.out" output="half.O"/>{c_ic}
        </interconnect>
      </pb_type>'''
    x = f"{xing}e-12"
    # Inputs enter each half through a zero-delay full crossbar, not a direct. The pins are
    # logically equivalent anyway; a direct breaks VPR's post-route pin fix-up, which needs a
    # swapped root pin to still reach the old sink (it asserts on direct -> crossbar chains).
    ic = ['<complete name="in0" input="clb.I0" output="half[0].I">\n        </complete>',
          '<complete name="in1" input="clb.I1" output="half[1].I">\n        </complete>',
          f'<direct name="bundle_up" input="half[0].BO" output="half[1].BI" layer_crossing_delay="{x}"/>',
          f'<direct name="bundle_down" input="half[1].BO" output="half[0].BI" layer_crossing_delay="{x}"/>',
          '<complete name="clks" input="clb.clk" output="half[1:0].clk">\n        </complete>']
    if bundle == 0:
        ic = [l for l in ic if "bundle" not in l]
    if arith:  # the chain enters half 0 (die 0) from clb.cin and leaves half 1 (die 1) at clb.cout
        ic.append('''<direct name="carry_in" input="clb.cin" output="half[0].cin">
          <pack_pattern name="chain" in_port="clb.cin" out_port="half[0].cin"/>
        </direct>''')
        ic.append('''<direct name="carry_out" input="half[1].cout" output="clb.cout">
          <pack_pattern name="chain" in_port="half[1].cout" out_port="clb.cout"/>
        </direct>''')
    if arith:  # the chain climbs from half 0 (die 0) into half 1 (die 1): one die crossing
        ic.append(f'''<direct name="carry_up" input="half[0].cout" output="half[1].cin" layer_crossing_delay="{x}">
          <pack_pattern name="chain" in_port="half[0].cout" out_port="half[1].cin"/>
        </direct>''')
    if out_mode == "mux":
        for k in range(n):
            ic.append(f'<mux name="om0_{k}" input="half[0].O[{k}] half[1].O[{k}]" output="clb.O[{k}]" layer_crossing_delay="{x}"/>')
            ic.append(f'<mux name="om1_{k}" input="half[1].O[{k}] half[0].O[{k}]" output="clb.O[{n + k}]" layer_crossing_delay="{x}"/>')
    else:
        ic.append(f'<direct name="outs0" input="half[0].O" output="clb.O[{n - 1}:0]"/>')
        ic.append(f'<direct name="outs1" input="half[1].O" output="clb.O[{2 * n - 1}:{n}]"/>')
    xport = ""
    if express:
        xport = f'\n      <output name="X" num_pins="{2 * express}" equivalent="none"/>'
        # X[0:e-1] sit on layer 1 and carry half 0's FLEs; X[e:2e-1] sit on layer 0 for half 1.
        ic.append(f'<complete name="express0" input="half[0].O" output="clb.X[{express - 1}:0]" layer_crossing_delay="{x}"/>')
        ic.append(f'<complete name="express1" input="half[1].O" output="clb.X[{2 * express - 1}:{express}]" layer_crossing_delay="{x}"/>')
    body = "\n        ".join(ic)
    cports = '\n      <input name="cin" num_pins="1"/>\n      <output name="cout" num_pins="1"/>' if arith else ""
    return f'''<pb_type name="clb">
      <input name="I0" num_pins="{IN_HALF}" equivalent="full"/>
      <input name="I1" num_pins="{IN_HALF}" equivalent="full"/>
      <output name="O" num_pins="{2 * n}" equivalent="none"/>{xport}{cports}
      <clock name="clk" num_pins="1"/>
      <!-- clb3d: split crossbar per layer + {bundle}-wire feedback bundle each way, outputs={out_mode}, express={express} -->
      {half}
      <interconnect>
        {body}
      </interconnect>
    </pb_type>'''


def split_layout(xml):
    """Layer 1 keeps the template's IO ring and hard-block columns; the CLB cells there are
    the upper half of the layer-0 CLBs (layer_span=2), so layer 1's fill becomes EMPTY."""
    l1 = re.search(r'<layer die="1">.*?</layer>', xml, re.S).group(0)
    new, n = re.subn(r'<fill type="clb" priority="10"/>', '<fill type="EMPTY" priority="10"/>', l1)
    if n != 1:
        sys.exit("ERROR: layer 1 fill not found")
    return xml.replace(l1, new)


LAYER = '<layer die="{d}">\n        <perimeter type="io" priority="100"/>\n        <corners type="EMPTY" priority="101"/>\n        <fill type="{fill}" priority="10"/>\n{cols}      </layer>'


def cols(*specs):
    return "".join(f'        <col type="{t}" startx="{x}" starty="1" repeatx="{r}" priority="20"/>\n' for t, x, r in specs)


def set_layers(xml, l0, l1):
    new, n = re.subn(r'<layer die="0">.*</layer>', l0 + "\n      " + l1, xml, count=1, flags=re.S)
    if n != 1:
        sys.exit("ERROR: layout layers not found")
    return new


def hard_pins_both_layers(xml, tiles=("spram", "complex_dsp")):
    for t in tiles:
        tile = element(xml, rf'<tile name="{t}"', "tile")
        new, n = re.subn(r'<loc side="(\w+)">', r'<loc side="\1" layer_offset="1">', tile)
        if not n:
            sys.exit(f"ERROR: no <loc> in {t}")
        xml = xml.replace(tile, new)
    return xml


def add_clb2d(xml, template):
    """Stock 10-FLE CLB as tile/pb_type "clb2d" (one layer, every pin reaches both layers)."""
    tile = element(template, r'<tile name="clb"', "tile")
    tile = re.sub(r'\bclb\b', "clb2d", tile)
    tile = re.sub(r'<loc side="(\w+)">', r'<loc side="\1" layer_offset="1">', tile)
    pb = element(template, r'<pb_type name="clb">')
    pb = pb.replace('<pb_type name="clb">', '<pb_type name="clb2d">', 1)
    pb = re.sub(r'\bclb\.', "clb2d.", pb)
    xml = xml.replace("</tiles>", "  " + tile + "\n  </tiles>", 1)
    return xml.replace("</complexblocklist>", "  " + pb + "\n  </complexblocklist>", 1)


FF_TIMING = '<T_setup value="80.2421e-12" port="{p}.D" clock="clk"/>\n<T_clock_to_Q max="150.7579e-12" port="{p}.Q" clock="clk"/>'


def reg_bits(name, n):
    """n optional registers (latch + bypass mux), as in the layered DSP."""
    return f'''<pb_type name="{name}" num_pb="{n}">
  <input name="in" num_pins="1"/><output name="out" num_pins="1"/><clock name="clk" num_pins="1"/>
  <pb_type name="{name}_reg" blif_model=".latch" num_pb="1" class="flipflop">
    <input name="D" num_pins="1" port_class="D"/><output name="Q" num_pins="1" port_class="Q"/>
    <clock name="clk" num_pins="1" port_class="clock"/>
    {FF_TIMING.format(p=name + "_reg")}
  </pb_type>
  <interconnect>
    <direct name="in2reg" input="{name}.in" output="{name}_reg.D"/>
    <mux name="bypass" input="{name}.in {name}_reg.Q" output="{name}.out"/>
    <direct name="clk2reg" input="{name}.clk" output="{name}_reg.clk"/>
  </interconnect>
</pb_type>'''


def ldsp_mode(mode, model, prim, a, b, n, xing):
    """One multiplier mode of the layered DSP: n x (l0: a+b input regs + multiplier on layer 0,
    l1: a+b output regs on layer 1). Multiplier model and delay are the template's."""
    y = a + b
    l0, l1 = f"{mode}_l0", f"{mode}_l1"
    off0, off1 = " ".join(["0"] * n), " ".join(["1"] * n)
    ic = []
    lo = 0
    for i in range(n):
        ic.append(f'<direct name="ia{i}" input="complex_dsp.I[{lo + a - 1}:{lo}]" output="{l0}[{i}].a"/>')
        ic.append(f'<direct name="ib{i}" input="complex_dsp.I[{lo + y - 1}:{lo + a}]" output="{l0}[{i}].b"/>')
        ic.append(f'<direct name="x{i}" input="{l0}[{i}].y" output="{l1}[{i}].in" layer_crossing_delay="{xing}e-12"/>')
        ic.append(f'<direct name="o{i}" input="{l1}[{i}].out" output="complex_dsp.result[{i * y + y - 1}:{i * y}]"/>')
        lo += y
    ic.append(f'<complete name="clks" input="complex_dsp.clk" output="{l0}.clk {l1}.clk"/>')
    return f'''<mode name="{mode}">
  <pb_type name="{l0}" num_pb="{n}" instance_layer_offsets="{off0}">
    <input name="a" num_pins="{a}"/><input name="b" num_pins="{b}"/><output name="y" num_pins="{y}"/><clock name="clk" num_pins="1"/>
    {reg_bits(mode + "_a", a)}
    {reg_bits(mode + "_b", b)}
    <pb_type name="{prim}" blif_model=".subckt {model}" num_pb="1">
      <input name="A" num_pins="{a}"/><input name="B" num_pins="{b}"/><output name="Y" num_pins="{y}"/>
      <delay_constant max="2.7654e-9" in_port="{prim}.A" out_port="{prim}.Y"/>
      <delay_constant max="2.7654e-9" in_port="{prim}.B" out_port="{prim}.Y"/>
    </pb_type>
    <interconnect>
      <direct name="a2bit" input="{l0}.a" output="{mode}_a[{a - 1}:0].in"/>
      <direct name="b2bit" input="{l0}.b" output="{mode}_b[{b - 1}:0].in"/>
      <direct name="bit2a" input="{mode}_a[{a - 1}:0].out" output="{prim}.A"/>
      <direct name="bit2b" input="{mode}_b[{b - 1}:0].out" output="{prim}.B"/>
      <direct name="y2out" input="{prim}.Y" output="{l0}.y"/>
      <complete name="clk0" input="{l0}.clk" output="{mode}_a[{a - 1}:0].clk {mode}_b[{b - 1}:0].clk"/>
    </interconnect>
  </pb_type>
  <pb_type name="{l1}" num_pb="{n}" instance_layer_offsets="{off1}">
    <input name="in" num_pins="{y}"/><output name="out" num_pins="{y}"/><clock name="clk" num_pins="1"/>
    {reg_bits(mode + "_y", y)}
    <interconnect>
      <direct name="in2bit" input="{l1}.in" output="{mode}_y[{y - 1}:0].in"/>
      <direct name="bit2out" input="{mode}_y[{y - 1}:0].out" output="{l1}.out"/>
      <complete name="clk1" input="{l1}.clk" output="{mode}_y[{y - 1}:0].clk"/>
    </interconnect>
  </pb_type>
  <interconnect>
    {chr(10).join(ic)}
  </interconnect>
</mode>'''


def layered_dsp(xml, xing):
    """Replace the template's complex_dsp tile and pb_type with the 2-layer layered DSP."""
    tile = element(xml, r'<tile name="complex_dsp"', "tile")
    new_tile = f'''<tile name="complex_dsp" layer_span="2" height="1" width="1" area="253779">
      <sub_tile name="complex_dsp">
        <equivalent_sites>
          <site pb_type="complex_dsp" pin_mapping="direct"/>
        </equivalent_sites>
        <input name="I" num_pins="74"/>
        <output name="result" num_pins="74"/>
        <clock name="clk" num_pins="1"/>
        <fc in_type="frac" in_val="0.15" out_type="frac" out_val="0.10">
          <fc_override fc_type="frac" fc_val="0" port_name="clk"/>
        </fc>
        <pinlocations pattern="custom">
          <loc side="left" pin_layer="0">complex_dsp.clk complex_dsp.I[0:36]</loc>
          <loc side="right" pin_layer="0">complex_dsp.I[37:73]</loc>
          <loc side="left" pin_layer="1" layer_offset="1">complex_dsp.result[73:37]</loc>
          <loc side="right" pin_layer="1" layer_offset="1">complex_dsp.result[36:0]</loc>
        </pinlocations>
      </sub_tile>
    </tile>'''
    pb = element(xml, r'<pb_type name="complex_dsp">')
    phys = re.search(r'<mode name="physical".*?</mode>', pb, re.S).group(0)
    new_pb = f'''<pb_type name="complex_dsp">
      <input name="I" num_pins="74"/>
      <output name="result" num_pins="74"/>
      <clock name="clk" num_pins="1"/>
      {phys}
      {ldsp_mode("one_mult_27x27", "one_mult_27x27", "mult_27x27", 27, 27, 1, xing)}
      {ldsp_mode("two_mult_18x19", "two_mult_18x19", "mult_18x19", 18, 19, 2, xing)}
    </pb_type>'''
    return xml.replace(tile, new_tile).replace(pb, new_pb)


def spram_2die(xml):
    """Memory tile spanning both layers: address/data-in pins on layer 0, data-out on layer 1,
    every pin reaching both layers. The primitive is unchanged (die 0 = periphery, die 1 = array)."""
    tile = element(xml, r'<tile name="spram"', "tile")
    new = tile.replace('<tile name="spram" height="1" width="1"', '<tile name="spram" layer_span="2" height="1" width="1"', 1)
    locs = re.findall(r'<loc side="(\w+)">(.*?)</loc>', tile, re.S)
    out = []
    for side, pins in locs:
        p = pins.split()
        a = " ".join(x for x in p if not x.startswith("spram.dout"))
        b = " ".join(x for x in p if x.startswith("spram.dout"))
        out.append(f'<loc side="{side}" pin_layer="0" layer_offset="1">{a}</loc>')
        out.append(f'<loc side="{side}" pin_layer="1" layer_offset="1">{b}</loc>')
    new = re.sub(r'<pinlocations pattern="custom">.*?</pinlocations>',
                 '<pinlocations pattern="custom">\n          ' + "\n          ".join(out) + '\n        </pinlocations>', new, flags=re.S)
    return xml.replace(tile, new)


HB_COLS = (2, 8, 6, 8)   # h3d hard-block columns: DSP startx, repeatx, memory startx, repeatx (--hb-cols)


def hetero(xml, template, name, xing=0):
    if name in ("h3d", "h3d2"):   # every tile spans both layers: v1p CLB, layered DSP, 2-die memory; no clb2d
        xml = spram_2die(layered_dsp(xml, xing))
        ds, dr, ms, mr = HB_COLS
        l0 = LAYER.format(d=0, fill="clb", cols=cols(("complex_dsp", ds, dr), ("spram", ms, mr)))
        l1 = LAYER.format(d=1, fill="EMPTY", cols="")
        return set_layers(xml, l0, l1)
    if name == "h1d":
        xml = hard_pins_both_layers(add_clb2d(layered_dsp(xml, xing), template), ("spram",))
        l0 = LAYER.format(d=0, fill="clb", cols=cols(("complex_dsp", 2, 4), ("clb2d", 4, 4)))
        l1 = LAYER.format(d=1, fill="EMPTY", cols=cols(("spram", 4, 4)))
        return set_layers(xml, l0, l1)
    xml = hard_pins_both_layers(add_clb2d(xml, template))
    if name == "h1e":   # pairing without a second CLB type: nothing under the hard blocks
        l0 = LAYER.format(d=0, fill="clb", cols=cols(("EMPTY", 2, 4), ("EMPTY", 4, 4)))
        l1 = LAYER.format(d=1, fill="EMPTY", cols=cols(("complex_dsp", 2, 4), ("spram", 4, 4)))
    elif name == "h1":
        l0 = LAYER.format(d=0, fill="clb", cols=cols(("clb2d", 2, 4), ("clb2d", 4, 4)))
        l1 = LAYER.format(d=1, fill="EMPTY", cols=cols(("complex_dsp", 2, 4), ("spram", 4, 4)))
    else:  # h0
        l0 = LAYER.format(d=0, fill="clb", cols=cols(("complex_dsp", 2, 8), ("spram", 4, 8), ("clb2d", 6, 8), ("clb2d", 8, 8)))
        l1 = LAYER.format(d=1, fill="EMPTY", cols=cols(("complex_dsp", 6, 8), ("spram", 8, 8), ("clb2d", 2, 8), ("clb2d", 4, 8)))
    return set_layers(xml, l0, l1)


def stage1(template, all_pins=False, two_types=False):
    xml = template
    tile = element(xml, r'<tile name="clb"', "tile")
    if all_pins:   # s1in: every CLB pin reaches both layers (pins3d's tile), not just the outputs
        new_tile, n = re.subn(r'<loc side="(\w+)">', r'<loc side="\1" layer_offset="1">', tile)
        if n != 4:
            sys.exit("ERROR: s1in: expected 4 clb <loc> lines")
        xml = xml.replace(tile, new_tile)
        tile = new_tile
    locs = re.findall(r'<loc side="(\w+)">(.*?)</loc>', tile)
    new_locs = []
    for side, pins in locs:
        outs = " ".join(p for p in pins.split() if p.startswith("clb.O"))
        rest = " ".join(p for p in pins.split() if not p.startswith("clb.O"))
        new_locs.append(f'<loc side="{side}">{rest}</loc>\n          <loc side="{side}" layer_offset="1">{outs}</loc>')
    new_tile = tile
    for (side, pins), new in zip(locs, new_locs):
        new_tile = new_tile.replace(f'<loc side="{side}">{pins}</loc>', new, 1)
    xml = xml.replace(tile, new_tile)
    io = element(xml, r'<tile name="io"', "tile")
    new_io, n = re.subn(r'<loc side="(\w+)">io\.outpad io\.inpad</loc>',
                        r'<loc side="\1">io.outpad</loc>\n          <loc side="\1" layer_offset="1">io.inpad</loc>', io)
    if n != 4:
        sys.exit("ERROR: stage1: expected 4 io <loc> lines")
    xml = hard_pins_both_layers(xml.replace(io, new_io))
    if two_types:  # s1t: the die-0 even columns (under the hard blocks) become clb2d
        xml = add_clb2d(xml, template)
        l0 = LAYER.format(d=0, fill="clb", cols=cols(("clb2d", 2, 4), ("clb2d", 4, 4)))
        l1 = LAYER.format(d=1, fill="clb", cols=cols(("complex_dsp", 2, 4), ("spram", 4, 4)))
        return set_layers(xml, l0, l1)
    l0 = LAYER.format(d=0, fill="clb", cols="")
    l1 = LAYER.format(d=1, fill="clb", cols=cols(("complex_dsp", 2, 4), ("spram", 4, 4)))
    return set_layers(xml, l0, l1)


def build(template, name, a):
    xml = template
    if name in ("stage1", "s1in", "s1t"):
        xml = stage1(template, all_pins=name != "stage1", two_types=name == "s1t")
        for tag in FROZEN:
            if section(xml, tag) != section(template, tag):
                sys.exit(f"ERROR: {name}: <{tag}> changed (golden rule)")
        return xml
    if name == "pins3d":
        tile = element(xml, r'<tile name="clb"', "tile")
        new_tile, n = re.subn(r'<loc side="(\w+)">', r'<loc side="\1" layer_offset="1">', tile)
        if n != 4:
            sys.exit("ERROR: pins3d: expected 4 clb <loc> lines")
        xml = xml.replace(tile, new_tile)
        for tag in FROZEN:
            if section(xml, tag) != section(template, tag):
                sys.exit(f"ERROR: {name}: <{tag}> changed (golden rule)")
        return xml
    tile = element(xml, r'<tile name="clb"', "tile")
    pb = element(xml, r'<pb_type name="clb">')
    if name == "split":
        new_tile, new_pb = clb_tile(True, True), clb_split(template, a.xing_ps)
        if 'name="cin"' in new_pb.split('<pb_type name="fle"')[0]:   # arith: carry pins on the tile, as for h3d
            new_tile = new_tile.replace('<clock name="clk" num_pins="1"/>\n        <fc',
                                        '<input name="cin" num_pins="1"/>\n        <output name="cout" num_pins="1"/>\n'
                                        '        <clock name="clk" num_pins="1"/>\n        <fc', 1)
            new_tile = re.sub(r'(<loc side="bottom" pin_layer="0"[^>]*>[^<]*clb\.I0[^<]*)</loc>', r'\1 clb.cin</loc>', new_tile, count=1)
            new_tile = re.sub(r'(<loc side="top" pin_layer="1"[^>]*>[^<]*clb\.O[^<]*)</loc>', r'\1 clb.cout</loc>', new_tile, count=1)
            assert "clb.cin" in new_tile and "clb.cout" in new_tile, "carry pins not placed"
    else:
        in_reach = name in ("v1", "h1", "h0", "h1d", "v1p", "h1p", "h1e", "h3d")   # h3d2: inputs own die only
        out_reach = name in ("v1", "v2", "h1", "h0", "h1d", "v1p", "h1p", "h1e", "h3d", "h3d2")
        out_mode = "mux" if name == "v3b" else "direct"
        express = a.express if name == "v3c" else 0
        new_tile = clb_tile(in_reach, out_reach, express)
        new_pb = clb_halves(template, a.xing_ps, a.bundle, a.bundle_mux_ps, out_mode, express,
                            a.pin_bundle_mux_ps if name in ("v1p", "h1p", "h1e", "h3d", "h3d2") else 0)
        if 'name="cin"' in new_pb.split("<pb_type name=\"half\"")[0]:   # arith: carry pins on the tile
            new_tile = new_tile.replace('<clock name="clk" num_pins="1"/>\n        <fc',
                                        '<input name="cin" num_pins="1"/>\n        <output name="cout" num_pins="1"/>\n'
                                        '        <clock name="clk" num_pins="1"/>\n        <fc', 1)
            # cin joins the die-0 bottom input group, cout the die-1 top group (one <loc> per side/layer/reach)
            new_tile = re.sub(r'(<loc side="bottom" pin_layer="0"[^>]*>[^<]*clb\.I0[^<]*)</loc>', r'\1 clb.cin</loc>', new_tile, count=1)
            new_tile = re.sub(r'(<loc side="top" pin_layer="1"[^>]*>[^<]*clb\.O[^<]*)</loc>', r'\1 clb.cout</loc>', new_tile, count=1)
            assert "clb.cin" in new_tile and "clb.cout" in new_tile, "carry pins not placed"
    xml = xml.replace(tile, new_tile).replace(pb, new_pb)
    kind = "h1" if name == "h1p" else name
    xml = hetero(xml, template, kind, a.xing_ps) if kind in ("h1", "h0", "h1d", "h1e", "h3d", "h3d2") else split_layout(xml)
    for tag in FROZEN:
        if section(xml, tag) != section(template, tag):
            sys.exit(f"ERROR: {name}: <{tag}> changed (golden rule)")
    return xml


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("template", type=Path)
    p.add_argument("out_dir", type=Path)
    p.add_argument("--xing-ps", type=float, default=549.0)
    p.add_argument("--bundle", type=int, default=4)
    p.add_argument("--express", type=int, default=2)
    p.add_argument("--bundle-mux-ps", type=float, default=30.0)
    p.add_argument("--pin-bundle-mux-ps", type=float, default=50.0)
    p.add_argument("--only", default=",".join(ALL))
    p.add_argument("--suffix", default="", help="added to file names, e.g. _x339")
    p.add_argument("--n-half", type=int, default=10, help="FLEs per die in the 3D CLB (split CLBs)")
    p.add_argument("--in-half", type=int, default=40, help="CLB input pins per die")
    p.add_argument("--hb-cols", default="2,8,6,8", help="h3d: DSP startx,repeatx,memory startx,repeatx")
    a = p.parse_args()
    global HB_COLS, N_HALF, IN_HALF
    HB_COLS = tuple(int(v) for v in a.hb_cols.split(","))
    N_HALF, IN_HALF = a.n_half, a.in_half
    template = a.template.read_text()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    for name in a.only.split(","):
        if name not in ALL:
            sys.exit(f"unknown arch {name}")
        out = a.out_dir / f"clb3d_{name}{a.suffix}.xml"
        out.write_text(build(template, name, a))
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
