#!/bin/zsh
# slon.sh NAME PORT [PAGES_RIGHT DOWN] : in a camera from cam.sh (MODS tab open) switch Shot Lab ON, clear the lens rule, save snapshot "slfix"
SP=/Users/jovanxin/a7iii-lab; R=$1; PORT=$2; RIGHT=${3:-1}; DOWN=${4:-5}
E() { $SP/re_venv/bin/python -u $SP/tools/emu.py -r $R "$@" }
k=(); for i in {1..$RIGHT}; do k+=(right wait:0.8); done; for ((i=0;i<DOWN;i++)); do k+=(down wait:0.4); done
E key $k wait:0.4 ret wait:1.2 ret wait:1.2; E shot $SP/emu/$R/on1.png >/dev/null; E key m wait:1.5; E shot $SP/emu/$R/on2.png >/dev/null
E sheet $SP/emu/$R/on.png $SP/emu/$R/on1.png $SP/emu/$R/on2.png
E key s:400 wait:6; $SP/re_venv/bin/python $SP/tools/lensfix.py $R $PORT | tail -2
E hmp 'savevm slfix'; E sh 'cat /tmp_bt/mods/shot_lab.log' 15 | head -8
