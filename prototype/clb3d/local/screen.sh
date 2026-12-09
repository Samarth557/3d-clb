#!/bin/bash
# screen.sh TODOFILE : lines "NAME ARCH BLIF SEED [vpr opts]" ; 3 workers, 50x50 CW300
cd /home/user/work; Q=$1
worker() { while true; do
  line=$(flock $Q bash -c "l=\$(head -1 $Q); sed -i 1d $Q; echo \"\$l\"")
  [ -z "$line" ] && break; set -- $line; n=$1; a=$2; b=$3; s=$4; g=$5; shift 5
  grep -qs "Final critical path" runs/$n/vpr_stdout.log && continue
  ./run.sh $n archs/clb3d_$a.xml synth/$b.blif $g 300 $s "$@"
done; }
for i in 1 2 3; do worker & sleep 1; done; wait; echo ALLDONE
