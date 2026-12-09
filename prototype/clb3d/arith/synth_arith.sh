#!/bin/bash
# synth_arith.sh NAME VERILOG TOP SEG  ->  NAME_sSEG.blif in the current folder
# Same as LaZagna's task/designs/yosys.ys, except adders are kept as $alu and mapped onto
# chains of the VPR `adder` primitive (alu_chain.v). SEG = adder cells per cluster:
# 10 for the 2D CLB (sb66a, stage1a), 20 for the 3D CLB (h3da). MINW (default 3) = shortest
# adder that goes on the chain; shorter ones stay in LUTs.
# Env: LZ = LaZagna checkout (default ~/LaZagna).
n=$1; v=$2; top=$3; seg=$4; minw=${MINW:-3}
# CMPLUT=1: comparators (<, <=, >, >=) are lowered to LUT logic first, so only real adds use the chain
cmp=""; [ "${CMPLUT:-0}" = 1 ] && cmp="techmap t:\$lt t:\$le t:\$gt t:\$ge"
tag=${TAG:-}
# NOCONST=1: adds with a constant operand stay in LUTs; NOBRK=1: adds wider than one segment stay in LUTs
XDEF="-D NOCONST=${NOCONST:-0} -D NOBRK=${NOBRK:-0}"
# REGIN=1 (with NOCONST=1): a constant-operand add still goes on the chain when an operand comes
# straight from a flip-flop (counters, start of a path); mid-path ones (e.g. rounding +1) stay in LUTs
pre=""; if [ "${REGIN:-0}" = 1 ]; then
  pre="select -set ffq t:\$*dff* %co1:+[Q] w:* %i; select -set ffalu @ffq %co1:+[A,B] t:\$alu %i; techmap -map ALUCHAINFILE -D SEG=$seg -D MINW=$minw -D NOCONST=0 -D NOBRK=${NOBRK:-0} @ffalu"
fi
# MACCU=1: multi-operand sums are split back into two-input adds (maccmap -unmap; alumacc), so each
# add is chained or left to LUT trees on its own; default builds a LUT full-adder tree + one final add
mac="maccmap"; [ "${MACCU:-0}" = 1 ] && mac="maccmap -unmap; alumacc"
# SURG=1: only two-input adds/subtracts at least MINW bits wide go on the chain; everything else
# (comparators, narrow adds, multi-operand sums) goes through LaZagna's stock path unchanged
sel=""; if [ "${SURG:-0}" = 1 ]; then cmp="select -set wide t:\$add t:\$sub r:Y_WIDTH>=$minw"; sel="@wide"; mac=""; fi
# FFONLY=1: only adds fed straight from a flip-flop go on the chain (mid-path adds, e.g. inside float units, stay in LUTs)
if [ "${FFONLY:-0}" = 1 ]; then
  pre="select -set ffq t:\$*dff* %co1:+[Q] w:* %i i:* %u; select -set ffalu @ffq %co1:+[A,B] t:\$alu %i; techmap -map ALUCHAINFILE -D SEG=$seg -D MINW=$minw -D NOCONST=0 -D NOBRK=0 @ffalu"
  XDEF="-D NOCONST=0 -D NOBRK=0 -D NOCHAIN=1"
fi
A=$(cd "$(dirname "$0")" && pwd); LZ=${LZ:-$HOME/LaZagna}; D=$LZ/task/designs
o=${n}_s$seg$tag
sed -e "s#\${READ_VERILOG_OPTIONS}#-nolatches#; s#\${VERILOG_FILES}#$v#; s#\${YOSYS_BRAM_CELL_SIM}#$D/bram_cell_sim.v#; s#\${TOP_MODULE}#$top#g; s#\${YOSYS_DSP_MAP}#$D/dsp_map.v#; s#\${YOSYS_BRAM_TXT}#$D/bram.txt#; s#\${YOSYS_BRAM_MAP}#$D/bram_map.v#; s#\${OUTPUT_BLIF}#$o.blif#; s#\${ALU_CHAIN}#$A/alu_chain.v#; s#\${ADDER_BB}#$A/adder_bb.v#; s#\${SEG}#$seg#; s#\${MINW}#$minw ${XDEF}#; s#\${CMP_LUT}#$cmp#; s#\${MACCMAP}#$mac#; s#\${ALU_SEL}#$sel#; s#\${ALU_PRE}#$pre#; s#ALUCHAINFILE#$A/alu_chain.v#" "$A/yosys_arith.ys" > $o.ys
timeout 3h yosys -q -l $o.ylog $o.ys > /dev/null 2>&1; rc=$?
echo "$o exit=$rc adders=$(grep -c 'subckt clb3d_adder' $o.blif 2>/dev/null) luts=$(grep -c '^.names' $o.blif 2>/dev/null)"
