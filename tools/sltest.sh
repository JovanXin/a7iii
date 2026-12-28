#!/bin/zsh
# build Shot Lab and run its tests in seven parallel groups.  sltest.sh [SOURCE_FOLDER]  (default: dev/src/shot_lab)
SP=/Users/jovanxin/a7iii-lab
SRC=${1:-$SP/dev/src/shot_lab}; SRC=${SRC:A}; T=$(mktemp -d $SP/t/sltest.XXXXXX) || exit 1
export BIONZ_ROOT=$SP/ext/bionz_alex MLV2_ROOT=$SP/ext/prism/tools/native_camera/mlv2 FW_LIB=$SP/fw404/lib
cd $SRC && $SP/re_venv/bin/python build_shot_lab.py || { rm -rf $T; exit 1; }
names=($(grep -o '^def test_[a-z_0-9]*' test_shot_lab_unicorn.py | cut -c5-))
for g in 1 2 3 4 5 6 7; do
  sel=(); i=0; for n in $names; do i=$((i+1)); [ $((i % 7 + 1)) = $g ] && sel+=($n); done
  $SP/re_venv/bin/python test_shot_lab_unicorn.py $sel > $T/$g 2>&1 &
done
wait; cat $T/[1-7] | grep -v '^ok' | cut -c1-600; rm -rf $T
