#!/bin/bash
# clb3d: last runs before RTL + delay model for V1. Run inside tmux:
#   tmux new -s clb3d 'bash ~/queue_final.sh 2>&1 | tee ~/clb3d/queue_final.log'
# Every step skips runs that already finished, so after a stop just start it again.
set -u
cd ~
curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/ed52db88022bd963b1dfa2b75ba0a8b5709aa93e/prototype/clb3d/step1_vm.sh -o step1_vm.sh
ITD="attention_layer bwave_like.fixed.small conv_layer conv_layer_hls dnnweaver eltwise_layer reduction_layer robot_rl softmax spmv tpu_like.small.ws"
VTR="bgm stereovision2 mkDelayWorker32B"

echo "##### inter-die input switch in the 3D SB template (free input crossing?)"
grep -n "inter_die\|inter_layer" ~/LaZagna_split/arch_files/templates/dsp_bram/vtr_arch_dsp_bram.xml | head

echo "##### 1: seeds 2 and 3, sb66 / pins3d / v1, 137 ps, CW300"
export XING=137 BUNDLES=4 SEEDS="2 3" ARCHS="sb66 pins3d v1"
DESIGNS="$ITD" bash step1_vm.sh check
SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check

echo "##### 2: v1 at 549 ps (pessimistic crossing), seed 1, CW300"
export XING=549 SEEDS=1 ARCHS=v1
DESIGNS="$ITD" bash step1_vm.sh check
SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check

echo "##### 3: crossing-delay sweep for v1 (where 3D stops paying off): 300 and 800 ps, seed 1, CW300"
for x in 300 800; do
  export XING=$x SEEDS=1 ARCHS=v1
  DESIGNS="$ITD" bash step1_vm.sh check
  SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check
done

echo "##### ALL DONE $(date)"
