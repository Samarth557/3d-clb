#!/bin/bash
# clb3d VM, part 2 of the 3D arithmetic CLB run: the 4 designs whose adder-flow synthesis failed
# on the VM's yosys 0.45 (fixed: primitive renamed clb3d_adder, no internal $pos cell), then the
# full comparison and the critical-path breakdown for the designs h3d loses.
#   tmux new -s arith2 'bash ~/queue_arith2.sh 2>&1 | tee ~/clb3d/queue_arith2.log'
# Restartable (finished runs are skipped).
set -u
cd ~
REVX=e92ad5bdd85c1f89df16ae69b11a1dffa173122b
for f in step1_vm.sh vm_arith.py vm_ydebug.sh clb3d_cpbreak.py; do
  curl -fsSL https://raw.githubusercontent.com/Samarth557/3d-clb/$REVX/prototype/clb3d/$f -o ~/$f || { echo "STOP: download $f"; exit 1; }
done
cp ~/clb3d_cpbreak.py ~/clb3d/clb3d_cpbreak.py
export REV=$REVX XING=137 BUNDLES=4 ARITH=k16
echo "##### synthesis check on yosys 0.45 (should print exit=0 and adders>0 for all 5)"
bash step1_vm.sh report > /dev/null 2>&1   # fetches the fixed alu_chain.v / adder_bb.v / add_arith.py into ~/clb3d
bash ~/vm_ydebug.sh k16 2>&1 | grep "^=="
echo "##### h3d and stage1 with the adder flow (k16), missing designs, 100x100, 3 seeds"
DESIGNS="attention_layer" ARCHS="h3d stage1" SEEDS="1 2 3" bash step1_vm.sh check > /dev/null
SET=VTR_benchmarks DESIGNS="bgm stereovision2 mkDelayWorker32B" ARCHS="h3d stage1" SEEDS="1 2 3" bash step1_vm.sh check > /dev/null
echo "##### ALL DONE $(date)"
echo "##### comparison (paste from here)"
python3 ~/vm_arith.py
echo "##### critical-path breakdown"
cd ~/clb3d/logs
for d in softmax attention_layer dnnweaver conv_layer_hls; do
  echo "=== $d"
  python3 ~/clb3d/clb3d_cpbreak.py --xing-ns 0.137 stage1_${d}_cw300 stage1_${d}_cw300_s? h3d_${d}_cw300_x137 h3d_${d}_cw300_x137_s? \
     h3d_${d}_cw300_x137_ak16 h3d_${d}_cw300_x137_ak16_s? 2>/dev/null | tail -8
done
