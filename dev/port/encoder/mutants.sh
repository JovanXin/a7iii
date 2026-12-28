#!/bin/zsh
# Breaks a copy of the mod on purpose, one fault at a time; the tests must notice every one. Copies are deleted afterwards.
emulate -L zsh; D=${0:A:h}; L=${LAB:-$HOME/a7iii-lab}; S=$L/dev/src; PY=$L/re_venv/bin/python; W=$D/mut; rm -rf $W; mkdir $W; trap "rm -rf $W" EXIT
export BIONZ_ROOT=$L/ext/bionz_alex MLV2_ROOT=$L/ext/prism/tools/native_camera/mlv2 RE_PYTHON=$PY AVCAM=$L/fw404/av-cam.bin FW_LIB=$L/fw404/lib PYTHONDONTWRITEBYTECODE=1
export OG_UPSTREAM_BIONZ=$S/mod_common/og_standin OG_SRC=$S/opengate_7m3 CORE_BIN=$S/loader_big/build/core.bin SEEDS=6
m() { local n=$1 f=$2 a=$3 b=$4; mkdir $W/$n; cp $D/encoder_modes/*.(c|S|py) $W/$n/
  $PY -I - $W/$n/$f "$a" "$b" <<'PY' || { echo "$n: the text to change was not found"; return }
import sys; p, a, b = sys.argv[1:]; s = open(p).read(); assert s.count(a) >= 1; open(p, "w").write(s.replace(a, b, 1))
PY
  ( $PY $W/$n/build_encoder_modes.py > $W/$n/b.txt 2>&1 || { echo "$n: does not build"; tail -3 $W/$n/b.txt; return }
    nice -n 10 $PY $W/$n/test_encoder_modes_unicorn.py > $W/$n/t.txt 2>&1 && echo "NOT NOTICED  $n" || echo "noticed  $n: $(grep -oE '^(FAIL|ERROR): test_[0-9]+' $W/$n/t.txt | sort -u | grep -oE '[0-9]+$' | tr '\n' ' ')" ) & while (( ${#jobstates} >= 4 )); do sleep 0.3; done }
C=encoder_modes.c; G=gen_em_table.py
m no_open_gate_check $C '|| !mem_eq(b, LOCK[i].b, LOCK[i].n)' '|| (i != 1 && !mem_eq(b, LOCK[i].b, LOCK[i].n))'
m no_6k_check $C '|| !mem_eq(b, LOCK[i].b, LOCK[i].n)' '|| (i != 0 && !mem_eq(b, LOCK[i].b, LOCK[i].n))'
m no_pro422_check $C '|| !mem_eq(b, LOCK[i].b, LOCK[i].n)' '|| (i < 2 && !mem_eq(b, LOCK[i].b, LOCK[i].n))'
m off_blames_others $C 'if (OURS[m]) foreign = 1;' 'foreign = 1;'
m off_silent_when_dirty $C 'if (OURS[m]) foreign = 1;' ''
m writes_while_recording $C 'apply(fd, on, rec)' 'apply(fd, on, rec & 0)'
m no_readback $C '|| held(fd, m) != o' ''
m no_rollback $C 'put(fd, &EM_MODE[m], cur[m]) < 0' '0'
m authors_exact_rate $G '("d0402e00", "08"' '("d1402e00", "08"'
m stream_without_channel $G '"7a2902010406", R50M, "010201030406"' '"7a2902010406", R50M, "000101030507"'
m wrong_row $G '("HD 25p", 13,' '("HD 25p", 12,'
wait
