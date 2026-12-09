#!/bin/bash
# run.sh NAME ARCH BLIF GRID CW SEED [extra vpr opts...]  local LaZagna-style 3D SB 66% run (VPR only)
set -u
N=$1; A=$(realpath $2); B=$(realpath $3); G=$4; CW=$5; SD=$6; shift 6; X="$*"
W=/home/user/work; VPR=${VPR:-/home/user/3d-clb/build/vpr/vpr}; LZ=/home/user/LaZagna
an=$(basename $A .xml); C=$W/cache/${an}_g${G}_cw$CW; mkdir -p $C
[ -f $C/arch.xml ] || python3 $W/tools/prep_arch.py $A $C/arch.xml $G
if [ ! -f $C/rr3d.xml ]; then
  ( flock 9
    if [ ! -f $C/rr3d.xml ]; then
      cd $C && $VPR arch.xml $LZ/benchmarks/and2/and2.blif --route_chan_width $CW --write_rr_graph base.xml --clock_modeling route --pack > base.log 2>&1
      python3 $LZ/scripts/3d_sb_creator.py -f base.xml -o rr3d.xml -p 0.66 -c subset -a arch.xml -vp 1 --sb_location_pattern repeated_interval > sb.log 2>&1
      rm -f base.xml
    fi ) 9>$C/lock
fi
R=$W/runs/$N; rm -rf $R; mkdir -p $R; cd $R
$VPR $C/arch.xml $B --route_chan_width $CW --read_rr_graph $C/rr3d.xml --seed $SD \
  --timing_report_detail detailed --timing_report_npaths 1 \
  $( [ -f $C/pdl.bin ] && echo --read_placement_delay_lookup $C/pdl.bin || echo --write_placement_delay_lookup $C/pdl.bin ) \
  $X > vpr_stdout.log 2> time.log
echo "$N $(grep -m1 'Final critical path' vpr_stdout.log)"
