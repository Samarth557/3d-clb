# clb3d results log

This is a running log of every result that matters for the final report: what we tried, the numbers, what we decided and why. It covers everything since we ported Ryu Tran's split CLB onto LaZagna (2026-12-03). New rows go in as the final queue and Round 4 finish.

Scripts live in repo `Samarth557/3d-clb`, branch `clb3d`, `prototype/clb3d/`, with copies in this folder.

## Setup (the same for every run unless a row says otherwise)

- **Fabric:** LaZagna's stock 3D SB template (`arch_files/templates/dsp_bram/vtr_arch_dsp_bram.xml`), two dies, 3D switch-block connectivity 66% (`subset`, `repeated_interval`).
- **Golden rule:** only `<layout>`, `<models>`, `<tiles>` and `<complexblocklist>` change. `make_clb3d_archs.py` checks that `<device>`, `<switchlist>`, `<segmentlist>` and `<directlist>` stay byte-identical. The one exception is the `_ci` sensitivity check (see Caveats), which S approved.
- **VPR:** Ryu's split-3d-clb VPR patch on VTR 5abd3acaa, linked into OpenFPGA 9f473f97. The flow is VPR only: OpenFPGA stops right after VPR. The build is in `~/LaZagna_split` on the VM. It uses the delta place-delay model for multi-die, so its numbers don't match our older Stage 1/2 tables.
- **Benchmarks:** ITD_quick (11 designs) plus VTR bgm, stereovision2 and mkDelayWorker32B, 14 designs in all. LU8PEEng fails before VPR starts, so it is excluded.
- **Grid and width:** 100×100×2 grid (about 5% utilization), channel width 300.
- **Crossing delay ("xing"), the die crossing inside a block:**
  - Main value 137 ps. That equals LaZagna's own inter-layer increment (323 vs 186 ps for an L4 wire) and keeps Ryu's ratio of crossing to routing hop.
  - Pessimistic value 549 ps, Ryu's laid-out number. His routing is about 3× slower than ours, which is why 137 ps is the main value.
- **Metrics:**
  - Critical path (CP) and total wirelength (WL), from VPR.
  - Geomean against stock sb66 at the same channel width and grid, over the designs both configs routed (`clb3d_report.py --geomean`).
  - CP breakdown from the detailed timing report (`clb3d_cpbreak.py`).

## Block variants

| name | what it is | status |
|---|---|---|
| sb66 | stock CLB (10 FLEs) on the 3D SB template | baseline |
| pins3d | stock CLB, every pin also reaches the other die (tiles only) | control for the "pins on both dies" effect |
| split | Ryu's split CLB: 20 FLEs, 10 per die; each die's crossbar takes its own 40 pins and all 20 FLE outputs; feedback from the other die pays xing | his design, now the baseline |
| V1 | 2 child "half" pb_types (one per die), each with its own crossbar over its own 40 pins, its own 10 FLE outputs and a B-wire bundle from the other half (default B=4, 30 ps select mux); all pins reach both dies | main split design |
| V1 b0 | V1 with no bundle | control |
| V2 | V1 with input pins on their own die only | dropped |
| V3a | V2 with output pins on their own die only too | dropped |
| V3b / V3c | V3a + a 2:1 output mux across dies / express outputs to the other die | held, then dropped |
| v1p | V1 whose bundle can also carry a raw input pin (bundle mux over 10 FLE outputs + 40 pins, 50 ps assumed) | fix for the V1 detour (see below) |
| h1 | V1 everywhere, all DSP + memory on die 1 at 2× column density, a plain 10-FLE CLB (clb2d, pins reach both dies) under each hard block; hard-block pins reach both dies; LUT and hard-block counts equal stock; packed with `--balance_block_type_utilization on` | Round 4 |
| h0 | control for h1: hard blocks split over both dies, each over or under a clb2d | Round 4 |
| h1d | h1 with the layered DSP (see below) | Round 4 |
| h1p | h1 with the v1p CLB | **final pick, pending Round 4** |
| stage1 | our Stage 1 hetero arch (stock CLB with outputs and IO inpads reaching both dies; die 0 logic only; die 1 logic + all DSP/memory at 2×), rerun on this VPR | Round 4 baseline |

## Results so far

### 1. First port, spmv, CW300, 1 seed, xing 549 ps (2026-12-03)

| config | CP (ns) | WL |
|---|---|---|
| sb66 | 6.84 | 117,911 |
| split | 7.69 | 113,235 |
| V1 | 6.82 | 114,405 |
| V2 | 6.51 | 128,658 |
| V3a | 8.05 | 148,320 |

- split pays 2 in-CLB and 4 routing die crossings on its critical path.
- V1 needs far fewer paid in-CLB crossings than split: 886 against 2,637.
- **V3a shows the output side needs to reach both dies.** Without it, CP is +24% against V2 and WL +26%.
- **V2 is fast on spmv, but its WL is +9%.** Over 3 seeds it was noisy (below), so it was dropped.

### 2. Stress test part 1, spmv, CW300

- **Bundle width, 1 seed, xing 549 ps (V1 CP):**

  | width | 2 | 4 | 6 | 10 |
  |---|---|---|---|---|
  | V1 CP (ns) | 6.68 | 6.82 | 6.84 | 6.84 |
  | sat% | 29 | 14 | 6 | 0 |

  - CLB count is 406–407 at every width.
  - V1 b0 gave 6.30 ns, but V2 b0 gave 6.77. The spread is noise.
  - Decision: keep 4.
- **3 seeds, mean CP (ns):**

  | | sb66 | split | V1 b4 | V1 b0 | V2 |
  |---|---|---|---|---|---|
  | xing 549 ps | 6.66 (±2.5%) | 7.50 | 6.80 | 6.52 | 6.53 |
  | xing 137 ps | — | 6.65 | 6.46 | 6.52 | 6.77 |

  - At 549 ps V2's WL is +7%. V1 b0 is the same at both delays because it has no crossings, which serves as a sanity check.
  - At 137 ps V1 b4 is −3.0% CP and −5% WL against sb66, but that is within noise.

### 3. Congestion, spmv, 3 seeds, xing 137 ps

- **Every config routes** at CW100 on the 100×100 grid and at CW150 on 50×50.
- **CP at CW100 is 6.57–6.68 ns,** which is noise.
- **Wirelength:** the configs with cross-die pins are −7 to −10%.

### 4. 14-design geomean, CW300, xing 137 ps, 1 seed (2026-12-04)

| config vs sb66 | CP | WL |
|---|---|---|
| split | +0.2% | −10.2% |
| V1 b4 | −0.1% | −9.8% |
| V1 b0 | +3.1% | −7.6% |
| pins3d | +1.8% | −8.8% |

- **Finding:** CP ties stock. WL drops by about 10%, but the pins3d control already gets most of that drop. So the WL gain comes from pins reaching both dies, not from splitting the CLB.
- An earlier 3-design result (dense VTR designs, CP −5 to −6%) did not hold up across all 14. It was single-seed noise.

### 5. Die-aware packing bound (2026-12-04)

- **Method:** count the in-CLB crossings on each critical path and multiply by the crossing cost.
- **Result at 137 ps per crossing:** the most CP that perfect die-aware packing could save is 1.4% geomean for split (5.2% at best, attention_layer) and 0.6% for V1. Both are below seed noise, so we decided not to work on VPR's packer.
- **Correction (later finding):** for V1 an in-CLB crossing really costs about 0.6 ns, not 137 ps (see "V1 detour" below). So V1's bound was too small. The v1p fix addresses the cause directly instead.

### 6. Critical-path breakdown (`clb3d_cpbreak.py`, 14 designs, CW300, xing 137 ps, 1 seed)

Mean % of CP:

| | routing | die changes in routing | CLB internal | in-CLB crossing | LUT | DSP | die changes per path |
|---|---|---|---|---|---|---|---|
| sb66 | 55 | 0.6 | 11 | 0 | 25 | 7 | 0.9 |
| pins3d | 52 | 2.5 | 12 | 0 | 27 | 7 | 0.9 |
| split | 51 | 14 | 11 | 2.5 | 27 | 7 | 5.0 |
| V1 | 50 | 13 | 12 | 1.2 | 28 | 7 | 4.8 |

- **Routing is about half of CP, and it is the only part 3D can shorten.** LUTs (25–30%) and CLB internals (about 12%) are logic depth and don't change.
- **V1 and split swap flat hops for die hops,** about 5 die changes per path against 1 for stock. Total routing time stays the same, so CP ties.
- **The DSP is on the critical path in only 4 of 14 designs:** bwave, robot_rl, stereovision2 and tpu, at about 25% of CP each. Memory never is. So DSP-over-logic can only help those 4, which fits Stage 1's −2.1% average.
- **At about 5% utilization paths are already short.** That is why the final candidates also run on a 50×50 grid.

## Dead ends and fixes

- **V2 and V3a (input/output pins on their own die only):**
  - Outputs that only reach their own die cost a lot (V3a +24% CP).
  - Inputs on their own die only (V2) gained nothing reliable over 3 seeds and cost about 7–9% WL.
- **V3b/V3c (choosing which die an output leaves from):**
  - VPR's packer picks the output pin without timing or knowing which die the sink is on, and the router can't swap outputs that aren't equivalent.
  - In a toy test V3b put far-leg crossings on the critical path and V3c's express outputs went almost unused.
  - Held by S (option 3), then dropped because its gain is the same kind as die-aware packing, which was bounded at under 1.5%.
- **Bundle width:** 2/4/6/10 are all within noise. We keep 4.
- **VPR crash:** VPR's post-route pin fix-up asserts when a swappable root input pin feeds direct → crossbar. Fixed with a zero-delay `complete` from clb.I0 to half[0].I.
- **Layered DSP (h1d), from the other person's 2-die DSP:**
  - Their layout: die 0 has optional input registers + the multiplier, die 1 has optional output registers, with a 1 ns placeholder crossing.
  - Our port uses our template's multiplier models and delays, `instance_layer_offsets` instead of their parser patch, and a 137 ps crossing.
  - **The registers are never used in our flow.** Checked locally on spmv and tpu_like.small.ws with LaZagna's yosys script:
    - No flip-flop follows any multiplier, because the outputs feed adders.
    - Every flip-flop before a multiplier is driven by a LUT, and VPR always packs those together, so the flip-flop stays in a CLB.
  - So h1d is "multiplier on die 0, result crosses to die 1". Using the registers would need synthesis to absorb them into the DSP.
- **V1 detour, found 2026-12-04:**
  - When a die-1 LUT needs a signal that enters on a die-0 pin, VPR's packer uses a free die-0 LUT as a wire and then the bundle. The CLB-internal step costs about 0.625 ns, against about 0.1 ns normally.
  - It affects V1, h1, h0 and h1d.
  - **Fix, v1p/h1p:** the bundle can carry a raw input pin, so the step becomes about 0.26 ns.
  - Toy test (26×26, CW160): h1 5.44 → h1p 5.28 ns, with no in-CLB crossing left on the critical path.
- **h1/h0 left the plain CLBs empty:** the packer always picked the 2-die CLB. Fixed with `--balance_block_type_utilization on`, a VPR option rather than an arch change. In the toy test it fills 25 V1 + 25 plain CLBs instead of 37 + 0.

## Decisions (S)

- **2026-12-03:**
  - Work incrementally, one variant at a time with a small check before any big run.
  - VPR-only flow.
  - Crossing delay 549 ps at first; 137 ps used as main from stress part 1 on.
- **2026-12-04:**
  - Estimate die-aware packing before building it. The estimate was too small, so we skipped it.
  - V1 chosen.
  - Round 4 (hetero layouts) before RTL.
  - Inter-die input CB sensitivity check approved (as a check only).
- **2026-12-04, evening:**
  - RTL and synthesis on hold; the goal is the least-delay, most meaningful 3D design.
  - **Final pick h1p**, pending Round 4.

## Pending runs

- **Final queue (`queue_final.sh`):**
  - Seeds 2 and 3 for sb66, pins3d and V1 on all 14 designs.
  - V1 at 549, 300 and 800 ps on all 14 designs (crossing-delay sweep).
- **Round 4 (`queue_round4.sh`, link commit d7d25499, 178 runs):**
  - v1p, h1p, h1, h0, h1d and stage1 on 14 designs.
  - `_ci` sensitivity for sb66, pins3d and V1.
  - sb66, stage1, h1 and h1p on the 50×50 grid (13 designs, no dnnweaver).

## Open caveats

- **Free inter-die input CB.** The template's `input_inter_die_switch_name="ipin_cblock"` gives an input fed from the other die the same 106 ps as one fed from its own die. This favors every design whose pins reach both dies, and may explain part of the −10% WL. The `_ci` runs price it at LaZagna's 245 ps `ipin_inter_layer_cblock`.
- **Mostly single seed.** Seed noise is about ±2.5% CP. Seeds 2–3 are queued for the main configs only.
- **Nearly empty grid.** The 100×100 grid is about 5% used. The 50×50 runs only cover the final candidates.
- **Assumed delays:**
  - Crossbar delay grows with width (Ryu's 1.043/1.023 scale, interpolated).
  - Bundle select mux 30 ps; v1p bundle mux 50 ps.
  - Crossing 137 ps.
- **Area:** h1d's DSPs use both dies. clb2d and V1 keep the stock LUT count per column. Area is not otherwise modelled.

## Final queue results (2026-12-05): 14 designs, 3 seeds, CW300, geomean vs stock 3D SB66
| config | CP | WL |
|---|---|---|
| sb66 (stock) | 10.484 ns | 250,071 |
| pins3d (stock CLB, pins on both dies) | -0.2% | -8.9% |
| split @137ps | -1.0% | -10.7% |
| V1 @137ps | -0.9% | -10.6% |
| V1 b0 (no bundle) @137ps | +1.8% | -8.2% |
| V1 @300ps | +0.3% | -10.2% |
| V1 @549ps | +5.9% | -10.9% |
| V1 @800ps | +11.5% | -10.3% |

Takeaways:
- ~9% of the wire saving comes from pins reaching both dies (pins3d); the split CLB adds only ~1.7% WL and ~0.7% CP on top (within seed noise, ~2.5%).
- V1 ties stock on delay at 137ps; break-even crossing delay ~250-300ps; delay degrades linearly above that (+11.5% at 800ps). Wire saving is independent of crossing delay.
- The 4-wire bundle helps at 137ps (b0 is 2.7% slower than b4).

## Round 4 (done 2026-12-06): 14 designs, CW300, 137 ps, seed 1 (sb66/pins3d/split/v1 = 3 seeds), vs sb66
| config | CP | WL |
|---|---|---|
| stage1 (2D CLB, DSP/mem die 1) | -2.4% | -5.0% |
| split@137 | -1.0% | -10.7% |
| v1@137 | -0.9% | -10.6% |
| pins3d | -0.2% | -8.9% |
| v1p@137 | +0.2% | -10.0% |
| h1d | +0.0% | -7.3% |
| h0 | +0.4% | -5.8% |
| h1 | +0.6% | -10.1% |
| h1p | +1.1% | -10.2% |
GRID=50 (12 designs, conv_layer_hls failed all): stage1 -2.2%/-5.9%, h1 +0.4%/-10.6%, h1p +1.0%/-10.6%.
_ci (inter-die input CB paid, vs sb66_ci): pins3d +1.4%/-8.7%, v1 -0.2%/-9.6%. Free-input-CB bias is small.
Read: 3D CLB gives ~10% wire, ~0 delay. Hard blocks on die 1 give ~2% delay only with 2D CLBs; combining with 3D CLB (h1p) loses it. v1p (honest LUT path) +0.2% vs v1 -0.9%: part of V1's edge was the LUT-wire flaw.

## Why the 3D CLB and the hard-block layer don't stack (2026-12-06)

**Question:** stage1 (2D CLB, DSP/mem on die 1) is −2.4% CP, and the 3D CLB is about −10% WL. h1p combines them but lands at +1.1% CP. Why?

**Layout fact:** the template's DSP and memory are 1×1 tiles. So stage1 and h1p put LUTs in exactly the same places: die 0 is all logic, and die 1 has logic on the odd columns with DSP/memory on the even columns. Only three things differ:
1. **Pairing:** h1p fuses each stacked pair of CLBs on the odd columns into one 20-LE v1p cluster.
2. **Two CLB types:** the die-0 cell under each hard block is a separate type (clb2d), filled through `--balance_block_type_utilization`, which splits clusters 1:1 by count.
3. **Pin reach:** h1p's CLB inputs also reach the other die. stage1's don't.

**One variant per cause** (`make_clb3d_archs.py`; tiles and layout only):
- `s1in`: stage1 with every CLB pin reaching both dies.
- `s1t`: s1in plus the clb2d type under the hard blocks.
- `h1n`: the h1p arch packed without the balance flag, which leaves clb2d empty, so this is pairing only. A version with EMPTY under the hard blocks (h1e) segfaults in VPR's initial placement.

**Local runs:** the split VPR built in the Claude container, the LaZagna 3D SB 66% flow, and yosys 0.33.
- 50×50, CW300, 137 ps.
- 5 designs (robot_rl, stereovision2, spmv, softmax, bgm), 3 seeds.
- Comparisons are paired by seed.

| vs stage1 | CP | 95% CI | WL |
|---|---|---|---|
| s1in (pin reach) | −1.7% | ±1.2 | −10.9% |
| s1t (+ second CLB type) | −0.3% | ±1.8 | −7.6% |
| h1p | +0.5% | ±2.0 | −6.5% |
| h1n (pairing only) | +2.2% | ±2.4 | −2.8% |
| h1p vs s1t (pairing alone) | +0.8% | ±2.5 | +1.2% |

With the inter-die input CB priced (`_ci`, 4 designs, 2 seeds, vs stage1_ci):

| config | CP | 95% CI | WL |
|---|---|---|---|
| s1in_ci | +0.8% | ±2.6 | −7.7% |
| h1p_ci | +3.3% | ±4.0 | −6.4% |
| h1n_ci | +4.7% | ±5.4 | −2.8% |

**Answer:**
- **The 3D CLB's wire saving comes from pin reach, not from splitting the CLB.** The VM's pins3d result showed this (−8.9% of V1's −10.6%). Pin reach does stack with the hard-block layer: s1in is −11% WL against stage1.
- **Pairing costs delay and saves almost no wire in the hetero fabric.** h1n is +2.2% CP, and h1p vs s1t is +0.8% CP and +1.2% WL.
- Pairing makes the packer decide, before placement, which 20 LUTs share a 2-die site. It also locks each die-1 CLB beside a hard block to a die-0 half. In-CLB crossings show up on the critical path (h1n robot_rl: 2 crossings, 0.55 ns).
- **The second CLB type costs a little more** (s1t vs s1in: +1.5% CP, +3.7% WL; the CP part is within noise).
- **The free inter-die input CB flatters every pins-on-both-dies design.** s1in's CP edge is mostly that: priced, s1in ties stage1 at +0.8%. Its WL saving survives at −7.7%. h1p gets worse when priced (+3.3%).

**Design that stacks: s1in.** It is 2D CLBs on both dies, all DSP/memory on die 1 at 2× density, and every CLB and hard-block pin reaching both dies. It keeps stage1's delay and adds an 8–11% wire saving. The useful "3D" part is the CLB's pin interface (a vertical connection box), not split logic.

**Caveats:**
- Locally, sb66 is +13% CP against stage1, against about +2.4% on the VM. My synthesis (yosys 0.33) and grid differ from the VM's. So only the comparisons among the hetero configs carry over.
- `queue_stack.sh` (commit 57d5d460) runs s1in and the `_ci` runs on all 14 designs on the VM.

### VM per-design check (S's paste, 2026-12-06): where h1p loses against stage1
h1p vs stage1 CP, 100×100, seed 1:

| design | h1p vs stage1 |
|---|---|
| reduction_layer | +11.9% |
| softmax | +10.0% |
| stereovision2 | +9.5% |
| dnnweaver | +8.0% |
| conv_layer_hls | +6.8% |
| spmv | +5.1% |
| mkDelayWorker32B | +2.0% |
| attention_layer | +1.9% |
| robot_rl | +1.4% |
| tpu_like.small.ws | 0% |
| bwave_like.fixed.small | −1.5% |
| conv_layer | −1.8% |
| eltwise_layer | −4.0% |

- The mean is +3.8%. At 50×50 it is +3.3%.
- **The four DSP-critical designs (bwave, robot_rl, tpu, stereovision2) mostly keep stage1's gain.** stereovision2 is the exception.
- **The loss sits in logic-only designs.** It is not a lost hard-block gain: it is a penalty on logic paths that the fused 3D CLB brings.
- **CP breakdown, stereovision2:**
  - h1p has 8 wire die changes + 2 input-CB die changes + 1 in-CLB crossing on its critical path. stage1 has 0.
  - The die-change steps cost 3.07 ns, 16.5% of CP, against 0 for stage1.
  - h1p's robot_rl and bwave paths cross twice where stage1's cross once.
- This matches the local result: paired clusters make paths zigzag between dies.

## 3D-CLB-only fabrics (2026-12-06, after S: "no 2D CLBs in the design")
Local runs on 50×50, CW300, 137 ps: 5 designs (bgm, robot_rl, softmax, spmv, stereovision2) × 3 seeds, paired by seed. Results are against stage1.

| config | CP (95% CI) | WL | what it is |
|---|---|---|---|
| **h3d** | **−2.7% (±1.7)** | **−7.6%** | v1p 3D CLB everywhere; layered DSP (multiplier on die 0, output registers on die 1); 2-die memory tile (address/data-in pins on die 0, data-out on die 1); no 2D CLB |
| h1p | +0.5% (±2.0) | −6.5% | v1p + DSP/mem on die 1 over the 2D clb2d |
| h1f | +0.4% | −6.4% | h1p + mirrored "flip" tiles on alternating columns (the placer picks die orientation): no effect |
| h1x | +7.4% | −7.0% | h1p + dual-die output pins (equivalent): routing shrinks, but the router can't see the far-pin crossing |

- h3d vs h1p: −3.2% CP. h3d vs sb66: −13.9% CP, −13.0% WL.
- Per design, h3d vs stage1: bgm −4.6%, robot_rl −1.9%, softmax −5.8%, spmv +2.0%, stereovision2 −2.8%.
- **Why h3d works where h1p didn't:**
  - It has one CLB type, so there's no clb2d and no balance-flag split.
  - Every tile is 3D, so the placer sees one uniform logic grid.
  - The hard-block columns are every 8th column, which leaves more contiguous logic.
- **Trade-off:** h3d has the template's LUT capacity, but half its hard-block sites, because each hard block now uses both dies. All 14 VM designs fit at 100×100.
- **VM confirmation:** `queue_stack.sh` (commit 9c10db0e) runs h3d vs stage1 with 3 seeds, then `_ci`, then h1p seeds and the s1in control, then 50×50.

### VM confirmation (queue_stack.sh, 2026-12-07): 14 designs, 100×100, CW300, 137 ps, 3 seeds, paired by seed
| comparison | CP (95% CI) | WL |
|---|---|---|
| stage1 vs sb66 | −1.5% (±1.4) | −5.4% |
| **h3d vs stage1** | **+1.8% (±1.9)** | −3.9% |
| h1p vs stage1 | +2.3% (±2.0) | −5.0% |
| s1in vs stage1 (1 seed) | +1.4% (±1.8) | −7.0% |
| h3d vs h1p | −0.5% (±1.7) | +1.2% |
| **h3d vs sb66** | **+0.3% (±2.2)** | **−9.1%** |
| h3d_ci vs stage1_ci | +2.8% (±3.0) | −4.4% |
| h3d vs stage1, 50×50 | +2.1% (±3.1) | −5.9% |
| h3d vs sb66, 50×50 | 0.0% (±2.5) | −11.1% |

- **The local −2.7% did not hold over 14 designs.** h3d loses on softmax (+12.9%), attention_layer (+11.1%) and dnnweaver (+10.6%), large logic-heavy designs that weren't in the local set. It wins on robot_rl (−5.4%), bwave (−2.9%) and tpu (−1.9%).
- **stage1's own delay gain is small** (−1.5% ±1.4). Every 3D-CLB fabric sits within about 2% of stage1, which is inside the noise.
- **Net result:** the all-3D fabric (h3d) matches stock 3D delay (+0.3%) and saves 9–11% wire. The 3D CLB adds wire saving, not delay saving.

## 3D arithmetic CLB (2026-12-07, local)

Hard adder per logic element (VTR k6_frac_N10_frac_chain arithmetic mode, 40 nm delays) + carry chain: 10 bits per 2D CLB, 20 bits per 3D CLB (die 0 half -> die 1 half via `carry_up`, 137 ps). Synthesis: LaZagna yosys.ys + `alumacc; maccmap; techmap -map alu_chain.v` before the generic techmap (the stock script lowers adders to gates before alumacc). Control archs (`*c`): directlist clb.cout -> clb.cin one tile up, zero delay, unbounded chains; the 3D CLB pays 2 crossings per CLB. Write-up: https://claude.ai/artifact/QgNYxatvbDvczasqx9vJkG

Toy t2 (48-bit adds, 20x20, CW100, 1 seed): sb66a 12.17, stage1a 10.14, h3da 6.80 ns; with CLB-to-CLB carry 7.55 / 6.81 / 6.32.

Local screen (robot_rl, softmax, spmv, stereovision2, bgm; 50x50, CW300, 3 seeds), mean CP ns:

| Design | stage1 | h3d | stage1a | h3da | stage1ac | h3dac |
| --- | --- | --- | --- | --- | --- | --- |
| bgm | 20.02 | 19.11 | 25.58 | 24.33 | 25.23 | 21.65 |
| robot_rl | 11.07 | 10.87 | 13.12 | 10.17 | 12.17 | 9.98 |
| softmax | 7.56 | 7.13 | 12.27 | 10.96 | 11.08 | 11.27 |
| spmv | 5.72 | 5.84 | 6.14 | 5.92 | 6.07 | 5.89 |
| stereovision2 | 16.39 | 15.92 | 13.79 | 12.37 | 12.43 | 11.09 |
| geomean CP vs stage1 | 0 | -2.7% | +17.2% | +4.8% | +10.3% | +0.2% |
| geomean WL vs stage1 | 0 | -7.6% | +5.0% | -4.6% | +4.0% | -4.5% |

- 3D CLB vs 2D CLB with the same adder flow: h3da vs stage1a -10.6%, h3dac vs stage1ac -9.1% (holds with the fairness control).
- The adder flow is slower overall: the stock flow's generic techmap builds $alu as parallel-prefix ($lcu) LUT trees, not ripple. Chains win only on long plain adds (t2, stereovision2). softmax: stock CP 9 LUTs; adder flow 11 LUTs + 28 adder cells (FP compare through two 12-bit chains).
- sb66a +12.1% vs stage1a, sb66ac +0.5%.
- Next: chain only wide adders (MINW sweep 16/24/32), comparators stay LUT trees.

## Broad local screen (2026-12-08): 3D layouts and adder rules

5 designs, 50x50, CW300, 3 seeds, 137 ps; CP / WL geomean vs stage1 (no adders).

Stage A, h3d variants without adders: h3d -2.7/-7.6; h3db8 (8-wire bundle) -1.7/-7.9; h3dhd (DSP+mem every 6 cols) -0.9/-6.4; h3db0 +1.7/-5.2; h3dn8 (8+8 FLEs, 32 in/die) +2.9/+0.4; h3d2 (inputs own die only) +3.9/+8.4; h3dhs (every 12 cols) does not fit spmv memories. None beats h3d.

Adder rules (synth_arith.sh), 3D CLB h3da (SEG 20) | 2D CLB stage1a (SEG 10):
| Rule | h3da | stage1a | 3D vs 2D |
| --- | --- | --- | --- |
| CMPLUT=1 MINW=16 (comparators in LUTs, adds >= 16 bits on chain) | -8.3% (WL -7.6) | +1.6% | -9.7% |
| CMPLUT=1 MINW=32 | -7.4% | - | - |
| CMPLUT=1 MINW=24 | -5.1% | +2.7% | -7.6% |
| SURG=1 MINW=24 (only two-input adds, rest stock) | -4.5% | -2.4% | -2.2% |
| CMPLUT=1 MACCU=1 MINW=24 | -2.4% | -2.9% | +0.5% |
| CMPLUT=1 MINW=3 | +1.3% | +13.6% | |
| all adders + comparators (first screen) | +4.8% | +17.3% | |

- Best: h3da + 16-bit rule, -8.3% vs stage1, -5.8% vs h3d. Wins robot_rl, softmax, stereovision2 (11.9 vs 15.9 ns); loses bgm (20.6 vs 19.1) and spmv (one bad seed).
- Hard adders don't help the 2D CLB (chain breaks every 8 bits); the gain is the 20-bit two-die chain.
- VM: queue_arith.sh (commit 2e4364a4; step1_vm.sh ARITH=k16 patches the VM's own yosys.ys per run): h3d + stage1 ARITH=k16, 14 designs x 3 seeds, h3d ARITH=k32 seed 1; vm_arith.py.

## VM: 3D arithmetic CLB (2026-12-08, queue_arith.sh, 100x100, 3 seeds)

Only 10 of 14 designs produced results (attention_layer, bgm, stereovision2, mkDelayWorker32B missing for ak16; runs end in ~2 min; vm_ydebug.sh sent to diagnose).
- h3d_ak16 vs stage1 -1.0% (+-3.9), WL -3.2%; vs h3d -2.8% (+-3.6); vs stage1_ak16 -4.0% (+-4.5); stage1_ak16 vs stage1 +3.1%; vs sb66 -1.6% / WL -8.6%.
- h3d_ak32 vs h3d_ak16 +1.7% (n=10).
- Per design vs h3d: conv_layer -17, dnnweaver -17, robot_rl -4; conv_layer_hls +14, spmv +3, tpu +4. Local -8.3% did not hold (missing designs include stereovision2, the biggest local win).
- softmax/attention losses come from the h3d fabric (h3d without adders already +12.9/+11.1 vs stage1). Not reproduced locally at 50x50 or 75x75 (softmax g75 3 seeds: h3d 7.27 vs stage1 7.59 ns); likely VM yosys netlist differs. 100x100 needs >15 GB locally.
- conv_layer_hls g75 1 seed: h3d 13.63, h3da k16 14.24 ns; CP = 16-bit half-float add (hadd_16ns) with 16 adder cells: short FP adds lose on the chain.

## VM: 3D arithmetic CLB, all 14 designs (2026-12-08, queue_arith + queue_arith2)

Fixes for VM yosys 0.45: primitive renamed clb3d_adder, no internal $pos. 100x100, CW300, 137 ps, 3 seeds, paired.
| Comparison | CP | WL |
| --- | --- | --- |
| h3d+adders (k16) vs stage1 | -1.4% (+-3.9) | -5.0% |
| h3d+adders vs h3d | -3.2% (+-3.6) | -1.2% |
| h3d+adders vs stage1+adders (same flow, 3D vs 2D) | **-4.6% (+-3.3)** | -4.0% |
| stage1+adders vs stage1 | +3.4% (+-3.5) | -1.1% |
| h3d+adders vs sb66 | -2.9% (+-3.8) | -10.2% |
| h3d k32 vs k16 (seed 1) | +0.8% | -0.7% |

- Per design vs stage1: stereovision2 -24.9, conv_layer -18.4, robot_rl -8.9, dnnweaver -8.3, bwave -5.7; losses conv_layer_hls +17.4, softmax +11.7, bgm +10.9, attention +9.8, spmv +6.3.
- Adders hurt bgm (+13 vs h3d) and conv_layer_hls (+14, short float adds); help stereovision2 (-25), conv_layer (-17), dnnweaver (-17).
- CP breakdown (share of CP): die changes on wires are 19% of CP on h3d softmax (4.3-5.0 per path), 16-18% attention, 21% conv_layer_hls, 15% dnnweaver; stage1 0% (softmax, attention, conv_layer_hls). The remaining h3d losses come from wire die crossings, not the adders.

## Local: VM delays and the refined adder rule (2026-12-09)

- VM vs local delays: LaZagna's flow rewrites switch delays (delay ratio 0.739 of L4_driver). The only real change is the 3D SB switch, 323 ps -> 69 ps; the other inter-layer switches already matched. Local copies with this change are *dr archs (work/tools/mkdr.py). (The "_vp_0.739" in VM run names is this delay ratio, not vertical connectivity.)
- softmax (yosys 0.45 netlist), 3 seeds, h3d vs stage1: 50x50 old delays 6.87 vs 7.79 ns; 50x50 VM delays 7.07 vs 7.55; 100x100 at CW150, seed 1, 7.00 vs 7.30. h3d still wins locally (VM: h3d +13%). Locally the critical path has 0-1 paid wire die changes; the VM reports 4-6, so the softmax loss is not reproduced and needs the VM's own paths (vm_xdie.py).
- Note on the VM breakdown: cpbreak's "xdie" adds the full delay of each wire entered from the other die, not only the crossing extra (~0.137 ns). So the 15-21% "xdie" share overstates the crossing cost; 4-6 crossings cost about 0.55-0.8 ns extra.
- Adder rule. bgm's critical path runs through a 24-bit "+1" rounding incrementer in a float multiplier, which went on the chain and crossed a segment break. New synthesis options (alu_chain.v): NOCONST (adds with a constant operand stay in LUTs), NOBRK (adds needing more than one segment stay in LUTs), REGIN (NOCONST, except adds fed straight from a flip-flop, such as counters).

| h3da (3D CLB), 50x50, 3 seeds | robot_rl | bgm | 5-design CP vs stage1 |
| --- | --- | --- | --- |
| k16 (all adds >= 16 bits) | 10.16 | 20.60 | -8.3% |
| k16c (NOCONST) | 10.56 | 18.99 | -9.1% |
| k16r (REGIN) | 10.45 | 19.45 | -8.8% |

- NOBRK dropped: it removes every add of stereovision2 and bgm (all wider than 18 bits).
- k16r gives the same netlist as k16 for softmax, spmv, stereovision2, conv_layer_hls; robot_rl keeps its 32-bit counters on the chain (k16r = k16 adders, LUT noise only). 3D vs 2D with k16r: -8.1%.
- VM: queue_regin.sh (commit bcaf1766): h3d + stage1 ARITH=k16r, 14 designs x 3 seeds, plus hop-by-hop critical-path dumps for softmax/attention/conv_layer_hls.

## Local: adder rule FFONLY (k16f) (2026-12-09)

- FFONLY: only adds fed straight from a flip-flop or an input go on the chain; mid-path adds (inside float units) stay in LUTs. step1_vm.sh ARITH=k16f.
- 5 designs, 50x50, 3 seeds, CP vs stage1: h3da k16f -5.4% (k16r -8.8%): robot_rl 11.66 vs 10.16 ns, stereovision2 12.54 vs 11.93 (loses 2,600 of 3,540 adders). 2D CLB (stage1a) k16f -4.3%, so 3D vs 2D with k16f only -1.2%.
- conv_layer_hls 75x75, 3 seeds: h3d 13.83, h3da k16 14.15, h3da k16f 13.09 ns (-7.5% vs k16). Mid-path float adds are what hurt conv_layer_hls.
- Kept k16r as the main rule; k16f is a per-design option, not a general rule.
- VM and local VPR are the same build (5abd3acaa + split patch, MAP lookahead, delta place delay model), so the softmax gap is not a tool-version difference.

## VM: adder rule k16r, all 14 designs (2026-12-09, queue_regin.sh)

100x100, CW300, 137 ps, 3 seeds, paired (n=42).
| Comparison | CP | WL |
| --- | --- | --- |
| h3d + k16r vs stage1 | -3.4% (+-4.0) | -5.2% |
| h3d + k16r vs h3d + k16 | -2.0% (+-2.5) | -0.2% |
| h3d + k16r vs stage1 + k16r (3D vs 2D, same flow) | **-4.6% (+-3.0)** | -3.0% |
| stage1 + k16r vs stage1 + k16 | -2.0% (+-1.8) | -1.2% |
| h3d + k16r vs h3d | -5.1% (+-3.9) | -1.4% |
| h3d + k16r vs sb66 | -4.8% (+-4.0) | -10.4% |

- k16r fixed bgm (-12.7% vs k16) and tpu_like (-11.3%); eltwise_layer got worse (+14.7%).
- h3d + k16r still loses to stage1 on attention (+7.0), conv_layer_hls (+9.7), eltwise (+16.1), spmv (+9.3), softmax (+4.0).
- Critical-path hops (vm_xdie.py): stage1 never changes die on softmax, attention, conv_layer_hls. h3d changes die 4-6 times
  on softmax/attention and 10 times on conv_layer_hls, with and without adders. Each change costs about 0.137 ns, either on
  the wire (L4 inter-layer driver 0.323 vs 0.186 ns) or at the input pin (0.243 vs 0.106 ns).

## Decision log: the die-crossing work (2026-12-09 to 2026-12-11)

S asked (2026-12-11) that every decision and the reasoning behind it be written down. This log covers each step of the
work on h3d's critical paths changing die. The detailed numbers are in the sections after it. "S" means S decided;
otherwise I proposed and S agreed, or I went ahead under S's standing instructions.

| # | Date | Step | Why | Decision / outcome | Options rejected, and why |
| --- | --- | --- | --- | --- | --- |
| 1 | 12-09 | Read the VM k16r hop dumps | h3d + k16r still lost softmax, attention, conv_layer_hls, eltwise to stage1 | The losses are 4-10 paid die changes per critical path (~0.137 ns each); stage1 has 0. Target = crossings, not adders | More adder-rule tuning: the adder rule already gave its gain (k16r), and the gap is on the wires |
| 2 | 12-09 | Find why local never showed it | Local h3d beat stage1 on softmax, the VM didn't | LaZagna's GitHub template makes the input-pin crossing free (`ipin_cblock`); the VM's prices it (confirmed 12-10: `ipin_inter_layer_cblock`). All local screens since then use priced `*ci` archs | Trusting old local numbers: they hid every mismatch behind free input crossings |
| 3 | 12-09 | Find the root cause | Need to know where the die of a LUT is decided | The packer picks the half (= die) of every LUT, effectively at random. Placement can't change it | Fixing it in placement or routing: they can't move a LUT between dies |
| 4 | 12-09 | Die budget in the VPR packer (S asked "is it possible to do some budgeting on that?") | The arch XML can't steer that choice; only the packer can. So a packer patch, explained and kept switchable (off = stock VPR) | Built `--pack_die_budget` (slack shared over the path, crossing allowed only if the budget covers 137 ps). Local -2.5%, crossings down by a sixth, but CP still 4-7 die changes | A pure XML fix (impossible, see left). Scaling the crossing delay without the 1.9/0.57 unit fix: it marked 98% of connections "tight" |
| 5 | 12-09 | S asked about custom direct connections | S's question | Measured: every crossing is at a CLB output/input pin, none in the 3D SB. Answer: `<direct>` doesn't fit (fixed pin-to-pin offsets, outside the golden rule, still pays 137 ps) | Directlist: see left |
| 6 | 12-09 | More packer rules: fill one half first, strict budget | The budget was limited because the right die's half is often full | Fill: no effect, dropped. Strict: softmax level with stage1, but conv_layer_hls +5% and +16% CLBs. Conclusion: greedy packing trades crossings for cluster fill | Slot reservation: the same trade-off as strict, so not built |
| 7 | 12-09 | Half-cluster pairing (S chose it on a card) | Decide every die explicitly: pack 10-LUT halves, timing-driven die split, pair halves into tiles | CP die changes 0.7-2 (was 3-11), but WL +13-67% and CP worse. Lesson: a tile's two halves must stay related | Kept only as evidence. Its lesson led to step 8 |
| 8 | 12-10 | Layer pass for h3d (S: "if it doesn't depend on the VM numbers, go ahead") | Keep h3d's own 20-LUT clusters, only re-decide each LUT's half after packing | Local: -4.0% vs h3d; budget + layer pass -4.7%, ahead of stage1 on all 3 designs, WL flat. Bug fixed on the way (a refilled half kept the name "open") | Changing VPR's placer to swap LUTs across dies: much larger patch. A post-pack pass needs none |
| 9 | 12-10 | One VM run for everything (S hadn't run queue_dieb yet; S asked for a single command) | Fewer runs to manage on the VM | queue_all.sh: budget + layer pass, layer pass, budget alone; 14 designs x 3 seeds. Baselines reused from earlier VM runs | Soft-only budget: it matched the budget locally, so not worth ~42 runs |
| 10 | 12-10 | First queue_all result | | Budget alone: 0.0% (+-1.4) on the VM, so the local -2.5% did not carry over. Layer pass: only 4/14 designs finished | |
| 11 | 12-10 | Fix the 10 failed layer-pass designs | VPR said `.blif and .net do not match`: LaZagna's per-run /tmp path ends up in block-RAM net names | With LP=1, yosys uses the fixed map-file paths. Rerun only the missing runs (queue_all.sh e3c392ec) | Renaming nets in the .net after the fact: fragile. Removing names from yosys for all runs: would change the baseline flow |
| 12 | 12-11 | Rerun exited at once | My path check returned "false" as the last command of a shell function, and `set -e` stopped the queue silently | Check rewritten as `if ...; then STOP; fi`; reproduced the exit locally and checked the fix. queue_all.sh re-pinned | |
| 13 | 12-11 | Full VM result (all 14 designs, 3 seeds) | | Layer pass: -2.0% (+-1.6) vs h3d_ak16r, the first crossing fix that holds on the VM. -6.5% vs stage1_ak16r, -5.2% vs stage1, -6.7% / WL -10% vs sb66. Budget + layer pass = layer pass (-0.2% +-1.9). Proposed: the layer pass alone becomes the h3d flow, and the budget is dropped as a packing rule | Budget as a packing rule: 0.0% alone and adds nothing on top of the pass on the VM |
| 14 | 12-11 | Layer pass without the budget flag (`--tight 0`, local 3x3) | If the pass needs only the criticality file, the final flow needs no die_budget.patch | spmv 5.87 (same), softmax 7.87 (with flag 7.77), conv_layer_hls 15.37 (15.09): the flag helps a little. Kept: the pack run computes the flag with the budget's weights at 0, so packing is stock and only the flag is read | Dropping the flag: about 1-2% worse on 2 of 3 designs |
| 15 | 12-11 | Head-to-head for the final report (S asked for "a clean head-to-head", same physical parameters; our design keeps its adder flow and layer pass) | Earlier comparisons with the split CLB mixed runs from different queues and VPR builds (split Dec 5, ours Dec 11) | queue_h2h.sh: all configs fresh in one queue on one binary, same grid, CW, delays, crossing, designs and seeds | Reusing old split/sb66 runs: different binary and date. Comparing only final vs split: can't tell what the block adds and what the flow adds |
| 16 | 12-11 | Which configs | Separate the three sources of gain: block, adder flow, layer pass | h3d_ak16r_lp (final), h3d_ak16r (no pass), split_ak16r (split + our adder flow, S approved), split (as forked), sb66 (stock 3D). block = h3d_ak16r vs split_ak16r; pass = h3d_ak16r_lp vs h3d_ak16r; adder flow = split_ak16r vs split | Layer pass on the split CLB: the pass is written for h3d's two-half structure, and porting it needs a new netlist rewriter. Its gain is measured on h3d instead. stage1 configs: not asked for; older stage1 results stay in this file |
| 17 | 12-11 | Split CLB + adder flow needs a carry chain | Ryu's split CLB had no carry links, so chained adders could not pack | Added the same chain as h3d: clb.cin -> FLE 0..9 (die 0) -> 137 ps crossing -> FLE 10..19 (die 1) -> clb.cout, 20 bits per cluster (yosys SEG=20 like h3d), carry pins on the tile like h3d. Local check: packs and routes (spmv 5.69 ns, softmax 8.03 ns seed 1, priced inputs) | A 10-bit chain per die: would give the split CLB shorter chains than ours, so the comparison would not be fair |
| 18 | 12-13 | Head-to-head result, 183 of 210 runs | | Final vs split -2.8% (+-2.4, 11 designs), vs split + adders -2.2% (+-1.6, 9 designs), vs sb66 -6.7% / WL -10.0%. Block alone (h3d_ak16r vs split_ak16r) +1.1% (+-1.9): the gain over split comes from the layer pass (-2.0%). split vs sb66 -0.7% / -10.6% reproduces Dec 5 (-1.0 / -10.7). Runs on the same binary repeat earlier runs exactly (VPR is deterministic for a given seed) | |
| 19 | 12-13 | 27 runs missing | Logs: `OSError: [Errno 28] No space left on device` for every missing run, so none failed to route | Cleared LaZagna temporary and cache folders, restarted the same queue (it skips finished runs). Report written meanwhile and updated when the rest arrives | Reporting the missing designs as split failures: that would be wrong |
| 20 | 12-13 | Final report written (Claude Doc https://claude.ai/artifact/AwWCoKTbKyhZ9GaVvWDeBK) from 183/210 runs | S: the report follows the head-to-head | Report states the split rows cover 9-11 designs until the rerun lands; it will be updated then | Waiting for the rerun before writing: the 27 runs change only the split rows |
| 21 | 12-14 | Full head-to-head, all 210 runs (42 per config, one binary, md5 differs only by build timestamp) | The 27 disk-full runs finished after freeing space (21 GB free at the end) | Final vs split -6.1% (+-3.2), vs split + adders -1.8% (+-1.5), vs sb66 -6.7% (+-3.5) / WL -10.0%. Block alone +0.1% (tie), layer pass -2.0%, adder flow on split -4.3% (+-3.6). Report and this log updated | Keeping the 183-run reading ("adders do nothing on split"): the missing runs were exactly the designs where adders help most (dnnweaver, stereovision2, conv_layer) |
| 22 | 12-14 | Report gets an "Implementation in detail" section: real code for models, complexblocklist, tiles, layout, the yosys adder flow and the layer pass, each with the reason and the rejected options | S asked for a more detailed report with code snippets, especially for the golden-rule sections | Snippets come from the arch file generated by add_arith.py + make_clb3d_archs.py --only h3d --xing-ps 137 --bundle 4 (the same scripts the VM runs) | |

Answered 2026-12-11 (row 13): yes for the layer pass (-2.0%, significant), no for the budget. Original open question: does the layer pass (alone or with the budget) cut CP across all 14 designs on
the VM, as it does locally? The softmax hop dump already shows the mechanism working: die changes go 5 -> 1.
If it holds, next: decide which version becomes the h3d flow, then write the final report. If it doesn't, next: find
out why the VM and local disagree, as was done for the free input crossing.

## Die-aware packing with a slack budget (2026-12-09)

### Why the critical paths zigzag
In h3d every CLB is one cluster with two halves: half 0 sits on die 0, half 1 on die 1. The packer decides which half
(and so which die) each LUT goes into, and placement can only move whole clusters, never change a LUT's die. Stock VPR
chooses between free primitives by a small cost that is the same for both halves, so the die of a LUT is in effect
arbitrary. Two LUTs that follow each other on a timing path land on different dies about a third of the time
(33.8% of connections on softmax, 28.9% on conv_layer_hls), and a long path pays a crossing at many of its hops.

### Why local runs never showed it
LaZagna's GitHub template sets `input_inter_die_switch_name="ipin_cblock"`: an input pin can take a wire from the other
die for free. The VM paths show the opposite: an input reached from the other die costs 0.243 ns (0.106 + 0.137), so the
VM's template prices it. Locally the router hid every die mismatch behind free input crossings (0-1 paid changes on the
critical path). With the input crossing priced locally (`*ci` archs), local h3d softmax now loses to stage1 like on the
VM (7.81 vs 7.64 ns) and its critical path changes die 5 times. All local die-budget numbers below use priced inputs.
The VM queue prints the VM template's setting to confirm this.

### The fix: a VPR packer patch (die_budget.patch, option --pack_die_budget)
Why a code patch: the arch XML can say which half sits on which die, but nothing in layout/model/tile/complexblocklist
can tell the packer which half to pick for a given LUT. That choice lives only in the packer. The patch touches only the
packer's primitive choice; the arch files are unchanged.

How it works, in plain words:
1. Budget. Before packing, VPR's packer runs its own timing analysis. For every connection (driver LUT to sink LUT) the
   patch takes its slack (how much later it could arrive before it becomes the critical path) and shares it out over the
   connections of the longest path through it: `budget = slack / connections on that path`. A connection may cross dies
   only if its budget covers the crossing: `budget >= margin x 137 ps`. Connections inside one pack pattern (the carry
   links of an adder chain) are left out; they are placed together anyway.
2. Units. The packer's timing model charges every routed connection one fixed "inter-cluster" delay (about 1.9 ns here),
   while a real routed hop costs about 0.57 ns on the VM. So the 137 ps crossing is scaled by 1.9 / 0.57 before it is
   compared with a budget (option `--pack_die_hop_delay`, default 0.57 ns).
3. Cost. When the packer chooses where to put a LUT, each already-packed neighbour on the other die adds
   `soft x criticality` (a mild pull towards neighbours, default soft 1) plus `100` if that connection's budget forbids a
   crossing. 100 is far above every stock cost, so the right die wins whenever it has a free slot. If it has none,
   packing goes on exactly as before: the budget never makes a design fail to pack.
4. Only clusters that span two dies are affected. stage1, sb66 and any single-die arch pack exactly as before, and with
   the option off VPR behaves as before. After packing VPR prints how many connections cross dies.

Knobs: `--pack_die_budget on|off`, `--pack_die_xing_delay` (137e-12), `--pack_die_hop_delay` (0.57e-9),
`--pack_die_budget_margin` (1; 0 = no hard rule, soft pull only), `--pack_die_soft_weight` (1),
`--pack_die_hard_weight` (100). step1_vm.sh: `DIEB=on` (runs `_db`), `DIEB=soft` (margin 0, runs `_dbs`), `DIEB=<M>`.

### Local screen (2026-12-09)
Priced input crossings, k16r netlists (yosys 0.45), CW300, 3 seeds (h3d conv_layer_hls: 2 seeds, one run ran out of
memory), geomean CP in ns. softmax/spmv 50x50, conv_layer_hls 60x60 (it needs more IO).

| Design | h3d | h3d + budget | h3d + soft only | stage1 |
| --- | --- | --- | --- | --- |
| softmax | 7.81 | 7.79 (-0.3%) | 7.66 (-1.8%) | 7.64 |
| conv_layer_hls | 15.78 | 15.28 (-3.2%) | 15.47 (-1.9%) | 18.21 |
| spmv | 6.29 | 6.06 (-3.6%) | 6.06 (-3.6%) | 5.93 |
| connections crossing dies (softmax / conv / spmv) | 33.8 / 28.9 / 25.0% | 28.4 / 24.4 / 20.1% | 28.5 / 24.4 / 20.1% | - |
| die changes on the critical path (softmax / conv / spmv) | 5 / 11 / 3.3 | 4 / 7.3 / 3.7 | 5 / 7.7 / 3.7 | 1 / 0.3 / 0.7 |

- The budget lowers CP by about 2-3% on average and cuts die crossings by a sixth, but the critical paths still change
  die 4-7 times. Wirelength is unchanged (within 1-2%).
- Why it stops there (checked on conv_layer_hls with DIEB_DEBUG): when a critical LUT arrives, the half on its
  neighbours' die is often already full, so it has to take the other die. Of the connections the budget marks
  "may not cross", 38% cross without the budget and still 31% with it. The cluster fills both halves greedily, in
  arrival order. Also the critical path is spread over ~12 clusters, so many hops are between clusters packed at very
  different times.
- Next lever, if the VM confirms the direction: keep room on the right die (reserve free slots in a half for the critical
  LUTs whose neighbours are already on that die), or decide each LUT's die before packing (a timing-driven two-way split,
  as 3D placement flows do) and let the packer follow it.

VM: queue_dieb.sh (commit 97229e76, pinned to c06234d1): applies die_budget.patch to ~/LaZagna_split and rebuilds, then
h3d + k16r with DIEB=on and DIEB=soft, 14 designs x 3 seeds (84 runs, ~12 h), comparison + packing crossings + hop dumps.
Local flow: prototype/clb3d/local/ (README there).

### Round 2 (2026-12-09, after S asked about direct connections)
- Where the crossings are: every paid crossing on the local h3d critical paths (86 of them over 9 runs) is at the CLB
  output pin (output on die 1 driving a die-0 wire through the inter-layer driver, 0.323 vs 0.186 ns); 6 more are at an
  input pin (0.243 vs 0.106). None go through the 3D SB. The VM paths show the same.
- Why VTR direct connections don't fix it: a `<direct>` joins one pin to one pin at a fixed offset (carry-chain style),
  while the critical nets run between arbitrary clusters; the two dies of one h3d tile already have a vertical direct
  link (the 4-wire bundle); any vertical link still pays the 137 ps physical crossing (cheaper would mean editing switch
  delays, outside the golden rule, and `<directlist>` is outside it too).
- Fill one half at a time (`--pack_die_fill_weight`): no change in crossings. Dropped.
- Diagnosis: of the 1221 budget-tight connections that still cross on conv_layer_hls, 517 are inside one cluster and 704
  between clusters. In both cases the right die had no free slot when the second LUT was packed.
- Strict budget (`--pack_die_hard_weight -1`): the packer refuses a primitive that breaks a budget-tight connection
  (unless the cluster is empty), so that LUT waits for a later cluster. Tight crossings 1221 -> 309, but 16% more CLBs.

| Geomean CP, ns (3 seeds) | h3d | + budget | + strict | + strict, margin 2 | stage1 |
| --- | --- | --- | --- | --- | --- |
| softmax | 7.81 | 7.79 | **7.55** | 7.65 | 7.64 |
| spmv | 6.29 | **6.06** | 6.15 | 6.15 | 5.93 |
| conv_layer_hls (strict: 2 seeds) | 15.85 | **15.28** | 16.69 | 17.73 | 18.21 |
| die changes on the CP (softmax / spmv / conv) | 5 / 3.3 / 11.3 | 4 / 3.7 / 7.3 | 4.7 / 2.3 / 5 | 4 / 2.3 / 6 | 1 / 0.7 / 0.3 |

- Strict helps softmax (-3.2% vs h3d, now level with stage1) but costs conv_layer_hls +5% (more, emptier clusters,
  WL +5%). Packer-side rules have reached their limit: every way of forcing the die inside greedy packing trades
  crossings for cluster fill.
- Proposed next step: half-cluster pairing. Pack 10-LUT half-clusters (each fully on one die, like stage1's CLB, which
  has 0-1 crossings on the CP), then give each half-cluster a die with a timing-driven, balanced two-way split, and pair one
  die-0 half with one die-1 half per tile. Clusters stay full, and every crossing becomes a chosen one.

## Half-cluster pairing (2026-12-09, S chose it)

### What it does
1. Pack the design into 10-LUT half-clusters: the h3d arch with stage1's one-die CLB in place of the 2-die
   CLB (`pair/make_half_arch.py`); DSP, memory and IO clusters are already h3d's. VPR writes every connection's
   criticality and budget flag.
2. Die split (`pair/pair.py`): each half gets die 0 or die 1. Cutting a connection costs crit^8 (+1 if its slack
   budget does not cover a crossing); DSP/memory inputs and IO pull towards die 0, DSP/memory outputs towards die 1.
   Carry chains that run from one half into the next become a fixed (half 0, half 1) pair, because h3d's chain only
   climbs half 0 -> half 1. Equal halves on both dies, so tiles stay full.
3. Pairing: one die-0 half and one die-1 half per tile; chain pairs first, then the die-1 half sharing the most
   nets.
4. The paired netlist is written as an h3d .net (each half's FLEs unchanged) and VPR places and routes it
   (`--net_file X --place --route --verify_file_digests off`). Control: same steps with a random die split.

### Local screen (priced input crossings, k16r, CW300, 3 seeds; conv_layer_hls 2 seeds for pairing)
| Geomean CP ns (WL) | h3d | h3d + budget | pairing | pairing, random split | stage1 |
| --- | --- | --- | --- | --- | --- |
| softmax | 7.81 (141k) | 7.79 (143k) | 8.64 (236k) | 8.61 (176k) | 7.64 (164k) |
| spmv | 6.29 (121k) | 6.06 (120k) | 6.37 (138k) | 6.67 (134k) | 5.93 (107k) |
| conv_layer_hls | 15.85 (115k) | 15.28 (113k) | 17.23 (192k) | 17.81 (132k) | 18.21 (127k) |
| die changes on the CP | 5 / 3.3 / 11.3 | 4 / 3.7 / 7.3 | **0.7 / 1.3 / 2** | 3.7 / 4 / 10.5 | 1 / 0.7 / 0.3 |

- Pairing does what it was built for: critical paths now cross dies 0.7-2 times instead of 3-11, and the timing
  split cuts 3-8x less critical weight than a random split.
- But it loses overall (softmax +11%, conv_layer_hls +9%, spmv +1% vs h3d) because wirelength grows 13-67%. Once the
  split keeps related halves on the same die, the two halves that share a tile have little to do with each other,
  so the placer has to serve two unrelated neighbourhoods with one x,y. h3d's own packing puts 20 related LUTs in a
  tile, and that locality is worth more than the crossings saved.
- Lesson: the tile partner is the closest (cheapest) neighbour in this fabric, so a die split must not take related
  logic away from it. The way to get both: keep h3d's 20-LUT clusters and only re-decide which half (die) each LUT
  takes, cluster by cluster, counting crossings both inside and between clusters (a layer pass for h3d, like the one
  on the split-3d-clb layer-pass branch, `prototype/lazagna/layer_pass.py`).

## Layer pass for h3d (2026-12-10)

### What it does (`pair/h3d_layer_pass.py`)
The pairing result said: keep h3d's own 20-LUT clusters (that is where the locality is) and only re-decide which
half, and so which die, each LUT sits in. The layer pass does exactly that, after packing and before placement:
1. VPR packs h3d as usual and writes every connection's criticality plus the budget flag
   (`--pack_criticality_file`, with `--pack_die_budget on --pack_die_soft_weight 0 --pack_die_hard_weight 0`, which
   only computes the flags and leaves the packing unchanged).
2. Weight of a connection = crit^8 + 1 if its slack budget does not cover a crossing. A connection costs its weight
   when its two ends sit on different dies, inside a cluster or between clusters. LUTs that feed DSP/memory/IO
   inputs are pulled towards die 0, LUTs fed by DSP/memory outputs towards die 1 (the hard-block pins are there).
3. Greedy, cluster by cluster, up to 10 sweeps: move a LUT (FLE) to the other half, or swap two, whenever that
   lowers the total cost. Every move is checked: at most 10 FLEs and 40 input nets per half, at most 4 FLEs feeding
   the other half (the 4-wire bundle), and a half that had logic is never emptied. FLEs in arithmetic mode (carry
   chain), FFs reached through a LUT in wire mode, and clusters that use the bundle to pass a half input stay as they are.
4. The cluster is rewritten as an h3d .net (new half inputs, bundle wires, FLE pin references) and VPR places and
   routes it (`--net_file lp.net --place --route --verify_file_digests off`). Placement and routing are stock.
Bug on the way: a half that was empty before the pass and got LUTs kept the name "open", so VPR treated it as unused
and stopped with an assertion when it wrote the routed netlist. Fixed.

Cut cost (weighted crossing cost) before -> after: softmax 1011 -> 624, conv_layer_hls 2726 -> 1751, spmv 164 -> 157.
About 60-80% of clusters change.

### Local screen (priced input crossings, k16r, CW300, 3 seeds; conv_layer_hls at 60x60)
| Geomean CP ns (WL) | h3d | h3d + budget | **layer pass** | **budget + layer pass** | stage1 |
| --- | --- | --- | --- | --- | --- |
| softmax | 7.81 (141k) | 7.79 (143k) | 7.77 (140k) | **7.47** (140k) | 7.64 (164k) |
| spmv | 6.29 (121k) | 6.06 (120k) | **5.87** (119k) | **5.87** (123k) | 5.93 (107k) |
| conv_layer_hls | 15.85 (115k) | 15.28 (113k) | **15.09** (115k) | 15.35 (114k) | 18.21 (127k) |
| die changes on the CP | 5 / 3.3 / 11.3 | 4 / 3.7 / 7.3 | 4 / 2 / 5 | 4.3 / 1.7 / 6 | 1 / 0.7 / 0.3 |
| geomean vs h3d | 0 | -2.5% | **-4.0%** | **-4.7%** | +1.9% |
| geomean vs stage1 | -1.9% | -4.4% | -5.8% | -6.5% | 0 |

- The layer pass is the best single fix so far: -4.0% CP vs h3d with no extra wirelength (WL -0.5..-1.7%), unlike
  pairing (+13-67% WL) or strict budget (+16% CLBs). Critical-path die changes roughly halve on spmv and conv_layer_hls.
- On top of the budget packing it does a bit better again (-4.7%), and that is the first h3d version ahead of stage1
  on all three designs, softmax included (7.47 vs 7.64).
- Seeds still vary by about +-3%, so the two versions are not separable on 3 designs. Both go to the VM.
- No VPR change is needed for the pass itself beyond the criticality file (already in the VM build) and the budget
  column (current die_budget.patch).

### VM run (queue_all.sh: budget, layer pass, both; replaces queue_dieb.sh and queue_lp.sh)
S had not run queue_dieb yet, so everything goes in one queue. It prints the VM template's input-pin crossing switch,
rebuilds VPR with the current die_budget.patch (`step1_vm.sh dieb` now resets to clean 5abd3acaa + vtr-split.patch
first, so an older die_budget.patch is replaced), then h3d k16r with `DIEB=on LP=1`, `LP=1` and `DIEB=on`, 14 designs
x 3 seeds each (~154 runs, about a day). Baselines are the h3d_ak16r / stage1_ak16r / stage1 / sb66 runs already on
the VM. `step1_vm.sh LP=1` = pack run `<name>_lpk` writing ~/clb3d/lp/<name>/crit.tsv, layer pass, then the seeds
place+route lp.net; runs are named `_lp`. Paste: `sed -n '/comparison (paste from here)/,$p' ~/clb3d/queue_all.log`.

### VM result, first paste (2026-12-10, queue_all.sh)
- Input-pin crossing switch check and hop dumps were cut off in the paste.
- **Die budget alone (h3d_ak16r_db, 42 runs): no effect on the VM.** vs h3d_ak16r CP +0.0% (+-1.4), WL +0.8%;
  vs stage1_ak16r -4.6% (+-2.9) (h3d_ak16r was -4.6% too); vs stage1 -3.3%; vs sb66 -4.8% / WL -9.7%.
  Locally the budget gave -2.5% on 3 designs; on the VM softmax even gets +4.6%.
- **Layer pass: only 4 of 14 designs finished** (12 runs each for _lp and _db_lp: bgm, reduction_layer, softmax,
  stereovision2). The layer pass itself ran on all 14 designs (pass logs show cut cost down 10-50%), so the
  place+route runs on the rewritten netlist failed for the other 10. Cause not known yet (asked S for the logs).
- On those 4 designs: _lp vs h3d_ak16r -0.2% (+-2.9) (softmax +3.5, reduction -6.9); _db_lp vs h3d_ak16r +0.2% (+-4.0)
  (softmax -1.9). Too few designs to judge.
- _dbs n=0 is expected: queue_all dropped the soft-only runs.
- Why 10 designs failed: VPR "`.blif and .net do not match, unknown net ...bram_map.v:33...`". LaZagna runs each job in
  its own /tmp copy of task/, and yosys writes the map file's path into some net names, so the pack run and the
  route run named those nets differently. Only designs with block RAM hit it (softmax, reduction_layer, bgm,
  stereovision2 have none). Fix (commit d7b595d0): with LP=1, yosys.ys uses the fixed ~/LaZagna_split/task/designs
  paths of the same map files; layer-pass files move to ~/clb3d/lp2/. queue_all.sh (commit e3c392ec) reruns only
  the missing runs.
- Softmax hop dump (seed 1): critical-path paid die changes h3d 5, budget 4, layer pass 1, budget + layer pass 2;
  arrival 7.92 (budget) / 7.77 (lp) / 7.41 ns (db_lp). VM template confirmed: input_inter_die_switch_name="ipin_inter_layer_cblock".

### VM result, complete (2026-12-11, queue_all.sh rerun; 14 designs x 3 seeds, paired n=42)
| Comparison | CP | WL |
| --- | --- | --- |
| budget vs h3d_ak16r | +0.0% (+-1.4) | +0.8% |
| **layer pass vs h3d_ak16r** | **-2.0% (+-1.6)** | +0.4% |
| budget + layer pass vs h3d_ak16r | -2.2% (+-1.7) | +0.0% |
| budget + layer pass vs layer pass | -0.2% (+-1.9) | -0.4% |
| layer pass vs stage1_ak16r (3D vs 2D, same adder flow) | **-6.5% (+-2.6)** (h3d_ak16r: -4.6%) | -2.6% |
| layer pass vs stage1 (no adders) | -5.2% (+-3.5) (h3d_ak16r: -3.4%) | -4.9% |
| layer pass vs sb66 | -6.7% (+-3.5) | -10.0% |
| budget + layer pass vs stage1_ak16r | -6.7% (+-3.0) | -3.0% |

- The layer pass is the first die-crossing fix that holds on the VM: -2.0% vs h3d, with the error bar clear of zero.
  The local screen said -4.0% on 3 designs; the VM average is smaller, but it is spread over 10 of 14 designs (spmv -6.9,
  eltwise -8.3, reduction -6.9, mkDelayWorker -4.6, conv_layer_hls -3.2, bwave -3.3). The losers are softmax +3.5,
  stereovision2 +3.8, robot_rl +0.8 and attention +0.4, all inside seed noise.
- The die budget gives nothing on the VM, alone or on top of the pass. The local -2.5% came from 3 designs and did not carry over.
- `_dbs n=0` is expected: queue_all left out the soft-only budget runs on purpose (decision log row 9).
- Still behind stage1 without adders: attention +7.5, softmax +7.7, eltwise +6.4, conv_layer_hls +6.2. Seed-1 hop dumps:
  softmax die changes 5 -> 1 with the pass, conv_layer_hls 10 -> 6. conv_layer_hls is the clearest case where crossings remain.
- One dependency remains: the pass reads the budget's "tight" flag (the 4th column of the criticality file), which
  needs die_budget.patch. The pass without it (`--tight 0`, only the criticality file, which is in vtr-split.patch)
  has not been tested yet.

## Head-to-head for the final report (queue_h2h.sh, started 2026-12-12)

### Why
For the final report S wants one direct comparison of our design against the split CLB it was forked from and the
stock 3D fabric, with nothing borrowed from older runs (decision log rows 15-17).

### Exact setup (identical for every config)
- Binary: ~/LaZagna_split VPR = VTR 5abd3acaa + vtr-split.patch + die_budget.patch (built 2026-12-10 by queue_all.sh
  `step1_vm.sh dieb`). The die-budget options are off in every run except h3d_ak16r_lp's pack step, which computes only
  the budget flag (weights 0, packing unchanged). The queue prints the binary's md5sum, and vm_h2h.py checks that every
  run reports the same VPR revision.
- Flow: LaZagna main.py, OpenFPGA stopped right after VPR. 3D SB connectivity 66%, subset, repeated_interval, switch
  3D_SB_switch, segment 3D_SB_connection. 100x100 grid per die, CW300. LaZagna update_arch_delay ratio 0.739 (base
  L4_driver), the same for every config. Input-pin die crossing priced (VM template: ipin_inter_layer_cblock).
- Crossing inside a 3D CLB (split and h3d): 137 ps (`XING=137`). h3d bundle 4 wires.
- Designs: attention_layer, bwave_like.fixed.small, conv_layer, conv_layer_hls, dnnweaver, eltwise_layer,
  reduction_layer, robot_rl, softmax, spmv, tpu_like.small.ws (ITD_quick) + bgm, stereovision2, mkDelayWorker32B (VTR).
  Seeds 1, 2, 3. Paired comparisons (same design and seed), geomean ratio with a 95% interval.
- Synthesis: stock LaZagna yosys.ys for split and sb66. For `_ak16r`: our adder flow k16r (adds >= 16 bits on the
  carry chain, constant-operand adds in LUTs unless fed by a flip-flop), 20 adder bits per cluster for both split and h3d.

### Configs
| Run name | What | Answers |
| --- | --- | --- |
| h3d_ak16r_lp | our final design: 3D arithmetic CLB + k16r + layer pass | final vs everything |
| h3d_ak16r | the same, no layer pass | pass gain (vs h3d_ak16r_lp) |
| split_ak16r | split CLB + same adder flow + same 20-bit chain crossing dies | block gain (h3d_ak16r vs split_ak16r) |
| split | split CLB as forked | final vs the starting point |
| sb66 | stock LaZagna 3D | reference (Dec 5: split vs sb66 -1.0% CP / -10.7% WL) |

Commit: queue_h2h.sh b9f6435a (pins 7678fe96). About 224 runs, ~26 h. Paste: `sed -n '/head-to-head (paste from here)/,$p' ~/clb3d/queue_h2h.log`.

### Head-to-head result, first paste (2026-12-13; 183 of 210 runs)
| Comparison | n | CP | WL |
| --- | --- | --- | --- |
| final (h3d_ak16r_lp) vs split as forked | 33 | -2.8% (+-2.4) | +2.0% |
| final vs split + same adder flow | 27 | -2.2% (+-1.6) | +3.0% |
| final vs sb66 | 42 | -6.7% (+-3.5) | -10.0% |
| block only: h3d_ak16r vs split_ak16r | 27 | +1.1% (+-1.9) | +2.5% |
| layer pass only: h3d_ak16r_lp vs h3d_ak16r | 39 | -2.0% (+-1.7) | +0.4% |
| adder flow on split: split_ak16r vs split | 27 | +0.8% (+-2.2) | +0.6% |
| split vs sb66 (Dec 5: -1.0% / -10.7%) | 33 | -0.7% (+-2.4) | -10.6% |

- All configs report VPR revision v8.0.0-11965-g5abd3acaa-dirty (same binary).
- The h3d and sb66 runs give exactly the same numbers as the queue_all / queue_stack runs: on one binary with the same
  inputs and seed, VPR is deterministic. That also confirms that the die_budget build did not change runs with the budget off.
- Missing: split dnnweaver/stereovision2/tpu_like, split_ak16r also bgm/conv_layer, h3d_ak16r dnnweaver. Every one is
  `No space left on device` on the VM, not a flow failure. Being rerun.
- Reading so far: under the same synthesis, the h3d block alone ties the split CLB on delay. Our design's delay gain
  over the split CLB comes from the layer pass, and its gain over stock from the 3D CLB's wire saving plus the adder
  flow plus the pass. The adder flow does nothing for the split CLB (+0.8%), but gave h3d -5.1% vs plain h3d (queue_regin).

### Head-to-head result, full (2026-12-14; all 210 runs, 42 per config)
The 27 runs lost to the full disk were rerun on a rebuilt binary of the same revision (only the build timestamp, and so
the md5, differs; VPR is deterministic, so the rerun of a finished run would give the same numbers).

| Comparison | n | CP | WL |
| --- | --- | --- | --- |
| final (h3d_ak16r_lp) vs split as forked | 42 | **-6.1% (+-3.2)** | +0.8% |
| final vs split + same adder flow | 42 | **-1.8% (+-1.5)** | +2.3% |
| final vs sb66 | 42 | **-6.7% (+-3.5)** | **-10.0%** |
| block only: h3d_ak16r vs split_ak16r | 42 | +0.1% (+-1.6) | +1.9% |
| layer pass only: h3d_ak16r_lp vs h3d_ak16r | 42 | -2.0% (+-1.6) | +0.4% |
| adder flow on split: split_ak16r vs split | 42 | -4.3% (+-3.6) | -1.5% |
| split vs sb66 (Dec 5: -1.0% / -10.7%) | 42 | -0.6% (+-2.0) | -10.7% |

Per design, CP ns (geomean of 3 seeds):

| design | sb66 | split | split_ak16r | h3d_ak16r | h3d_ak16r_lp |
| --- | --- | --- | --- | --- | --- |
| attention_layer | 10.300 | 10.480 | 10.707 | 10.806 | 10.854 |
| bgm | 21.636 | 20.221 | 20.414 | 19.982 | 19.818 |
| bwave_like.fixed.small | 10.456 | 10.147 | 10.166 | 10.384 | 10.039 |
| conv_layer | 9.060 | 8.561 | 7.312 | 7.270 | 7.260 |
| conv_layer_hls | 13.689 | 14.979 | 15.314 | 15.324 | 14.833 |
| dnnweaver | 13.593 | 14.386 | 10.959 | 11.341 | 11.191 |
| eltwise_layer | 6.759 | 6.946 | 7.240 | 7.845 | 7.192 |
| mkDelayWorker32B | 9.339 | 8.221 | 9.161 | 8.886 | 8.477 |
| reduction_layer | 7.474 | 7.678 | 7.077 | 7.214 | 6.719 |
| robot_rl | 11.361 | 11.115 | 10.521 | 10.616 | 10.699 |
| softmax | 7.356 | 7.898 | 7.831 | 7.587 | 7.852 |
| spmv | 6.662 | 6.645 | 6.819 | 6.949 | 6.468 |
| stereovision2 | 16.900 | 16.781 | 12.455 | 12.300 | 12.769 |
| tpu_like.small.ws | 11.057 | 10.393 | 10.638 | 9.882 | 9.934 |

Reading (replaces the 183-run reading above):
- Where the gain comes from: the adder flow (-4.3% on split; big on dnnweaver -24, stereovision2 -26, conv_layer -15,
  reduction -8; it hurts mkDelayWorker32B +11) plus the layer pass (-2.0%). Under the same synthesis the h3d block and
  the split CLB tie on delay (+0.1%).
- Why h3d still matters: the layer pass needs the h3d structure (two 10-FLE halves with a bundle and pins on both dies,
  so a FLE can move between dies without breaking legality). The pass is what puts our design 1.8% ahead of split with
  the same adders.
- Versus stock 3D: -6.7% CP and -10.0% WL. Still slower than sb66 on softmax, eltwise, attention, conv_layer_hls
  (+5 to +8%): these are the designs with paid die changes on the critical path and few long adds.
- The 183-run reading "adders do nothing for split" was a sampling artefact: the missing runs were the adder-heavy designs.
