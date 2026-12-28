#!/bin/zsh
# zsh tools/heavy.sh afboxes zsh dev/port/afboxes/probe/run_probe.sh [photo|movie]
# Takes a bare virtual camera, looks (reads only), gives it back and removes its disk copy. Needs 10,400 MB of free disk (the lab's 10 GB + 400 MB).
L=/Users/jovanxin/a7iii-lab; O=$L/dev/port/afboxes/probe/out; mkdir -p $O
f=$(df -m $L | tail -1 | awk '{print $4}'); (( f >= 10400 )) || { echo "only $f MB free, not started"; exit 75; }
zsh $L/tools/cam.sh take afboxes --bare > $O/take.txt 2>&1; tail -2 $O/take.txt
$L/re_venv/bin/python -u $L/dev/port/afboxes/probe/vcam_probe.py afboxes $O ${1:-photo} 2>&1 | tee $O/probe_${1:-photo}.txt | tail -40
zsh $L/tools/cam.sh free afboxes && rm -rf $L/emu/afboxes
