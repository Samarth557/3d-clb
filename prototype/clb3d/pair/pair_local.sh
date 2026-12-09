#!/bin/bash
# pair_local.sh DESIGN TAG "pair.py options" : steps 1-2 of half-cluster pairing in the local flow.
# Writes /home/user/work/pair/DESIGN_TAG.net (h3d netlist) for run.sh ... --net_file X --place --route.
set -e
W=/home/user/work; P=/home/user/3d-clb/prototype/clb3d/pair; VPR=/home/user/3d-clb/build/vpr/vpr
d=$1; tag=$2; opts=$3
mkdir -p $W/pair/$d && cd $W/pair/$d
[ -f $W/archs/clb3d_h3dhci.xml ] || python3 $P/make_half_arch.py $W/archs/clb3d_h3daci.xml $W/archs/clb3d_stage1aci.xml $W/archs/clb3d_h3dhci.xml
[ -f h3dh100.xml ] || python3 $W/tools/prep_arch.py $W/archs/clb3d_h3dhci.xml h3dh100.xml 100
if [ ! -f crit.tsv ]; then
  $VPR h3dh100.xml $W/synth/${d}_s20r.blif --pack --pack_die_budget on --pack_die_soft_weight 0 --pack_die_hard_weight 0 \
       --pack_criticality_file crit.tsv > pack.log 2>&1
fi
python3 $P/pair.py ${d}_s20r.net crit.tsv $W/pair/${d}_$tag.net $opts
