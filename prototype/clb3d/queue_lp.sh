#!/bin/bash
# clb3d on the VM: layer pass for the 3D arithmetic CLB h3d (adder rule k16r).
#   Why: h3d's critical paths change die 4-11 times; the die of each LUT is fixed when the packer puts it
#   in half 0 (die 0) or half 1 (die 1), and placement can't change it. The layer pass runs after packing:
#   inside each cluster it moves/swaps LUTs between the two halves so that critical connections stay on one
#   die (weights = packer criticality^8 + 1 for budget-tight connections), keeping every half legal
#   (<=10 LUTs, <=40 inputs, <=4 bundle wires). Then VPR places and routes that netlist.
#   Local screen (3 designs x 3 seeds, priced input crossing): pass -4.0% CP vs h3d, pass on top of the
#   die budget -4.7% (and ahead of stage1 on all 3 designs).
# Steps: (1) rebuild VPR with the current die_budget.patch (it now writes the budget column the pass reads);
#        (2) h3d k16r + layer pass (LP=1), 14 designs x 3 seeds;
#        (3) h3d k16r + die budget + layer pass (DIEB=on LP=1), 14 designs x 3 seeds;
#        (4) comparison against the earlier h3d_ak16r / _db / stage1 runs, and critical-path die changes.
#   tmux new -s lp 'bash ~/queue_lp.sh 2>&1 | tee ~/clb3d/queue_lp.log'
# Restartable (finished runs and finished layer passes are skipped). About 112 runs (~16 h) after the build.
set -u
cd ~
REVX=c763e821a6a0deab4580b3fe5e516f3fe0b456ef
for f in step1_vm.sh vm_arith.py vm_xdie.py; do
  curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/$REVX/prototype/clb3d/$f -o ~/$f || { echo "STOP: download $f"; exit 1; }
done
export REV=$REVX XING=137 BUNDLES=4
echo "##### build $(date)"
bash step1_vm.sh dieb || exit 1
ITD="attention_layer bwave_like.fixed.small conv_layer conv_layer_hls dnnweaver eltwise_layer reduction_layer robot_rl softmax spmv tpu_like.small.ws"
VTR="bgm stereovision2 mkDelayWorker32B"
go() { DESIGNS="$ITD" bash step1_vm.sh check > /dev/null; SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check > /dev/null; }
echo "##### h3d k16r + layer pass, 100x100, 3 seeds  $(date)"
LP=1 ARITH=k16r ARCHS=h3d SEEDS="1 2 3" go
echo "##### h3d k16r + die budget + layer pass, 100x100, 3 seeds  $(date)"
DIEB=on LP=1 ARITH=k16r ARCHS=h3d SEEDS="1 2 3" go
echo "##### ALL DONE $(date)"
echo "##### comparison (paste from here)"
python3 ~/vm_arith.py 2>&1 | grep -A1 "_lp"
echo "##### layer pass summary per design"
for f in ~/clb3d/lp/*/pass.log; do echo "$(basename $(dirname $f)): $(tail -1 $f | sed 's/h3d_layer_pass: //')"; done
echo "##### critical-path hops (die changes)"
for d in softmax attention_layer conv_layer_hls; do
  python3 ~/vm_xdie.py h3d_${d}_cw300_x137_ak16r h3d_${d}_cw300_x137_ak16r_lp h3d_${d}_cw300_x137_ak16r_db_lp 2>&1 | grep -E "^==|paid"
done
