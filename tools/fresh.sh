#!/bin/zsh
# fresh.sh RUN : fresh virtual camera from the saved one, load the Shot Lab pack, switch Shot Lab on, clear the lens rule, snapshot "slfix"
SP=/Users/jovanxin/a7iii-lab; R=$1; PORT=${2:-5545}
E() { $SP/re_venv/bin/python -u $SP/tools/emu.py -r $R "$@" }
rm -rf $SP/emu/$R; mkdir -p $SP/emu/$R; cp -c $SP/emu/ready_photo.qcow2 $SP/emu/$R/ov.qcow2
E boot STILL_CAPTURE=1 ZMA1_STARTUP=1 ZMA1_JPEG_FILL=1 ZMA1_JPEG_DECODE=1 CAIF_CAPTURE_SYNC=1 DFS_CONTROL=1 SHUTTER_EDGE_IRQ=1 MOVIE_CODEC_HLE=1 CODEC_LIMITS=1 SD_SLOT=empty EMOUNT_LENS=fe50f18 overlay=$SP/emu/$R/ov.qcow2 loadvm=ready 'extra=-global cxd90045-campig.iif1-model=on -action watchdog=none' | tail -1
for i in {1..40}; do [ -f $SP/emu/$R/serial.log ] && break; sleep 0.5; done; sleep 1
E load ${PACK:-$SP/dev/experimental/shot_lab} > $SP/emu/$R/load.txt 2>&1; grep -E 'A7M3_RAM_(INSTALLED|PERSISTENT_UNCHANGED)| s$' $SP/emu/$R/load.txt
grep -q A7M3_RAM_INSTALLED $SP/emu/$R/load.txt || { echo "the pack did not load"; tail -5 $SP/emu/$R/load.txt; exit 1; }
E key m wait:1.5 m wait:1.2 m wait:1.5 right wait:0.5 right wait:0.5 right wait:0.5 right wait:0.5 right wait:0.5 right wait:0.5 right wait:1
E key right wait:0.8 down wait:0.4 down wait:0.4 down wait:0.4 down wait:0.4 down wait:0.8 ret wait:1.2 ret wait:1.2
E shot $SP/t/fresh1.png >/dev/null; E key m wait:1.5; E shot $SP/t/fresh2.png >/dev/null
E sheet $SP/t/fresh.png $SP/t/fresh1.png $SP/t/fresh2.png
E key s:400 wait:6; $SP/re_venv/bin/python $SP/tools/lensfix.py $R $PORT | tail -2
E hmp 'savevm slfix'; E sh 'cat /tmp_bt/mods/shot_lab.log' 15 | head -8
