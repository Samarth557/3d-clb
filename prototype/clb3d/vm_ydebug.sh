#!/bin/bash
# Run the adder-flow synthesis (ARITH, default k16) by hand on the VM for the designs that
# produced no result, with the VM's own yosys, and print what went wrong.
# Usage: bash vm_ydebug.sh [ARITH]
S=${S:-~/LaZagna_split}; W=${W:-~/clb3d}; SRC=${SRC:-~/LaZagna}; ARITH=${1:-k16}
YB=${YOSYS:-$S/OpenFPGA/build/yosys/bin/yosys}; D=$S/task/designs
T=~/ydebug; mkdir -p $T; cd $T
eval "$( (cat ~/step1_vm.sh 2>/dev/null || curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/clb3d/prototype/clb3d/step1_vm.sh) | sed -n '/^arith_yosys()/,/^}$/p')"
$YB -V
for e in "attention_layer attention_layer ITD_quick h3d" "bgm bgm VTR_benchmarks h3d" "stereovision2 sv_chip2_hierarchy_no_mem VTR_benchmarks stage1" "mkDelayWorker32B mkDelayWorker32B VTR_benchmarks h3d" "spmv spmv ITD_quick h3d"; do
  set -- $e; n=$1; top=$2; set_=$3; arch=$4
  [ -n "${ONLY:-}" ] && [[ " $ONLY " != *" $n "* ]] && continue
  v=$(find -L $SRC/benchmarks/$set_ -name "$n.v" | head -1)
  # build the per-run yosys.ys into a scratch copy (does not touch the real one)
  S0=$S; S=$T/fake; mkdir -p $S/task/designs; cp $D/yosys.ys.stock $S/task/designs/yosys.ys 2>/dev/null || cp $D/yosys.ys $S/task/designs/yosys.ys
  rm -f $S/task/designs/yosys.ys.stock; arith_yosys $arch; ys=$S/task/designs/yosys.ys; S=$S0
  sed -e "s#\${READ_VERILOG_OPTIONS}#-nolatches#; s#\${VERILOG_FILES}#$v#; s#\${YOSYS_BRAM_CELL_SIM}#$D/bram_cell_sim.v#; s#\${TOP_MODULE}#$top#g; s#\${YOSYS_DSP_MAP}#$D/dsp_map.v#; s#\${YOSYS_BRAM_TXT}#$D/bram.txt#; s#\${YOSYS_BRAM_MAP}#$D/bram_map.v#; s#\${OUTPUT_BLIF}#$n.blif#" $ys > $n.ys
  timeout 3h $YB -q -l $n.ylog $n.ys > /dev/null 2>&1; rc=$?
  echo "== $n ($v) exit=$rc adders=$(grep -c 'subckt clb3d_adder' $n.blif 2>/dev/null) luts=$(grep -c '^.names' $n.blif 2>/dev/null)"
  grep -i -m5 "error\|assert" $n.ylog
done
echo "== what the failed runs left behind"
for n in h3d_bgm_cw300_x137_ak16 stage1_stereovision2_cw300_ak16 h3d_attention_layer_cw300_x137_ak16; do
  echo "-- $n: $(ls $W/logs/$n 2>/dev/null | tr '\n' ' ')"
  grep -h -i -m4 "error\|fail\|exception\|traceback" $W/logs/$n.lazagna.log $W/logs/$n/* 2>/dev/null
done
