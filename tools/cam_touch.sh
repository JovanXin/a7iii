#!/bin/zsh
# cam_touch.sh : cam.sh with the virtual TOUCH SCREEN on (start state emu/ready_touch.qcow2, TOUCHSCREEN=1). Share the virtual cameras (2.6 GB each) between everybody working on this Mac. At most 4 at a time, first come first served.
#   cam.sh take NAME [PACK_FOLDER]   wait for a free place, start a fresh camera called NAME with that pack (default
#                                    dev/experimental/shot_lab), open the MODS tab, save the snapshot "loaded". Prints the debugger port.
#   cam.sh take NAME --bare          the same without any pack
#   cam.sh reload NAME [PACK_FOLDER] the same in the place you already have: fresh camera, new build of your pack
#   cam.sh free NAME                 switch that camera off and give the place back
#   cam.sh list                      who has which
# Mode dial (since 23:45): keys 1 = P, 2 = Auto, 3 = SCN, 5 = Movie, 6 = MR2, 7 = MR1, 8 = M, 9 = S, 0 = A. Never key 4 (S&Q): it stops the
# emulated camera core. In Movie mode the picture turns magenta/green (emulator only).
# Every camera is private to its NAME: use  emu.py -r NAME ...  and the printed port. Give it back as soon as you are done.
SP=/Users/jovanxin/a7iii-lab; D=$SP/emu/slots; MAX=${CAM_MAX:-4}; mkdir -p $D
E() { $SP/re_venv/bin/python -u $SP/tools/emu.py -r $R "$@" }
case $1 in
list) for s in $D/*(N/); do echo "place ${s:t}: $(cat $s/owner 2>/dev/null)"; done; for q in $SP/emu/queue/*(N); do echo "waiting: ${${q:t}##*_}"; done; exit 0;;
free) R=$2; for s in $D/*(N/); do [[ "$(cut -d' ' -f1 $s/owner 2>/dev/null)" == "$R" ]] && { E quit 2>/dev/null | tail -1; sleep 1; rm -rf $s; echo "$R: place ${s:t} is free"; exit 0; }; done; echo "$R has no place"; exit 0;;
take|reload) R=$2; PACK=${3:-$SP/dev/experimental/shot_lab};;
*) sed -n 2,12p $0; exit 1;;
esac
if [[ $1 == reload ]]; then
  S=; for s in $D/*(N/); do [[ "$(cut -d' ' -f1 $s/owner 2>/dev/null)" == "$R" ]] && S=${s:t}; done
  [[ -n $S ]] || { echo "$R has no place: use take"; exit 1; }
  E quit 2>/dev/null | tail -1; sleep 1.5; t0=$(date +%s)
else
for s in $D/*(N/); do [[ "$(cut -d' ' -f1 $s/owner 2>/dev/null)" == "$R" ]] && { echo "$R already has place ${s:t}, port $((5560+${s:t}))"; exit 1; }; done
# First come, first served: a ticket per waiting process, removed when it gets its place or dies. The 4th place needs 45 % free memory.
t0=$(date +%s); told=0; Q=$SP/emu/queue; mkdir -p $Q; T=$Q/$(printf '%011d' $t0)_$$_$R; : > $T; trap 'rm -f $T' EXIT INT TERM
while :; do
  for q in $Q/*(N); do p=${${q:t}#*_}; kill -0 ${p%%_*} 2>/dev/null || rm -f $q; done
  free=$(memory_pressure 2>/dev/null | awk '/free percentage/{gsub("%","",$NF); print $NF}'); lim=$MAX; (( ${free:-0} < 45 && lim > 3 )) && lim=3
  first=($Q/*(N)); if (( ${free:-0} >= 25 )) && [[ $first[1] == $T ]]; then
    for i in {1..$lim}; do mkdir $D/$i 2>/dev/null && { echo "$R since $(date +%H:%M:%S)" > $D/$i/owner; S=$i; rm -f $T; break 2; }; done
  fi
  (( told++ == 0 )) && { echo "waiting for a place (free memory ${free}%):"; $0 list; }
  sleep 5
done
fi
PORT=$((5560+S)); echo "place $S, port $PORT, waited $(( $(date +%s)-t0 )) s"
rm -rf $SP/emu/$R; mkdir -p $SP/emu/$R; cp -c $SP/emu/ready_touch.qcow2 $SP/emu/$R/ov.qcow2
B() {   # B BUILD SNAPSHOT : start the camera
  rm -f $SP/emu/$R/serial.log
  E boot TOUCHSCREEN=1 A6400_QEMU_DIR=$1 STILL_CAPTURE=1 ZMA1_STARTUP=1 ZMA1_JPEG_FILL=1 ZMA1_JPEG_DECODE=1 CAIF_CAPTURE_SYNC=1 DFS_CONTROL=1 SHUTTER_EDGE_IRQ=1 MOVIE_CODEC_HLE=1 CODEC_LIMITS=1 SD_SLOT=empty EMOUNT_LENS=fe50f18 overlay=$SP/emu/$R/ov.qcow2 loadvm=$2 'extra=-global cxd90045-campig.iif1-model=on -action watchdog=none' | tail -1
  for i in {1..180}; do [ -f $SP/emu/$R/serial.log ] && break; sleep 0.5; done; sleep 1
}
DIAL=${CAM_QEMU:-$SP/qemu_dial}
[[ $PACK == --bare ]] && { B $DIAL ready; echo "ready: $R, port $PORT, no pack"; exit 0; }
# The loader's own safety check (dev/src/guard/mlv2_guard.c, freeze_once) now and then refuses in the build with the mode dial (one of Sony's
# threads, psm_dig_level_m, is busy there). So: load in the older build, save, go on in the build with the dial.
B $SP/qemu ready
E load $PACK > $SP/emu/$R/load.txt 2>&1; grep -E 'A7M3_RAM_(INSTALLED|PERSISTENT_UNCHANGED)| s$' $SP/emu/$R/load.txt
grep -q A7M3_RAM_INSTALLED $SP/emu/$R/load.txt || { echo "the pack did not load"; tail -5 $SP/emu/$R/load.txt; exit 1; }
E key m wait:1.5 m wait:1.2 m wait:1.5 right wait:0.5 right wait:0.5 right wait:0.5 right wait:0.5 right wait:0.5 right wait:0.5 right wait:1
E hmp 'savevm loaded' >/dev/null; sleep 1; E quit | tail -1; sleep 1.5
cp -c $SP/emu/$R/emmc-overlay.qcow2 $SP/emu/$R/ov.qcow2 || exit 1
B $DIAL loaded
E shot $SP/emu/$R/mods.png >/dev/null; E sh 'ls -la /tmp_bt/mods' 15 | head -40
echo "ready: $R, port $PORT, MODS tab open (picture: $SP/emu/$R/mods.png), snapshot loaded"
