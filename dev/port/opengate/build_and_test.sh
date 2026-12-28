#!/bin/zsh
# build_and_test.sh [nobuild] : a10L (smallest patch on the camera-tested Open Gate a10) from source, then every simulated test, two at a time, under both loaders.
# Whole run only through tools/heavy.sh. One line per part; full output in $O (deleted at the end if all is good).
P=${0:A:h}; L=${P:h:h:h}; S=$P/src/opengate_7m3; PY=$L/re_venv/bin/python; O=$(mktemp -d)
export RE_PYTHON=$PY BIONZ_ROOT=$L/ext/prism AVCAM=$L/fw404/av-cam.bin FW_LIB=$L/fw404/lib OG_UPSTREAM_BIONZ=$L/dev/src/mod_common/og_standin OG_SRC=$S OG_TESTS=$L/dev/src/opengate_7m3
export PYTHONDONTWRITEBYTECODE=1 ZIG_LOCAL_CACHE_DIR=$O/zig ZIG_GLOBAL_CACHE_DIR=$O/zig A7M3_WORK=$O/w
OURS=$L/dev/src/loader_big/build/core.bin; tar xOf $L/ext/upstream_main/experimental/final_update_v2/MLV2.TAR core.bin > $O/theirs.bin 2>/dev/null || tar xOf $L/ext/upstream_main/experimental/final_update_v2/MLV2.TAR ./core.bin > $O/theirs.bin
mkdir -p $O/w/emulator/a7m3_inputs $O/w/emulator/a7m3_extracted_404/usr; ln -s $AVCAM $O/w/emulator/a7m3_inputs/av-cam.bin; ln -s $FW_LIB $O/w/emulator/a7m3_extracted_404/usr/lib
tar xOf $L/ext/upstream_main/experimental/final_update_v2/MLV2.TAR OpenGate7M3.mod 2>/dev/null | cmp - $P/camera_tested_a10/OpenGate7M3.mod && echo "camera_tested_a10 = the file in their pack"
[[ $1 == nobuild ]] || { $PY $S/build_opengate_7m3.py > $O/build.txt 2>&1 || { echo "BUILD FAILED"; tail -5 $O/build.txt; exit 1 } }
echo "a10L $(shasum -a 256 $S/build/OpenGate7M3.mod | cut -c1-16)"; bad=0
part() { local n=$1; shift; while (( ${#jobstates} >= 2 )); do sleep 0.3; done; ( cd $S; nice -n 10 "$@" > $O/$n.txt 2>&1; echo $? > $O/$n.rc ) & }
part theirs_1 $PY test_theirs_a10.py TestOpenGateA7Mods TestSonyBars; part theirs_2 $PY test_theirs_a10.py TestOpenGateHooks TestOpenGateRepair
for c in ours theirs; do B=$OURS; [[ $c == theirs ]] && B=$O/theirs.bin
  part page_$c env CORE_BIN=$B $PY test_opengate_7m3_unicorn.py TestOpenGateA7Mods TestModsPage TestRefusedOff; part rest_$c env CORE_BIN=$B $PY test_opengate_7m3_unicorn.py TestOpenGateHooks TestOpenGateRepair TestSonyBars
  part same_$c env CORE_BIN=$B $PY same_as_camera_tested.py 0 60; part four_mods_$c env CORE_BIN=$B $PY $L/dev/src/mod_common/clash_test.py 0 30; done
wait
for r in $O/*.rc; do n=${r:t:r}; [[ $(<$r) == 0 ]] || bad=1; printf '%-18s exit %s  %s\n' $n "$(<$r)" "$(grep -E '^Ran|^OK|^FAILED|^seeds' $O/$n.txt | tail -2 | cut -c1-120 | tr '\n' ' ')"; done
(( bad )) && { echo "FAILED, see $O"; exit 1 } || { rm -rf $O; echo "ALL GOOD" }
