#!/bin/bash
# clb3d step 1 on the VM: build Ryu's VPR in a SEPARATE copy of LaZagna, then run one
# ITD_quick design (spmv) at CW300 on 3D SB 66% for two archs on that same VPR:
#   sb66   stock LaZagna 3D SB template (unchanged)
#   pins3d stock CLB with every pin also reaching the other layer (control for split/v1)
#   split  Ryu's split CLB (make_clb3d_archs.py --only split)
# ~/LaZagna (our Stage 2 build) is only read, never changed.
#
# Usage:  bash step1_vm.sh setup    # once: copy LaZagna, patch, build (~1 h)
#         bash step1_vm.sh check    # the two spmv runs (~1-2 h), then the result table
#         ARCHS=v1 bash step1_vm.sh check   # later steps: just the new variant (table shows all runs so far)
# Env:    DESIGN=spmv  CW=300  XING=549  ARCHS="sb66 split"  (any of sb66 pins3d split v1 v2 v3a v3b v3c v1p h1 h0 h1d h1p h3d stage1 s1in s1t)
#         BUNDLES="4"  bundle widths for v* archs, e.g. BUNDLES="0 2 6 10"
#         SEEDS="1"    placement seeds, e.g. SEEDS="1 2 3"
#         GRID=100     3D grid size (GRID x GRID x 2), smaller = denser
#         DESIGNS="spmv softmax"  several designs (default: DESIGN)
#         SET=ITD_quick   benchmark folder under ~/LaZagna/benchmarks (ITD_quick or VTR_benchmarks;
#                         LaZagna only knows the top modules of a few named folders)
#         Runs that already routed are skipped, so a stopped run can be restarted.
#         INDIE=1      sensitivity check: inter-die input CB pays LaZagna's ipin_inter_layer_cblock
#                      (one-line <device> edit, agreed with S as a check only; runs get _ci)
#         ARITH=k24    3D arithmetic CLB flow: archs get the adder + carry chain (add_arith.py), and
#                      synthesis uses arith/yosys_arith.ys (comparators in LUTs, adds of >= 24 bits on
#                      the chain; 20-bit chain in the 3D CLB archs h3d*, 10-bit in the others).
#                      ARITH=k<N> sets the width; ARITH=k<N>u also splits multi-operand sums;
#                      ARITH=s<N> chains only two-input adds of >= N bits, all else stock. Runs get _a<ARITH>.
#                      ARITH=k<N>c: adds with a constant operand stay in LUTs; k<N>r: same, except ones fed
#                      straight from a flip-flop (counters) stay on the chain; k<N>f: only adds fed straight
#                      from a flip-flop or input go on the chain.
#         DIEB=on      die-aware packing with a slack budget (VPR packer patch die_budget.patch; run
#                      'bash step1_vm.sh dieb' once to apply it and rebuild). DIEB=soft: soft pull only
#                      (margin 0); DIEB=<M>: budget margin M. Runs get _db / _dbs / _db<M>.
#         LP=1         layer pass (needs the dieb build): pack once with the criticality file, re-assign
#                      LUTs between the two dies of each h3d cluster (pair/h3d_layer_pass.py), then
#                      place+route that netlist. Runs get _lp; the pack run is <name>_lpk, files in ~/clb3d/lp2/.
#                      h3d archs only (other archs ignore LP).
#         TAG=_hh      added to every run name, so a new comparison reruns everything instead of reusing old runs.
#         bash step1_vm.sh report   # reprint the tables only
set -e
SRC=~/LaZagna
S=~/LaZagna_split
W=~/clb3d
RAW=https://raw.githubusercontent.com/Samarth557/3d-clb/${REV:-clb3d}/prototype   # REV=<commit> skips GitHub's cache
DIEB=${DIEB:-}; DESIGN=${DESIGN:-spmv}; DESIGNS=${DESIGNS:-$DESIGN}; SET=${SET:-ITD_quick}; CW=${CW:-300}; XING=${XING:-549}; ARCHS=${ARCHS:-sb66 split}; BUNDLES=${BUNDLES:-4}; SEEDS=${SEEDS:-1}; GRID=${GRID:-100}; INDIE=${INDIE:-0}; ARITH=${ARITH:-}; LP=${LP:-0}; TAG=${TAG:-}
mkdir -p $W/logs

fetch() {
  cd $W
  for f in clb3d/make_clb3d_archs.py clb3d/clb3d_report.py clb3d/vtr-split.patch lazagna/openfpga-lazagna.patch \
           clb3d/add_arith.py clb3d/arith/alu_chain.v clb3d/arith/adder_bb.v clb3d/pair/h3d_layer_pass.py; do
    curl -fsSL "$RAW/$f" -o "$(basename $f)" || { echo "STOP: could not download $f"; exit 1; }
  done
  echo "downloaded scripts and patches to $W"
}

setup() {
  free=$(df -BG --output=avail ~ | tail -1 | tr -dc 0-9)
  [ "$free" -ge 15 ] || { echo "STOP: only ${free} GB free, need 15. Clear base_rrg/ rrg_3d/ tasks_run/ first."; exit 1; }
  fetch
  echo "== copying LaZagna (no caches, no build, no benchmarks) to $S"
  rsync -a --delete --exclude=/base_rrg --exclude=/rrg_3d --exclude=/3d_rrg --exclude=/tasks_run \
        --exclude=/results --exclude=/OpenFPGA/build --exclude=/benchmarks "$SRC/" "$S/"
  mkdir -p $S/benchmarks/ITD_quick
  ln -sfn $SRC/benchmarks/and2 $S/benchmarks/and2
  V=$S/OpenFPGA/vtr-verilog-to-routing
  case "$(git -C $V rev-parse HEAD)" in 5abd3aca*) ;; *) echo "STOP: VTR in the copy is not 5abd3acaa"; exit 1;; esac
  case "$(git -C $S/OpenFPGA rev-parse HEAD)" in 9f473f97*) ;; *) echo "STOP: OpenFPGA in the copy is not 9f473f97"; exit 1;; esac
  echo "== resetting VTR in the COPY to clean 5abd3acaa, then applying Ryu's VTR changes"
  git -C $V checkout -q -- . && git -C $V clean -fdq -- libs vpr utils
  git -C $V apply --check $W/vtr-split.patch && git -C $V apply $W/vtr-split.patch
  echo "== OpenFPGA in the copy: local edits before patching (should be empty):"
  git -C $S/OpenFPGA diff --stat -- openfpga | tail -3
  git -C $S/OpenFPGA checkout -q -- openfpga
  git -C $S/OpenFPGA apply --check $W/openfpga-lazagna.patch && git -C $S/OpenFPGA apply $W/openfpga-lazagna.patch
  echo "== VPR-only flow in the copy: stop OpenFPGA right after VPR"
  python3 - $S/task/config_templates/bitstream_script_template.openfpga <<'EOF'
import sys
p = sys.argv[1]; lines = open(p).read().split("\n")
i = next(k for k, l in enumerate(lines) if l.startswith("vpr "))
if lines[i + 1].strip() != "exit":
    lines.insert(i + 1, "exit")
open(p, "w").write("\n".join(lines))
print("line after vpr:", lines[i + 1])
EOF
  echo "== building OpenFPGA + VPR in the copy (yosys reused from $SRC) $(date)"
  cd $S/OpenFPGA
  make prebuild CMAKE_FLAGS="-DOPENFPGA_WITH_SWIG=OFF -DOPENFPGA_WITH_YOSYS=OFF -DOPENFPGA_WITH_YOSYS_PLUGIN=OFF -DOPENFPGA_WITH_TEST=OFF" > $W/logs/build.log 2>&1
  nice -n 10 make -C build -j4 >> $W/logs/build.log 2>&1 || { echo "STOP: build failed, last lines:"; tail -30 $W/logs/build.log; exit 1; }
  ln -sfn $SRC/OpenFPGA/build/yosys $S/OpenFPGA/build/yosys
  ls -la build/openfpga/openfpga build/vtr-verilog-to-routing/vpr/vpr build/yosys/bin/yosys
  echo "== setup done $(date), disk free $(df -h ~ | tail -1 | awk '{print $4}')"
}

dieb() {  # add the die-budget packer patch to the copy's VPR and rebuild (idempotent)
  fetch
  curl -fsSL "$RAW/clb3d/die_budget.patch" -o $W/die_budget.patch || { echo "STOP: could not download die_budget.patch"; exit 1; }
  V=$S/OpenFPGA/vtr-verilog-to-routing
  if git -C $V apply --reverse --check $W/die_budget.patch 2>/dev/null; then
    echo "== die_budget.patch already applied"
  else   # an older die_budget.patch may be in: go back to clean 5abd3acaa + vtr-split.patch first
    git -C $V checkout -q -- . && git -C $V clean -fdq -- libs vpr utils
    git -C $V apply $W/vtr-split.patch || { echo "STOP: vtr-split.patch does not apply"; exit 1; }
    git -C $V apply --check $W/die_budget.patch || { echo "STOP: die_budget.patch does not apply"; exit 1; }
    git -C $V apply $W/die_budget.patch && echo "== die_budget.patch applied"
  fi
  echo "== rebuilding OpenFPGA + VPR in the copy $(date)"
  nice -n 10 make -C $S/OpenFPGA/build -j4 > $W/logs/build_dieb.log 2>&1 || { echo "STOP: build failed, last lines:"; tail -30 $W/logs/build_dieb.log; exit 1; }
  $S/OpenFPGA/build/vtr-verilog-to-routing/vpr/vpr --help 2>&1 | grep -q -- --pack_die_budget || { echo "STOP: rebuilt VPR has no --pack_die_budget"; exit 1; }
  echo "== dieb build done $(date)"
}

arith_yosys() {  # arch -> add the adder-flow step to the copy's own yosys.ys (stock kept as yosys.ys.stock)
  Y=$S/task/designs/yosys.ys
  [ -f $Y.stock ] || cp $Y $Y.stock
  if [ -z "$ARITH" ]; then cp $Y.stock $Y; return; fi
  seg=10; case $1 in h3d*|v1*|h1*|split*) seg=20;; esac
  python3 - $Y.stock $Y "$ARITH" $seg $W <<'EOF'
import sys
src, dst, arith, seg, w = sys.argv[1:]
import re
minw = re.match(r"[ks](\d+)", arith).group(1)
flags = arith[1 + len(minw):]   # u: split sums; c: constant-operand adds stay in LUTs; r: c, but FF-fed ones chained
if arith.startswith("s"):     # only two-input adds of >= minw bits; everything else stock
    block = [f"select -set wide t:$add t:$sub r:Y_WIDTH>={minw}", "alumacc @wide", ""]
else:                         # comparators to LUT trees, adds of >= minw bits on the chain
    block = ["techmap t:$lt t:$le t:$gt t:$ge", "alumacc",
             "maccmap -unmap; alumacc" if "u" in flags else "maccmap"]
block += ["opt -nodffe -nosdff"]
nc = 1 if ("c" in flags or "r" in flags) else 0
if "r" in flags or "f" in flags:   # adds fed straight from a flip-flop (f: or an input) keep the chain
    block += ["select -set ffq t:$*dff* %co1:+[Q] w:* %i" + (" i:* %u" if "f" in flags else ""),
              "select -set ffalu @ffq %co1:+[A,B] t:$alu %i",
              f"techmap -map {w}/alu_chain.v -D SEG={seg} -D MINW={minw} -D NOCONST=0 @ffalu"]
if "f" in flags:              # f: only those; every other add stays in LUTs
    block += [f"techmap -map {w}/alu_chain.v -D SEG={seg} -D MINW={minw} -D NOCHAIN=1"]
else:
    block += [f"techmap -map {w}/alu_chain.v -D SEG={seg} -D MINW={minw} -D NOCONST={nc}"]
s = open(src).read()
assert s.count("\ntechmap\nalumacc\n") == 1, "stock yosys.ys layout changed"
s = s.replace("\ntechmap\nalumacc\n", "\n# --- clb3d adder flow ---\n" + "\n".join(block) + "\ntechmap\nalumacc\n")
i = s.index("read_verilog -lib -specify ${YOSYS_BRAM_CELL_SIM}")
j = s.index("\n", i)
s = s[:j + 1] + f"read_verilog -lib {w}/adder_bb.v\n" + s[j + 1:]
open(dst, "w").write(s)
EOF
  # LP=1: pack and route are two LaZagna runs, each in its own /tmp copy of task/. Yosys puts the map file's path
  # into some net names (bram_map.v), so the names differ between the runs and VPR refuses the .net. Use the fixed
  # paths of the same files instead.
  if [ "$LP" = 1 ]; then
    D=$S/task/designs
    sed -i "s#\${YOSYS_BRAM_MAP}#$D/bram_map.v#g; s#\${YOSYS_DSP_MAP}#$D/dsp_map.v#g; s#\${YOSYS_BRAM_TXT}#$D/bram.txt#g; s#\${YOSYS_BRAM_CELL_SIM}#$D/bram_cell_sim.v#g" $Y
    if grep -q 'YOSYS_BRAM_MAP\|YOSYS_DSP_MAP' $Y; then echo "STOP: LP path edit failed in $Y"; exit 1; fi
  fi
}

run() {  # name arch_file seed [extra VPR options]
  name=$1; arch=$2; seed=${3:-1}; extra=${4:-}
  cd $S
  {
    printf 'experiment_name: "%s"\n' "$name"
    printf 'grid: {width_3d: %s, height_3d: %s, width_2d: 144, height_2d: 144, channel_width: %s}\n' "$GRID" "$GRID" "$CW"
    printf 'architectures:\n  - type: 3d_sb\n    arch_file: "%s"\n' "$arch"
    printf 'benchmarks:\n  directory: "{lazagna_root}/benchmarks/%s"\n  is_verilog: true\n' "$SET"
    printf 'seeds:\n  mode: fixed\n  value: %s\n' "$seed"
    printf 'switch_block_3d:\n  connectivity: [0.66]\n  connection_type: ["subset"]\n  switch_name: "3D_SB_switch"\n'
    printf '  segment_name: "3D_SB_connection"\n  input_pattern: []\n  output_pattern: []\n  location_pattern: ["repeated_interval"]\n  grid_csv_path: ""\n'
    printf 'advanced:\n  additional_vpr_options: "--timing_report_detail detailed --timing_report_npaths 1%s"\n' "$extra"
  } > setup_files/clb3d_$name.yaml
  echo "=== $name start $(date)"
  timeout 6h python3 lazagna/main.py -f setup_files/clb3d_$name.yaml > $W/logs/$name.lazagna.log 2>&1 || echo "(LaZagna exited non-zero, see $W/logs/$name.lazagna.log)"
  rm -rf $W/logs/$name && mkdir -p $W/logs/$name
  for f in $(find tasks_run -path "*$name*" \( -name openfpgashell.log -o -name vpr_stdout.log -o -name "report_timing.setup.rpt" -o -name internal_layers.tsv -o -name "*.net" \)); do
    cp "$f" $W/logs/$name/
  done
  gzip -f $W/logs/$name/*.net 2>/dev/null || true   # packed netlist, for the die-aware packing estimate
  find results -path "*$name*" -name "*results*.csv" -exec cp {} $W/logs/$name/ \;
  rm -rf base_rrg/* rrg_3d/* 3d_rrg/* tasks_run/*$name*
  echo "=== $name done $(date), disk free $(df -h ~ | tail -1 | awk '{print $4}')"
}

pattern() {  # log folders of one design at this channel width (any delay/bundle/grid/seed)
  for d in $W/logs/*_${1}_cw$CW $W/logs/*_${1}_cw${CW}_[xbsgca]*; do [ -d "$d" ] && echo $d; done
}

report() {
  # Per design: every run so far at this channel width, then the mean over seeds.
  echo; echo "===== RESULTS (paste this) ====="
  for DESIGN in $DESIGNS; do
    echo "--- $DESIGN, CW$CW"
    python3 $W/clb3d_report.py
    for d in $(pattern $DESIGN); do
      x=549; case $d in *_x*) x=${d##*_x}; x=${x%%_*};; esac
      python3 $W/clb3d_report.py --clb-xing-ns $(python3 -c "print($x/1000)") $d | tail -1
    done
    echo
    python3 $W/clb3d_report.py --summary $(pattern $DESIGN)
  done
  set -- $DESIGNS
  if [ $# -gt 1 ]; then
    echo; echo "--- geomean over designs, CW$CW (each design's runs averaged over seeds first)"
    python3 $W/clb3d_report.py --geomean "$(echo $DESIGNS | tr ' ' ,)" $(for x in $DESIGNS; do pattern $x; done)
  fi
}

check() {
  [ -x $S/OpenFPGA/build/openfpga/openfpga ] || { echo "STOP: run 'bash step1_vm.sh setup' first"; exit 1; }
  fetch
  T=$S/arch_files/templates/dsp_bram
  mkdir -p $T/clb3d
  rm -f $S/arch_files/clb3d_*.xml   # LaZagna caches sized archs by file name
  # Defaults (549 ps, 4-wire bundle, seed 1, 100x100 grid) keep the old names; anything else
  # gets its own arch files and log folders (_x<ps> _b<wires> _g<grid> _s<seed>).
  g=""; [ "$GRID" != 100 ] && g="_g$GRID"
  TT=$T/vtr_arch_dsp_bram.xml; ar=""
  if [ -n "$ARITH" ]; then TT=$T/vtr_arch_dsp_bram_arith.xml; ar="_a$ARITH"; python3 $W/add_arith.py $T/vtr_arch_dsp_bram.xml $TT; fi
  for DESIGN in $DESIGNS; do
    f=$(find -L $SRC/benchmarks/$SET -name "$DESIGN.v" | head -1)
    if [ -z "$f" ]; then echo "SKIP: $DESIGN.v not found under $SRC/benchmarks/$SET"; continue; fi
    rm -rf $S/benchmarks/$SET && mkdir -p $S/benchmarks/$SET && cp "$f" $S/benchmarks/$SET/
    for a in $ARCHS; do
      bl=$BUNDLES; case $a in split|sb66|pins3d|stage1|s1in|s1t) bl=4;; esac
      for b in $bl; do
        sfx=""
        if [ "$a" = sb66 ]; then
          [ "$INDIE" = 1 ] && sfx="_ci"
          sfx="$sfx$ar"; cp $TT $T/clb3d/clb3d_sb66$sfx.xml
        else
          # pins3d and stage1 have no in-CLB crossing, so its runs don't depend on XING.
          case $a in pins3d|stage1|s1in|s1t) ;; *) [ "$XING" != 549 ] && sfx="_x$XING";; esac; [ "$b" != 4 ] && sfx="${sfx}_b$b"; sfx="$sfx$ar"
          python3 $W/make_clb3d_archs.py $TT $T/clb3d --only $a --xing-ps $XING --bundle $b --suffix "$sfx" > /dev/null
        fi
        if [ "$INDIE" = 1 ]; then
          f=$T/clb3d/clb3d_$a$sfx.xml
          [ "$a" != sb66 ] && { mv $f $T/clb3d/clb3d_$a${sfx}_ci.xml; sfx="${sfx}_ci"; f=$T/clb3d/clb3d_$a$sfx.xml; }
          sed -i 's/input_inter_die_switch_name="ipin_cblock"/input_inter_die_switch_name="ipin_inter_layer_cblock"/' $f
          grep -q 'input_inter_die_switch_name="ipin_inter_layer_cblock"' $f || { echo "STOP: INDIE edit failed in $f"; exit 1; }
        fi
        # h1/h0 have two CLB types; without this the packer fills only the 2-die one.
        vo=""; case $a in h1|h0|h1d|h1p|s1t) vo=" --balance_block_type_utilization on";; esac
        # DIEB: die-aware packing with a slack budget (needs 'bash step1_vm.sh dieb' once). Only 2-die
        # clusters are affected; runs get _db (budget + soft pull), _dbs (soft pull only), _db<M> (margin M).
        db=""; case "$DIEB" in "") ;; on) db="_db"; vo="$vo --pack_die_budget on";;
          soft) db="_dbs"; vo="$vo --pack_die_budget on --pack_die_budget_margin 0";;
          *) db="_db$DIEB"; vo="$vo --pack_die_budget on --pack_die_budget_margin $DIEB";; esac
        # LP=1: layer pass. Pack once (writes the packer's criticality file), move LUTs between the two
        # halves (= dies) of each 2-die cluster with h3d_layer_pass.py, then place+route that netlist.
        lp=""
        if [ "$LP" = 1 ] && [ "${a#h3d}" != "$a" ]; then   # the pass is written for h3d's two halves
          lp="_lp"; pk=${a}_${DESIGN}_cw$CW$sfx${db}_lpk$g$TAG; L=$W/lp2/$pk; mkdir -p $L
          if [ ! -s $L/lp.net ]; then
            arith_yosys $a
            pv="$vo"; [ -z "$DIEB" ] && pv="$vo --pack_die_budget on --pack_die_soft_weight 0 --pack_die_hard_weight 0"  # same packing, budget flags only
            run $pk "{lazagna_root}/arch_files/templates/dsp_bram/clb3d/clb3d_$a$sfx.xml" 1 "$pv --pack --pack_criticality_file $L/crit.tsv"
            n=$(ls $W/logs/$pk/*.net.gz 2>/dev/null | head -1)
            [ -n "$n" ] && [ -s $L/crit.tsv ] || { echo "SKIP: pack run $pk left no .net or crit.tsv"; continue; }
            zcat $n > $L/pack.net
            python3 $W/h3d_layer_pass.py $L/pack.net $L/crit.tsv $L/lp.net > $L/pass.log 2>&1 || { echo "SKIP: layer pass failed, see $L/pass.log"; continue; }
            rm -f $L/pack.net
          fi
          vo="$vo --net_file $L/lp.net --place --route --verify_file_digests off"
        fi
        for seed in $SEEDS; do
          sd=""; [ "$seed" != 1 ] && sd="_s$seed"
          name=${a}_${DESIGN}_cw$CW$sfx$db$lp$g$TAG$sd
          if grep -qsE "Circuit successfully routed|Circuit is unroutable|Routing failed|Failed to route" \
               $W/logs/$name/openfpgashell.log $W/logs/$name/vpr_stdout.log; then
            echo "=== $name already done, skipping"; continue
          fi
          arith_yosys $a
          run $name "{lazagna_root}/arch_files/templates/dsp_bram/clb3d/clb3d_$a$sfx.xml" $seed "$vo"
        done
      done
    done
  done
  ARITH= arith_yosys sb66   # put the stock yosys.ys back
  report
}

case "$1" in
  setup) setup ;;
  dieb) dieb ;;
  check) check ;;
  report) fetch; report ;;
  *) echo "usage: bash step1_vm.sh setup|check"; exit 1 ;;
esac
