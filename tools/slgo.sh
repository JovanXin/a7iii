#!/bin/zsh
# slgo.sh NAME PORT DIALKEY CFG CFG4 SECONDS OUT [KEYS_BEFORE...] [/ KEYS_AFTER...] : from snapshot slfix: turn the dial, set Shot Lab's options, press the
# shutter (not with a leading "-" in KEYS_AFTER), press KEYS_AFTER, wait, show log + pictures (idle | after)
SP=/Users/jovanxin/a7iii-lab; cd $SP; R=$1; PORT=$2; D=$3; C0=$4; C4=$5; SEC=$6; OUT=$7; shift 7
B=(); A=(); X=0; for k in $@; do if [[ $k == / ]]; then X=1; elif (( X )); then A+=($k); else B+=($k); fi; done
E() { re_venv/bin/python -u tools/emu.py -r $R "$@" }
E hmp 'loadvm slfix' >/dev/null; E hmp cont >/dev/null; sleep 1
E key $D wait:2.5 $B wait:0.5
re_venv/bin/python -u tools/slstate.py $R $PORT cfg=$C0 cfg+4=$C4 >/dev/null
E key s:400 wait:1.5; E shot t/${OUT}_0.png >/dev/null
if [[ $A[1] == - ]]; then shift A; else E key spc:250; fi
[[ -n $A ]] && { E key $A; E shot t/${OUT}_2.png >/dev/null }
sleep $SEC
E sh 'cat /tmp_bt/mods/shot_lab.log' 15 | sed -n '6,90p' | grep -v '^exit'; E shot t/${OUT}_1.png >/dev/null; E sheet t/$OUT.png t/${OUT}_0.png t/${OUT}_1.png
