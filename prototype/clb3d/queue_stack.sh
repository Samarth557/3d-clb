#!/bin/bash
# clb3d stacking check on the VM: does the 3D CLB (h1p) keep stage1's delay over 3 seeds?
# s1in = stage1 with every CLB pin also reaching the other die (control for pin reach). Local 50x50 runs (5 designs x 3 seeds) gave s1in -1.7% CP / -10.9% WL vs stage1,
# and +0.8% CP / -7.7% WL with the inter-die input CB priced (_ci). This confirms it on all 14.
#   tmux new -s stack 'bash ~/queue_stack.sh 2>&1 | tee ~/clb3d/queue_stack.log'
# Restartable: finished runs are skipped. ~110 new runs (seed 1 of stage1/h1p exists from Round 4).
set -u
cd ~
curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/ccbdc0a8c600d6b1b626cee18e898008690bd1f0/prototype/clb3d/step1_vm.sh -o step1_vm.sh
export REV=ccbdc0a8c600d6b1b626cee18e898008690bd1f0
ITD="attention_layer bwave_like.fixed.small conv_layer conv_layer_hls dnnweaver eltwise_layer reduction_layer robot_rl softmax spmv tpu_like.small.ws"
VTR="bgm stereovision2 mkDelayWorker32B"
export XING=137 BUNDLES=4 SEEDS=1
echo "##### part 1: 3D CLB h1p vs stage1, 100x100, 3 seeds (Round 4 had 1 seed); s1in control seed 1"
export ARCHS="stage1 h1p" SEEDS="1 2 3"
DESIGNS="$ITD" bash step1_vm.sh check
SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check
export ARCHS="s1in" SEEDS=1
DESIGNS="$ITD" bash step1_vm.sh check
SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check
echo "##### part 2: inter-die input CB priced (_ci): stage1 h1p, seed 1"
export ARCHS="stage1 h1p" INDIE=1 SEEDS=1
DESIGNS="$ITD" bash step1_vm.sh check
SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check
unset INDIE
echo "##### part 3: s1in on 50x50 (no dnnweaver)"
export GRID=50 ARCHS="s1in"
DESIGNS="${ITD/dnnweaver /}" bash step1_vm.sh check
SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check
echo "##### ALL DONE $(date)"
