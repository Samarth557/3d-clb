#!/bin/bash
# synth_k16r.sh DESIGN... : k16r adder rule (as ARITH=k16r on the VM), SEG 20 (h3d) and 10 (stage1)
cd /home/user/work/synth; export PATH=/home/user/work/bin:$PATH LZ=/home/user/LaZagna MINW=16 CMPLUT=1 NOCONST=1 REGIN=1 TAG=r
K=/home/user/3d-clb/vtr_flow/benchmarks/verilog
for d in $*; do t=$d; case $d in conv_layer_hls) t=top;; robot_rl) t=robot_maze;; stereovision2) t=sv_chip2_hierarchy_no_mem;; tpu_like.small.ws) t=top;; esac
  f=$(find $K -name "$d.v" | head -1)
  for s in 20 10; do echo "$d $f $t $s"; done; done | xargs -P ${P:-3} -L 1 bash /home/user/3d-clb/prototype/clb3d/arith/synth_arith.sh
