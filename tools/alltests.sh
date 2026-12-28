#!/bin/zsh
# alltests.sh [PACK_FOLDER] : every simulated test of the loader and of all mods on the builds as they are (nothing is built). At most 4 at a time, nice 10.
# With a pack folder it also checks that the pack holds exactly these builds. One line per suite; full output in t/alltests/. Ends with ALL GOOD or the list of what failed.
L=/Users/jovanxin/a7iii-lab; S=$L/dev/src; O=$L/t/alltests; PY=$L/re_venv/bin/python; mkdir -p $O; rm -f $O/*(N.)
export BIONZ_ROOT=$L/ext/bionz_alex MLV2_ROOT=$L/ext/prism/tools/native_camera/mlv2 FW_LIB=$L/fw404/lib AVCAM=$L/fw404/av-cam.bin PYTHONDONTWRITEBYTECODE=1
export CORE_BIN=${CORE_BIN:-$S/loader_big/build/core.bin}      # the mods' own tests run against this loader; the author's: CORE_BIN=...
one() { local name=$1 dir=$2 mod=$3; shift 3; ( cd $S/$dir; [[ -n $mod ]] && export MOD_PATH=$S/$dir/build/$mod.mod; nice -n 10 $PY "$@" > $O/$name.txt 2>&1; echo $? > $O/$name.rc ) }
free() { while (( ${#jobstates} >= 4 )); do sleep 0.3; done }
split() { local n=$1 dir=$2 f=$3 k=$4; local names=($(grep -o '^def test_[a-zA-Z_0-9]*' $S/$dir/$f | cut -c5-)) sel i g
  for g in {1..$k}; do sel=(); i=0; for x in $names; do i=$((i+1)); (( i % k + 1 == g )) && sel+=($x); done; free; one ${n}_$g $dir "" $f $sel & done }
split shot_lab shot_lab test_shot_lab_unicorn.py 7; split pre_capture pre_capture test_pre_capture_unicorn.py 6
split multi_shot incam_stack test_incam_stack_unicorn.py 4
free; one focus_lab focus_lab FocusLab test_focus_lab_unicorn.py &
free; one focus_lab_review focus_lab FocusLab test_focus_lab_review.py &
free; one frame_lab frame_lab FrameLab test_frame_lab_unicorn.py &
free; one frame_geom frame_lab "" test_frame_geom.py &
free; one expo_lab expo_lab ExpoLab test_expo_lab_unicorn.py &
free; one false_color false_color FalseColor test_false_color_unicorn.py &
free; one false_color_v3 false_color FalseColor test_false_color_v3.py &
free; one long_clips long_clips LongClips test_long_clips_unicorn.py &
free; one loader_big loader_big "" test/test_big.py &
free; one loader_diff loader_big "" test/core_diff.py &               # the author's twelve under the author's loader and under ours, step by step the same
for g in {1..5}; do free; one button_keys_$g button_keys "" test_button_keys_unicorn.py $g & done
free; one motion_tool ../../tools/motion "" test_motion_gyroflow.py &
free; one raw_probe raw_probe RawProbe test_raw_probe_unicorn.py &
free; one raw_tool ../../tools/rawvideo "" test_rawvideo.py &
free; one wifi_server wifi_sync "" test_core_host.py &
free; one wifi_page wifi_sync "" test_page.py &
free; ( export FW_LIB=$L/fw404/lib:$L/fw404/lib2; one wifi_mod wifi_sync WiFiSync test_wifi_sync_unicorn.py ) &
free; one wifi_tool ../../tools/wifi "" test_sync_photos.py &
free; one hdmi_4k_info hdmi_4k_info Hdmi4kInfo test_hdmi_4k_info_unicorn.py &
free; one hdmi_loader hdmi_4k_info "" test_loader.py &
free; one hd_probe hd_opengate HdProbe test_hd_probe_unicorn.py &
free; ( export OG_UPSTREAM_BIONZ=$S/mod_common/og_standin OG_SRC=$S/opengate_7m3; one encoder_modes encoder_modes "" test_encoder_modes_unicorn.py ) &
free; one hud_red_frame ../port/hud/src/cinema_hud "" test_cinema_hud_unicorn.py &        # the only repair in the author's twelve
wait
( unset BIONZ_ROOT; JOBS=3 bash $S/mod_common/run_all.sh nobuild > $O/authors.txt 2>&1; grep -qE 'exit [1-9]|FAILED' $O/authors.txt; echo $(( 1 - $? )) > $O/authors.rc )
bad=(); for r in $O/*.rc; do n=${r:t:r}; c=$(<$r); [[ $c == 0 ]] || bad+=($n); [[ $n == authors ]] || printf '%-18s exit %s  %s\n' $n $c "$(tail -1 $O/$n.txt | cut -c1-90)"; done; cat $O/authors.txt
if [[ -n $1 ]]; then
  want=$(shasum -a 256 $S/*/build/*.mod $L/dev/components/more/*.mod $L/dev/master/*.mod(N) | awk '{print $1}'); n=0
  mkdir -p $O/author; rm -rf $O/author/*(N); tar xf $L/ext/upstream_main/experimental/final_update_v2/MLV2.TAR -C $O/author; tested=$(find $O/author -name '*.mod' -exec shasum -a 256 {} + | awk '{print $1}')
  tar tvf $1/MLV2.TAR > $O/pack_list.txt; mkdir -p $O/pack; rm -rf $O/pack/*(N); tar xf $1/MLV2.TAR -C $O/pack
  for f in $(find $O/pack -name '*.mod'); do n=$((n+1)); h=$(shasum -a 256 $f | cut -d' ' -f1); [[ $tested == *$h* ]] && { echo "author's file, tested on a real camera: ${f:t}"; continue }; [[ $want == *$h* ]] || bad+=(pack:${f:t}); done; echo "pack: $n mods"
fi
(( ${#bad} )) && { echo "FAILED: $bad"; exit 1; } || echo "ALL GOOD"
