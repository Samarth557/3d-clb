# Local (container) flow for clb3d screens

Rebuilt 2026-12-09. Mirrors the VM's LaZagna 3D SB flow without OpenFPGA:

- `run.sh NAME ARCH BLIF GRID CW SEED [vpr opts]`: sizes the arch (`prep_arch.py`: fixed layout GRIDxGRID,
  3D_SB_switch = 185.8*0.739/2 ps as LaZagna's update_arch_delay does on the VM), builds the base rr graph
  (and2.blif) and the 3D SB 66% rr graph with LaZagna's `scripts/3d_sb_creator.py` once per arch/grid/CW,
  then runs VPR with the same timing-report options as the VM.
- `screen.sh TODO`: 3 workers over lines `NAME ARCH BLIF SEED GRID [vpr opts]`.
- `synth_k16r.sh DESIGN...`: k16r adder rule (= ARITH=k16r on the VM), SEG 20 (h3d) and 10 (stage1),
  with yosys 0.45 from yowasp (`yosys_y45_shim.py` as `yosys` on PATH; yowasp only opens cwd-relative paths).
- `summ.py PREFIX...`: CP per seed, geomean, WL, % of connections that cross dies after packing, die changes on CP.
- `cpdie.py RUN_DIR`: each block on the critical path with its cluster and die (from the .net file).

Important: the archs used for the die-budget screen are `*ci` copies (`input_inter_die_switch_name` =
`ipin_inter_layer_cblock`), because the VM's critical paths show input pins reached from the other die cost
0.243 ns (= 0.106 + 0.137). With LaZagna GitHub's template (`ipin_cblock`, free) local runs hid the zigzag.
