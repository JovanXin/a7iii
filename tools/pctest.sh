#!/bin/zsh
# build Pre-Capture and run its tests in parallel groups.  pctest.sh [SOURCE_FOLDER]  (default: dev/src/pre_capture)
SP=/Users/jovanxin/a7iii-lab
SRC=${1:-$SP/dev/src/pre_capture}; SRC=${SRC:A}; T=$(mktemp -d $SP/t/pctest.XXXXXX) || exit 1
export BIONZ_ROOT=$SP/ext/bionz_alex MLV2_ROOT=$SP/ext/prism/tools/native_camera/mlv2 FW_LIB=$SP/fw404/lib
cd $SRC && $SP/re_venv/bin/python build_pre_capture.py || { rm -rf $T; exit 1; }
[ -f test_pre_capture_unicorn.py ] || { rm -rf $T; exit 0; }
names=($(grep -o '^def test_[a-z_0-9]*' test_pre_capture_unicorn.py | cut -c5-))
for g in 1 2 3 4 5 6; do
  sel=(); i=0; for n in $names; do i=$((i+1)); [ $((i % 6 + 1)) = $g ] && sel+=($n); done
  [ ${#sel} -gt 0 ] && $SP/re_venv/bin/python test_pre_capture_unicorn.py $sel > $T/$g 2>&1 &
done
wait; cat $T/[1-6](N) | grep -v '^ok' | cut -c1-900; rm -rf $T
