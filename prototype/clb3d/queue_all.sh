#!/bin/bash
# clb3d on the VM: everything for the h3d die zigzag in ONE run (adder rule k16r, 14 designs x 3 seeds each).
#   Why: h3d's critical paths change die 4-11 times (+137 ps each); the die of each LUT is fixed when the packer
#   puts it in half 0 (die 0) or half 1 (die 1). Two fixes, alone and together:
#   - die budget (die_budget.patch, DIEB=on): packer prefers the half on the same die as a LUT's critical
#     neighbours, and refuses crossings the slack budget can't pay for.
#   - layer pass (LP=1): after packing, move/swap LUTs between the two halves of each cluster so critical
#     connections stay on one die (crit^8 + budget flag weights; halves stay legal). Then stock place+route.
#   Local screen (3 designs x 3 seeds): budget -2.5% CP vs h3d, layer pass -4.0%, budget + layer pass -4.7%.
#   Baselines (h3d_ak16r, stage1_ak16r, stage1, sb66) are the runs already on the VM (queue_regin / queue_stack).
# Order: build (~30-60 min), budget + layer pass, layer pass, budget alone. ~154 runs, about a day.
# Partial results any time: python3 ~/vm_arith.py
#   tmux new -s all 'bash ~/queue_all.sh 2>&1 | tee ~/clb3d/queue_all.log'
# Restartable (finished runs and finished layer passes are skipped). Rerun 2026-12-10: LP pack/route net-name fix.
set -u
cd ~
REVX=d7b595d03e3d2201c14b44c1269a4f6e05c4ecb0
for f in step1_vm.sh vm_arith.py vm_xdie.py; do
  curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/$REVX/prototype/clb3d/$f -o ~/$f || { echo "STOP: download $f"; exit 1; }
done
export REV=$REVX XING=137 BUNDLES=4
echo "##### input-pin die crossing switch in the VM template (expect ipin_inter_layer_cblock = priced):"
grep -o 'input_inter_die_switch_name="[^"]*"' ~/LaZagna_split/arch_files/templates/dsp_bram/vtr_arch_dsp_bram.xml
echo "##### build $(date)"
bash step1_vm.sh dieb || exit 1
ITD="attention_layer bwave_like.fixed.small conv_layer conv_layer_hls dnnweaver eltwise_layer reduction_layer robot_rl softmax spmv tpu_like.small.ws"
VTR="bgm stereovision2 mkDelayWorker32B"
go() { DESIGNS="$ITD" bash step1_vm.sh check > /dev/null; SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check > /dev/null; }
echo "##### h3d k16r + die budget + layer pass, 100x100, 3 seeds  $(date)"
DIEB=on LP=1 ARITH=k16r ARCHS=h3d SEEDS="1 2 3" go
echo "##### h3d k16r + layer pass, 100x100, 3 seeds  $(date)"
LP=1 ARITH=k16r ARCHS=h3d SEEDS="1 2 3" go
echo "##### h3d k16r + die budget, 100x100, 3 seeds  $(date)"
DIEB=on ARITH=k16r ARCHS=h3d SEEDS="1 2 3" go
echo "##### ALL DONE $(date)"
echo "##### comparison (paste from here)"
python3 ~/vm_arith.py 2>&1 | grep -A1 -E "_db|_lp|h3d_ak16r +vs stage1"
echo "##### layer pass summary per design"
for f in ~/clb3d/lp/*/pass.log; do echo "$(basename $(dirname $f)): $(tail -1 $f | sed 's/h3d_layer_pass: //')"; done
echo "##### packing die crossings (seed 1)"
cd ~/clb3d/logs
for d in */; do d=${d%/}; case $d in h3d_*_ak16r_db*|h3d_*_ak16r_lpk) ;; *) continue;; esac
  echo "$d: $(cat $d/*.log 2>/dev/null | grep -m1 -E '^Die crossings after packing' | sed 's/Die crossings after packing: //')"
done
echo "##### critical-path hops (die changes)"
for d in softmax attention_layer conv_layer_hls; do
  python3 ~/vm_xdie.py h3d_${d}_cw300_x137_ak16r h3d_${d}_cw300_x137_ak16r_db h3d_${d}_cw300_x137_ak16r_lp h3d_${d}_cw300_x137_ak16r_db_lp 2>&1 | grep -E "^==|paid"
done
