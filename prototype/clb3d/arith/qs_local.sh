#!/bin/bash
# qs.sh TAG "archs" "designs" "seeds" WAITFILE : generic local screen at 50x50 CW300.
# design entries are blif names in synth/ ; run name = ${arch}_${design}_g50[_sN]
# one warm-up job per arch first (builds rrg + placement delay lookup without races), then 3 workers.
cd /home/user/work; T=$1; A=$2; D=$3; S=$4; W=$5
[ -n "$W" ] && while ! grep -q ALLDONE "$W" 2>/dev/null; do sleep 30; done
Q=runs/$T.todo; O=runs/$T.out; : > $Q
d1=${D%% *}
printf '%s\n' $A | xargs -P 3 -I{} bash -c "./run.sh {}_${d1}_g50 archs/clb3d_{}.xml synth/$d1.blif 50 300 1 >> $O 2>&1"
for s in $S; do for d in $D; do for a in $A; do
  n=${a}_${d}_g50; [ $s != 1 ] && n=${n}_s$s
  grep -qs "Final critical path" runs/$n/vpr_stdout.log && continue
  echo "$n $a $d $s" >> $Q
done; done; done
worker() { while true; do
  line=$(flock $Q bash -c "l=\$(head -1 $Q); sed -i 1d $Q; echo \"\$l\"")
  [ -z "$line" ] && break; set -- $line
  ./run.sh $1 archs/clb3d_$2.xml synth/$3.blif 50 300 $4 >> $O 2>&1
done; }
for i in 1 2 3; do worker & sleep 2; done; wait; echo ALLDONE >> $O
