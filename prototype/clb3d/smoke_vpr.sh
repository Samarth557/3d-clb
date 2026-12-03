#!/bin/bash
# Standalone smoke test of one arch, same steps as LaZagna's 3d_sb flow minus OpenFPGA:
# base RR graph -> LaZagna 3d_sb_creator.py (66%) -> VPR pack/place/route on that graph.
# Usage: smoke_vpr.sh VPR LAZAGNA_ROOT ARCH.xml BENCH.blif OUTDIR [GRID] [CW]
set -e
VPR=$1; LZ=$2; ARCH=$(realpath "$3"); BLIF=$(realpath "$4"); OUT=$5; GRID=${6:-16}; CW=${7:-80}
mkdir -p "$OUT"; cd "$OUT"
python3 - "$ARCH" arch.xml "$GRID" <<'EOF'
import re, sys
x = open(sys.argv[1]).read()
x, n = re.subn(r'(<fixed_layout[^>]*?)width="\d+" height="\d+"', rf'\1width="{sys.argv[3]}" height="{sys.argv[3]}"', x, count=1)
assert n == 1
open(sys.argv[2], "w").write(x)
EOF
printf '.model and2\n.inputs a b\n.outputs c\n.names a b c\n11 1\n.end\n' > and2.blif
"$VPR" arch.xml and2.blif --route_chan_width $CW --write_rr_graph base_rrg.xml --clock_modeling route --pack > base.log 2>&1 \
  || { echo "BASE RRG FAILED"; tail -20 base.log; exit 1; }
python3 "$LZ/scripts/3d_sb_creator.py" -f base_rrg.xml -o rrg_3d.xml -p 0.66 -c subset -a arch.xml -vp 1 \
  --sb_location_pattern repeated_interval > sb.log 2>&1 || { echo "3D SB FAILED"; tail -20 sb.log; exit 1; }
"$VPR" arch.xml "$BLIF" --route_chan_width $CW --read_rr_graph rrg_3d.xml --clock_modeling route --seed 1 \
  --place_bounding_box_mode cube_bb --timing_report_detail detailed --timing_report_npaths 1 > vpr.log 2>&1 \
  || { echo "VPR FAILED"; grep -i "error" vpr.log | head; tail -5 vpr.log; exit 1; }
grep -h "Final critical path delay\|Total wirelength\|Circuit successfully routed\|Netlist clb blocks" vpr.log
