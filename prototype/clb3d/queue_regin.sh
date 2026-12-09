#!/bin/bash
# clb3d on the VM: 3D arithmetic CLB with the refined adder rule "k16r".
#   k16 put every add of >= 16 bits on the chain. bgm lost 13% because a rounding "+1" in the middle of
#   its float multiplier went on the chain. k16r keeps adds with a constant operand in LUTs, unless the
#   add is fed straight from a flip-flop (counters, which do gain from the chain).
#   Local 50x50, 5 designs x 3 seeds: bgm -6% vs k16, robot_rl unchanged; h3d+k16r -8.8% vs stage1.
# Designs with no constant-operand adds give the same netlist as k16, so their k16r runs should match k16.
# At the end: hop-by-hop dump of the critical paths that lose to die changes (softmax, attention_layer,
# conv_layer_hls), for the die-aware packing fix.
#   tmux new -s regin 'bash ~/queue_regin.sh 2>&1 | tee ~/clb3d/queue_regin.log'
# Restartable (finished runs are skipped). About 84 runs, ~12 h.
set -u
cd ~
REVX=5da70bd8a54648712f7c4d52849568d73e45d314
for f in step1_vm.sh vm_arith.py vm_xdie.py; do
  curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/$REVX/prototype/clb3d/$f -o ~/$f || { echo "STOP: download $f"; exit 1; }
done
export REV=$REVX XING=137 BUNDLES=4
ITD="attention_layer bwave_like.fixed.small conv_layer conv_layer_hls dnnweaver eltwise_layer reduction_layer robot_rl softmax spmv tpu_like.small.ws"
VTR="bgm stereovision2 mkDelayWorker32B"
go() { DESIGNS="$ITD" bash step1_vm.sh check > /dev/null; SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check > /dev/null; }
echo "##### h3d and stage1 with adder rule k16r, 100x100, 3 seeds  $(date)"
ARITH=k16r ARCHS="h3d stage1" SEEDS="1 2 3" go
echo "##### ALL DONE $(date)"
echo "##### comparison (paste from here)"
python3 ~/vm_arith.py
echo "##### critical-path hops (die changes)"
cd ~/clb3d/logs
for d in softmax attention_layer conv_layer_hls; do
  python3 ~/vm_xdie.py stage1_${d}_cw300 h3d_${d}_cw300_x137 h3d_${d}_cw300_x137_ak16r 2>&1
done
