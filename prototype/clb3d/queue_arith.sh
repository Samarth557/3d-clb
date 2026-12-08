#!/bin/bash
# clb3d on the VM: the 3D arithmetic CLB (adder + carry chain, 20 bits through both dies).
#   h3d  ARITH=k16: all-3D fabric (v1p CLB + layered DSP + 2-die memory) with a hard adder per
#        logic element; synthesis puts adds of >= 16 bits on the chain, comparators stay LUT trees
#   stage1 ARITH=k16: same adder flow on the 2D CLB (10-bit chain), the fair 2D pairing
#   h3d  ARITH=k32 (seed 1): the same with a 32-bit threshold, sensitivity check
# Already on the VM from queue_stack.sh (same VPR, 100x100, 3 seeds): h3d, stage1, sb66 without adders.
# Local 50x50, 5 designs x 3 seeds, CP vs stage1: h3d+k16 -8.3%, h3d+k32 -7.4%, h3d -2.7%.
#   tmux new -s arith 'bash ~/queue_arith.sh 2>&1 | tee ~/clb3d/queue_arith.log'
# Restartable (finished runs are skipped). Then: python3 ~/vm_arith.py
set -u
cd ~
REVX=0cf28e4f8988fd1f7942d39c5de7ece58b80235b
curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/$REVX/prototype/clb3d/step1_vm.sh -o step1_vm.sh
curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/$REVX/prototype/clb3d/vm_arith.py -o vm_arith.py
export REV=$REVX
ITD="attention_layer bwave_like.fixed.small conv_layer conv_layer_hls dnnweaver eltwise_layer reduction_layer robot_rl softmax spmv tpu_like.small.ws"
VTR="bgm stereovision2 mkDelayWorker32B"
go() { DESIGNS="$ITD" bash step1_vm.sh check; SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check; }
export XING=137 BUNDLES=4
echo "##### part 1: h3d and stage1 with the adder flow (k16), 100x100, 3 seeds"
ARITH=k16 ARCHS="h3d stage1" SEEDS="1 2 3" go
echo "##### part 2: h3d with a 32-bit chain threshold, seed 1"
ARITH=k32 ARCHS="h3d" SEEDS=1 go
echo "##### ALL DONE $(date)"
python3 ~/vm_arith.py
