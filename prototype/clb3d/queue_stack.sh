#!/bin/bash
# clb3d on the VM: does an all-3D hetero fabric keep stage1's hard-block delay gain?
#   h3d   v1p 3D CLB everywhere + layered DSP + 2-die memory, no 2D CLB (lead candidate)
#   h1p   v1p 3D CLB + DSP/mem on die 1 over plain clb2d (Round 4 pick)
#   s1in  stage1 with every CLB pin reaching both dies (pin-reach control)
# Local 50x50, 5 designs x 3 seeds, vs stage1: h3d -2.7% CP (+-1.7) / -7.6% WL; h1p +0.5% / -6.5%.
#   tmux new -s stack 'bash ~/queue_stack.sh 2>&1 | tee ~/clb3d/queue_stack.log'
# Restartable (finished runs are skipped). Most important parts first.
set -u
cd ~
curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/7f3665d5e70400f3ddccf801415b114b421121a9/prototype/clb3d/step1_vm.sh -o step1_vm.sh
export REV=7f3665d5e70400f3ddccf801415b114b421121a9
ITD="attention_layer bwave_like.fixed.small conv_layer conv_layer_hls dnnweaver eltwise_layer reduction_layer robot_rl softmax spmv tpu_like.small.ws"
VTR="bgm stereovision2 mkDelayWorker32B"
go() { DESIGNS="$ITD" bash step1_vm.sh check; SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check; }
export XING=137 BUNDLES=4
echo "##### part 1: h3d vs stage1, 100x100, 3 seeds"
ARCHS="stage1 h3d" SEEDS="1 2 3" go
echo "##### part 2: inter-die input CB priced (_ci), seed 1"
ARCHS="stage1 h3d" SEEDS=1 INDIE=1 go
echo "##### part 3: h1p seeds 2-3, s1in control"
ARCHS="h1p" SEEDS="1 2 3" go
ARCHS="s1in" SEEDS=1 go
echo "##### part 4: 50x50 (no dnnweaver)"
ITD="${ITD/dnnweaver /}"
GRID=50 ARCHS="h3d s1in" SEEDS=1 go
echo "##### ALL DONE $(date)"
