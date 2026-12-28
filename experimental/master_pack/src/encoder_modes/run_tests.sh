#!/bin/zsh
# run_tests.sh [nobuild]: builds the mod twice (the bytes must be the same) and runs its tests under both loaders at the same time.
emulate -L zsh; D=${0:A:h}; L=${LAB:-$HOME/a7iii-lab}; S=$L/dev/src; PY=$L/re_venv/bin/python; O=$(mktemp -d ${TMPDIR:-/tmp}/emXXXX); trap "rm -rf $O" EXIT
export BIONZ_ROOT=$L/ext/bionz_alex MLV2_ROOT=$L/ext/prism/tools/native_camera/mlv2 RE_PYTHON=$PY AVCAM=$L/fw404/av-cam.bin FW_LIB=$L/fw404/lib PYTHONDONTWRITEBYTECODE=1
export OG_UPSTREAM_BIONZ=${OG_UPSTREAM_BIONZ:-$S/mod_common/og_standin} OG_SRC=${OG_SRC:-$S/opengate_7m3}
if [[ $1 != nobuild ]]; then for i in 1 2; do $PY $D/build_encoder_modes.py || exit 1; shasum -a 256 $D/build/EncoderModes.mod | cut -c1-64 >> $O/sha; done; [[ $(sort -u $O/sha | wc -l) -eq 1 ]] && echo "two builds, same bytes" || { echo "FAIL: builds differ"; exit 1 } fi
( CORE_BIN=$S/loader_big/build/core.bin nice -n 10 $PY $D/test_encoder_modes_unicorn.py > $O/ours.txt 2>&1; echo $? > $O/ours.rc ) &
( CORE_BIN=$L/ext/upstream_main/components/core.bin nice -n 10 $PY $D/test_encoder_modes_unicorn.py > $O/theirs.txt 2>&1; echo $? > $O/theirs.rc ) &
wait; bad=0
for x in ours theirs; do echo "loader $x: exit $(<$O/$x.rc), $(grep -E '^(Ran|OK|FAILED)' $O/$x.txt | tr '\n' ' ')"; [[ $(<$O/$x.rc) == 0 ]] || { bad=1; grep -vE '\.\.\. ok$' $O/$x.txt | tail -${TAIL:-40} } done; exit $bad
