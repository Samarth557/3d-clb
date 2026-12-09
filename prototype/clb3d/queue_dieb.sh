#!/bin/bash
# clb3d on the VM: die-aware packing with a slack budget for the 3D arithmetic CLB h3d (adder rule k16r).
#   Why: on the VM, h3d's critical paths change die 5-10 times (each change +137 ps), stage1's never.
#   The die of every LUT in h3d is fixed by the packer (half 0 = die 0, half 1 = die 1), and stock VPR
#   picks between the two halves arbitrarily. die_budget.patch makes that choice die-aware:
#     budget  = (packer slack, relative to the worst path) / (connections on the longest path through it)
#     a connection may cross dies only if budget >= margin x crossing delay (scaled to the packer's units)
#     cost of a primitive = stock cost + soft x criticality per crossing + 100 per crossing the budget forbids
#   Single-die clusters (stage1, sb66) pack exactly as before; with the option off, VPR is unchanged.
# Steps: (1) apply die_budget.patch to ~/LaZagna_split's VPR and rebuild (~30-60 min);
#        (2) h3d + k16r with the budget (DIEB=on) and with the soft pull only (DIEB=soft), 14 designs x 3 seeds;
#        (3) comparison against the existing h3d_ak16r / stage1_ak16r / stage1 / sb66 runs, and the
#            hop-by-hop critical paths of softmax, attention_layer, conv_layer_hls.
#   tmux new -s dieb 'bash ~/queue_dieb.sh 2>&1 | tee ~/clb3d/queue_dieb.log'
# Restartable (finished runs are skipped). About 84 runs, ~12 h after the build.
set -u
cd ~
REVX=c06234d173435814e005852b3dbc031bce2a8c9a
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
echo "##### h3d k16r + die budget, 100x100, 3 seeds  $(date)"
DIEB=on ARITH=k16r ARCHS=h3d SEEDS="1 2 3" go
echo "##### h3d k16r + soft die pull only, 100x100, 3 seeds  $(date)"
DIEB=soft ARITH=k16r ARCHS=h3d SEEDS="1 2 3" go
echo "##### ALL DONE $(date)"
echo "##### comparison (paste from here)"
python3 ~/vm_arith.py 2>&1 | grep -A1 "_db"
echo "##### packing die crossings (seed 1)"
cd ~/clb3d/logs
for d in */; do d=${d%/}; case $d in h3d_*_ak16r_db*) ;; *) continue;; esac; case $d in *_s[23]) continue;; esac
  echo "$d: $(cat $d/*.log 2>/dev/null | grep -m1 -E '^Die crossings after packing' | sed 's/Die crossings after packing: //')"
done
echo "##### critical-path hops (die changes)"
for d in softmax attention_layer conv_layer_hls; do
  python3 ~/vm_xdie.py h3d_${d}_cw300_x137_ak16r h3d_${d}_cw300_x137_ak16r_db h3d_${d}_cw300_x137_ak16r_dbs 2>&1 | grep -E "^==|paid"
done
