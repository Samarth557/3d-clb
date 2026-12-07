#!/bin/bash
# synth_arith.sh NAME VERILOG TOP SEG  ->  NAME_sSEG.blif in the current folder
# Same as LaZagna's task/designs/yosys.ys, except adders are kept as $alu and mapped onto
# chains of the VPR `adder` primitive (alu_chain.v). SEG = adder cells per cluster:
# 10 for the 2D CLB (sb66a, stage1a), 20 for the 3D CLB (h3da). MINW (default 3) = shortest
# adder that goes on the chain; shorter ones stay in LUTs.
# Env: LZ = LaZagna checkout (default ~/LaZagna).
n=$1; v=$2; top=$3; seg=$4; minw=${MINW:-3}
A=$(cd "$(dirname "$0")" && pwd); LZ=${LZ:-$HOME/LaZagna}; D=$LZ/task/designs
o=${n}_s$seg
sed -e "s#\${READ_VERILOG_OPTIONS}#-nolatches#; s#\${VERILOG_FILES}#$v#; s#\${YOSYS_BRAM_CELL_SIM}#$D/bram_cell_sim.v#; s#\${TOP_MODULE}#$top#g; s#\${YOSYS_DSP_MAP}#$D/dsp_map.v#; s#\${YOSYS_BRAM_TXT}#$D/bram.txt#; s#\${YOSYS_BRAM_MAP}#$D/bram_map.v#; s#\${OUTPUT_BLIF}#$o.blif#; s#\${ALU_CHAIN}#$A/alu_chain.v#; s#\${ADDER_BB}#$A/adder_bb.v#; s#\${SEG}#$seg#; s#\${MINW}#$minw#" "$A/yosys_arith.ys" > $o.ys
timeout 3h yosys -q -l $o.ylog $o.ys > /dev/null 2>&1; rc=$?
echo "$o exit=$rc adders=$(grep -c 'subckt adder' $o.blif 2>/dev/null) luts=$(grep -c '^.names' $o.blif 2>/dev/null)"
