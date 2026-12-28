# pt.sh FILE SECS 'PROBE LINES (; separated)' KEYS... : run the trace, hand lines to the probe 4 s after the start, press keys (after the wait given by the caller)
. /private/tmp/claude-501/s/658422414494/scratchpad/incam/env.sh
F=$1; N=$2; C=$3; shift 3
(cd $L; $PY tools/cmdw.py incam 5564 $N --ev -- wait:1 "$@" > $F 2>&1) &
sleep 5
E sh "rm -f /tmp_bt/pc.log; for l in $(echo $C | sed 's/;/ /g;s/\([^ ]*\)/\1/g' >/dev/null) x; do :; done; printf '$(echo $C | sed 's/ *; */\\n/g')\\n' > /tmp_bt/pc.tmp; mv /tmp_bt/pc.tmp /tmp_bt/pc.cmd" 25 >/dev/null
wait
E sh 'cat /tmp_bt/pc.log' 20
