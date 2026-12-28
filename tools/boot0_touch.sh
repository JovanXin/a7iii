#!/bin/zsh
# boot0_touch.sh : like boot0.sh, but WITH the virtual touch screen (Sony's touch driver hangs without it): first boot of the virtual camera from the plain boot disk, Sony's first questions, power save 30 min, snapshot "ready",
# then keep the result as emu/ready_touch.qcow2 (pristine: always clone it, never boot it). About 3 minutes.
SP=/Users/jovanxin/a7iii-lab; R=r0t; E() { $SP/re_venv/bin/python -u $SP/tools/emu.py -r $R "$@" }
rm -rf $SP/emu/$R
E boot TOUCHSCREEN=1 A6400_QEMU_DIR=$SP/qemu_dial STILL_CAPTURE=1 ZMA1_STARTUP=1 ZMA1_JPEG_FILL=1 ZMA1_JPEG_DECODE=1 CAIF_CAPTURE_SYNC=1 DFS_CONTROL=1 SHUTTER_EDGE_IRQ=1 MOVIE_CODEC_HLE=1 CODEC_LIMITS=1 SD_SLOT=empty EMOUNT_LENS=fe50f18 'extra=-global cxd90045-campig.iif1-model=on'
E setup || { echo "set-up stopped; the camera is still running as $R (emu.py -r $R shot FILE.png shows it, emu.py -r $R power30 goes on)"; exit 1 }
E quit; for i in {1..40}; do [ -S $SP/emu/$R/q.sock ] && kill -0 $(cat $SP/emu/$R/pid) 2>/dev/null || break; sleep 0.25; done
$SP/qemu/build/qemu-img snapshot -l $SP/emu/$R/emmc-overlay.qcow2 | grep -q ready || { echo "no snapshot in the disk"; exit 1 }
mv $SP/emu/$R/emmc-overlay.qcow2 $SP/emu/ready_touch.qcow2; cp $SP/emu/$R/ready.png $SP/emu/ready_touch.png; rm -rf $SP/emu/$R
$SP/qemu/build/qemu-img check -q $SP/emu/ready_touch.qcow2 && ls -la $SP/emu/ready_touch.qcow2 && echo READY_TOUCH_DONE
