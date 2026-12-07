#!/bin/bash
# qa.sh: arith screen. warm up rrg+pdl per arch (t2), then 5 designs x 6 archs x 3 seeds at 50x50 CW300
cd /home/user/work
A="sb66a stage1a h3da sb66ac stage1ac h3dac"; D="robot_rl softmax spmv stereovision2 bgm"
seg() { case $1 in *c) echo 1000;; h3da) echo 20;; *) echo 10;; esac; }
for a in $A; do echo "warm_$a $a arith/t2_s$(seg $a).blif"; done | xargs -P 3 -L 1 bash -c './run.sh arithw_$0 archs/clb3d_$1.xml $2 50 300 1 >> runs/qa.out 2>&1'
: > runs/qa.todo
for s in 1 2 3; do for d in $D; do for a in $A; do
  n=${a}_${d}_g50; [ $s != 1 ] && n=${n}_s$s
  grep -qs "Final critical path" runs/$n/vpr_stdout.log && continue
  echo "$n $a ${d}_s$(seg $a) $s" >> runs/qa.todo
done; done; done
worker() { while true; do
  line=$(flock runs/qa.todo bash -c 'l=$(head -1 runs/qa.todo); sed -i 1d runs/qa.todo; echo "$l"')
  [ -z "$line" ] && break; set -- $line
  ./run.sh $1 archs/clb3d_$2.xml synth/$3.blif 50 300 $4 >> runs/qa.out 2>&1
done; }
for i in 1 2 3; do worker & sleep 2; done; wait; echo ALLDONE >> runs/qa.out
