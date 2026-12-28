# shot.sh FILE [SECS] [KEYS] : one full press with a trace; prints the picture events only
. /private/tmp/claude-501/s/658422414494/scratchpad/incam/env.sh
F=$1; N=${2:-45}; shift 2 2>/dev/null; zsh $S/tr.sh $F $N ${@:-spc:1500}
grep -E 'EVENT 310085(00|01|02|03|0b|e4|99|1e|1f|2b|2c|2d|39|50|51|52|53|5f|60)|3100861[258]|37001002|15010032|15010031|EVENT 3100861' $F | awk '{print $1, $3, $6}' 
