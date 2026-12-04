#!/bin/bash
# clb3d stress test parts 2 and 3, queued in one go (~15 h). Run inside tmux:
#   tmux new -s clb3d 'bash ~/queue_part23.sh 2>&1 | tee ~/clb3d/queue.log'
# Every step skips runs that already finished, so after a stop just start it again.
# All at the 137 ps crossing, 3D SB 66%. Configs: sb66 (stock), pins3d (control: stock CLB,
# pins reach both dies), split (Ryu), v1 (4-wire bundle) and v1_b0 (no bundle).
set -u
cd ~
curl -fsSLO https://raw.githubusercontent.com/Samarth557/3d-clb/clb3d/prototype/clb3d/step1_vm.sh
A="sb66 pins3d split v1"
export XING=137 BUNDLES="0 4"

echo "##### control: pins3d on spmv, CW300, 3 seeds"
SEEDS="1 2 3" ARCHS="$A" bash step1_vm.sh check

echo "##### part 2a/2b: congestion on spmv, 100x100 grid, CW150 then CW100, 3 seeds"
for cw in 150 100; do CW=$cw SEEDS="1 2 3" ARCHS="$A" bash step1_vm.sh check; done

echo "##### part 2c: denser 50x50 grid, CW300 then CW150, 3 seeds"
for cw in 300 150; do GRID=50 CW=$cw SEEDS="1 2 3" ARCHS="$A" bash step1_vm.sh check; done

echo "##### part 3a: all 11 ITD_quick designs, CW300, seed 1"
DESIGNS="attention_layer bwave_like.fixed.small conv_layer conv_layer_hls dnnweaver eltwise_layer reduction_layer robot_rl softmax spmv tpu_like.small.ws" \
  ARCHS="$A" bash step1_vm.sh check

echo "##### part 3b: 4 dense VTR designs named in advance, CW300, seed 1"
SET=VTR_benchmarks DESIGNS="bgm LU8PEEng stereovision2 mkDelayWorker32B" ARCHS="$A" bash step1_vm.sh check

echo "##### ALL DONE $(date)"
