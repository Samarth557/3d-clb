#!/bin/bash
# clb3d on the VM: clean head-to-head for the final report. Every config runs in this one queue, on the same VPR
# binary (~/LaZagna_split, die_budget.patch build) with the same physical settings: LaZagna 3D SB 66% (subset,
# repeated_interval), 100x100 grid, CW300, delay ratio 0.739 (LaZagna update_arch_delay), 137 ps die crossing inside
# the 3D CLBs, priced input-pin crossing (VM template), 14 designs (11 ITD_quick + 3 VTR) x seeds 1, 2, 3.
# All runs are new (names end in _hh), so no result is borrowed from an older queue or binary.
#   h3d_ak16r_lp   our final design: 3D arithmetic CLB h3d + adder flow k16r + layer pass
#   h3d_ak16r      the same without the layer pass (shows what the pass adds)
#   split_ak16r    the split CLB we forked, with the same adder flow and a 20-bit chain crossing dies like ours
#                  (shows what our block adds when both get the same synthesis)
#   split          the split CLB as forked (stock synthesis, no carry chain)
#   sb66           stock LaZagna 3D (2D CLB, 3D SB 66%)
#   tmux new -s h2h 'bash ~/queue_h2h.sh 2>&1 | tee ~/clb3d/queue_h2h.log'
# Restartable (finished runs are skipped). About 224 runs, ~26 h. Partial results any time: python3 ~/vm_h2h.py
set -u
cd ~
REVX=7678fe964467cc5712cc1bc6321650a1ae9ef415
for f in step1_vm.sh vm_h2h.py; do
  curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/$REVX/prototype/clb3d/$f -o ~/$f || { echo "STOP: download $f"; exit 1; }
done
export REV=$REVX XING=137 BUNDLES=4 TAG=_hh SEEDS="1 2 3"
echo "##### settings check"
grep -o 'input_inter_die_switch_name="[^"]*"' ~/LaZagna_split/arch_files/templates/dsp_bram/vtr_arch_dsp_bram.xml
md5sum ~/LaZagna_split/OpenFPGA/build/vtr-verilog-to-routing/vpr/vpr
echo "##### build check $(date)"
bash step1_vm.sh dieb || exit 1
ITD="attention_layer bwave_like.fixed.small conv_layer conv_layer_hls dnnweaver eltwise_layer reduction_layer robot_rl softmax spmv tpu_like.small.ws"
VTR="bgm stereovision2 mkDelayWorker32B"
go() { DESIGNS="$ITD" bash step1_vm.sh check > /dev/null; SET=VTR_benchmarks DESIGNS="$VTR" bash step1_vm.sh check > /dev/null; }
echo "##### 1/5 h3d + k16r + layer pass (final design)  $(date)"; LP=1 ARITH=k16r ARCHS=h3d go
echo "##### 2/5 split + k16r  $(date)";                  ARITH=k16r ARCHS=split go
echo "##### 3/5 split as forked  $(date)";               ARCHS=split go
echo "##### 4/5 sb66  $(date)";                          ARCHS=sb66 go
echo "##### 5/5 h3d + k16r, no layer pass  $(date)";     ARITH=k16r ARCHS=h3d go
echo "##### ALL DONE $(date)"
echo "##### head-to-head (paste from here)"
python3 ~/vm_h2h.py
