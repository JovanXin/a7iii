# pc.sh 'LINE; LINE' : give lines to the probe and print its answers
. /private/tmp/claude-501/s/658422414494/scratchpad/incam/env.sh
E sh "rm -f /tmp_bt/pc.log; printf '$(echo $1 | sed 's/ *; */\\n/g')\\n' > /tmp_bt/pc.tmp; mv /tmp_bt/pc.tmp /tmp_bt/pc.cmd; sleep ${2:-3}; cat /tmp_bt/pc.log" 30 | grep -v '^exit'
