#!/bin/zsh
# rebuild.sh : makes the whole virtual A7 III again, or only what is missing. See REBUILD.md. Log: logs/rebuild.log
# usage: zsh ~/a7iii-lab/rebuild.sh [RUN PORT]      (default r1 5551; leaves that camera running)
set -e
L=/Users/jovanxin/a7iii-lab; cd $L; PY=$L/re_venv/bin/python; RUN=${1:-r1}; PORT=${2:-5551}; mkdir -p logs t emu/bin; export GIT_TERMINAL_PROMPT=0
exec > >(tee -a logs/rebuild.log) 2>&1; say() { echo "### $(date +%H:%M:%S) $*"; }
for f in ninja mcopy; do [ -x /opt/homebrew/bin/$f ] || { echo "missing: brew install ninja glib pixman pcre2 gettext python@3.13 dosfstools mtools uv"; exit 1; }; done
[ -f ~/Downloads/Update_ILCE7M3V404.dmg ] || { echo "missing: ~/Downloads/Update_ILCE7M3V404.dmg (Sony's 4.04 updater for Mac)"; exit 1; }
[ $(df -g /System/Volumes/Data | awk 'END{print $4}') -ge 12 ] || { echo "needs 12 GB of free disk"; exit 1; }

say "1 tools and public sources"; zsh setup1.sh; B=ext/bionz_alex

if [ ! -x qemu/build/qemu-system-arm ] || [ ! -x qemu/build/qemu-io ]; then
  say "2 QEMU, in the background (about 5 minutes; logs/build_qemu.log)"
  ( bash tools/build_qemu.sh > logs/build_qemu.log 2>&1; echo "exit $?" >> logs/build_qemu.log ) & QB=$!
fi
if [ ! -f fw404/values.txt ] || [ ! -f emu/data/manifest.json ]; then say "3 Sony's firmware files"; zsh tools/fw_unpack.sh; fi
shasum -a 256 -c --quiet tools/firmware.sha256

say "4 transfer helper and blank card"
[ -x emu/bin/hostwin_get ] || $PY -m ziglang cc -target arm-linux-musleabi -mcpu=cortex_a5 -marm -Os -static -nostdlib -ffreestanding \
  -fno-builtin -fno-stack-protector -o emu/bin/hostwin_get $B/emulators/qemu-a6400/tools/hostwin_get.c
[ -f emu/card0.img ] || ( cd $B; PATH=/opt/homebrew/opt/dosfstools/sbin:/opt/homebrew/bin:$PATH $PY -m tools.research.qemu_media create-sdhc --image $L/emu/card0.img --size-gib 4 --label A7M3_SD >/dev/null )

if [ -n "$QB" ]; then say "waiting for QEMU"; wait $QB || true; tail -1 logs/build_qemu.log; fi
qemu/build/qemu-system-arm -M help | grep sony-a7m3
if [ ! -f emu/ready_photo.qcow2 ]; then say "5 first boot (about 2 minutes; logs/boot0.log)"; zsh tools/boot0.sh > logs/boot0.log 2>&1 || true; tail -1 logs/boot0.log; [ -f emu/ready_photo.qcow2 ]; fi

say "6 Shot Lab pack"
[ -f dev/src/shot_lab/build/ShotLab.mod ] || zsh tools/sltest.sh
[ -f dev/experimental/shot_lab/MLV2.TAR ] || ( cd dev; $PY tools/cinema/build_shotlab_pack.py | head -4 )
say "7 camera $RUN (debugger port $PORT)"
if pgrep -f $L/qemu/build/qemu-system-arm >/dev/null; then echo "a virtual camera is already running, so $RUN was not started"; else zsh tools/fresh.sh $RUN $PORT; echo "look at $L/t/fresh.png"; fi
say REBUILD_DONE
