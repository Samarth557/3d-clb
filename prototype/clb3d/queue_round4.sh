#!/bin/bash
# clb3d Round 4: heterogeneous layouts with V1, before RTL. Run after queue_final.sh finishes:
#   tmux new -s clb3d 'bash ~/queue_round4.sh 2>&1 | tee ~/clb3d/queue_round4.log'
# Every step skips runs that already finished, so after a stop just start it again.
#   h1     V1 + all DSP/memory on die 1 (2x density) over plain 10-FLE CLBs
#   h0     control: V1 + hard blocks split over both dies, each over/under a plain CLB
#   h1d    h1 with the layered DSP (2-die DSP: input regs + multiplier on die 0, output regs on die 1)
#   v1p    v1 whose bundle can also carry a raw input pin (no LUT-as-wire detour across dies)
#   h1p    h1 with the v1p CLB
#   stage1 our Stage 1 hetero arch (stock CLB), rerun on this VPR
# sb66 and homogeneous v1 come from the final queue. h1/h0 pack with
# --balance_block_type_utilization on, so the plain CLBs under/over hard blocks get used.
# Part 2: sensitivity check (agreed with S): inter-die input CB at LaZagna's 245 ps
# ipin_inter_layer_cblock instead of the free 106 ps ipin_cblock, for sb66 / pins3d / v1 (_ci).
set -u
cd ~
curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/db5130d15af54cc8c477460b3d38737073b3cb5f/prototype/clb3d/step1_vm.sh -o step1_vm.sh
export REV=db5130d15af54cc8c477460b3d38737073b3cb5f
ITD="attention_layer bwave_like.fixed.small conv_layer conv_layer_hls dnnweaver eltwise_layer reduction_layer robot_rl softmax spmv tpu_like.small.ws"
VTR="bgm stereovision2 mkDelayWorker32B"
export XING=137 BUNDLES=4 SEEDS=1 ARCHS="v1p h1p h1 h0 h1d stage1"
DESIGNS="$ITD" bash step1_vm.sh check
SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check
echo "##### part 2: inter-die input CB sensitivity (_ci)"
export ARCHS="sb66 pins3d v1" INDIE=1
DESIGNS="$ITD" bash step1_vm.sh check
SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check

echo "##### part 3: final candidates on the denser 50x50 grid (dnnweaver does not fit)"
unset INDIE
export GRID=50 ARCHS="sb66 stage1 h1 h1p"
DESIGNS="${ITD/dnnweaver /}" bash step1_vm.sh check
SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check

echo "##### ALL DONE $(date)"
