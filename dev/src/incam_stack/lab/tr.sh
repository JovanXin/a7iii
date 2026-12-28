# tr.sh FILE SECS KEYS... : command/event trace of my camera into FILE, then only the commands (no events) and picture events are shown
. /private/tmp/claude-501/s/658422414494/scratchpad/incam/env.sh
F=$1; N=$2; shift 2
(cd $L; $PY tools/cmdw.py incam 5564 $N --ev -- "$@" > $F 2>&1)
