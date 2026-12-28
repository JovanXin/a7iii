#!/bin/zsh
# lab_pack.sh OUT_FOLDER [VERSION] : our pack from the newest build of every mod (run each mod's own build and tests first)
# The loader is src/loader_big (48 mods). LAB_CORE=author takes the author's, which holds 16.
# Left out with the author's loader (16 places): Mods Tab Look, Arri Curves, the three from components/more, Motion Log, Long Clips, Wi-Fi Sync, RAW Probe. Others: LAB_DROP="NAME.mod NAME.mod" lab_pack.sh ...
SP=/Users/jovanxin/a7iii-lab; OUT=${1:?where to}; OUT=${OUT:A}; cd $SP/dev || exit 1
export BIONZ_ROOT=$SP/ext/bionz_alex MLV2_ROOT=$SP/ext/prism/tools/native_camera/mlv2
V=${2:-lab}; a=(); logs=(); DROP=(${=LAB_DROP}); KEEP=(${=LAB_KEEP})   # LAB_KEEP="CinemaHUD FnTiles": these stay the author's own files, byte for byte
[[ $LAB_CORE == author ]] && DROP+=(ModsTabLook.mod ArriCurves.mod RearLcd60fps.mod SLog3Ext.mod SilentShutterUnlock.mod MotionLog.mod LongClips.mod WiFiSync.mod RawProbe.mod ${=LAB_DROP16})
out() { (( ${DROP[(Ie)$1.mod]} )) }
R() { out $1 && { a+=(--drop $1.mod); return }; (( ${KEEP[(Ie)$1]} )) && { echo "unchanged, camera-tested by its author: $1"; return }; [[ -n $LAB_FIX && -f $LAB_FIX/$1.mod ]] && { a+=(--replace $1.mod=$LAB_FIX/$1.mod); echo "the author's, repaired: $1"; return }; [[ -f src/$2/build/$1.mod ]] && a+=(--replace $1.mod=src/$2/build/$1.mod) || echo "not rebuilt, the author's own: $1" }
R FilmSims3D film_sims_3d; R RecipeLab recipe_lab; R ArriCurves arri_curves          # only together (lockout both ways)
R Sixk2430 sixk_2430; R OpenGate7M3 opengate_7m3; R CinemaHUD cinema_hud; R Pro422Advanced pro_422_advanced; R Face120p face_120p
R FnTiles fn_tiles; R FalseColor false_color; R MenuTouchFull menu_touch_full; R ModsTabLook mods_tab_look
# LAB_PIN="MotionLog=/path/MotionLog.mod": this file instead of the newest build (while a mod is being worked on)
typeset -A file pin; seq=(); for p in ${=LAB_PIN}; do pin[${p%%=*}]=${p#*=}; echo "pinned: $p"; done
N() { out $1 && return; local f=${pin[$1]:-src/$2/build/$1.mod}; [[ -f $f ]] && { file[$1]=$f; seq+=($1); logs+=(--log $3.log); } || echo "MISSING: $1" }
N ShotLab shot_lab shot_lab; N PreCapture pre_capture pre_capture; N MultiShot incam_stack multi_shot
N FocusLab focus_lab focus_lab; N FrameLab frame_lab frame_lab; N ExpoLab expo_lab expo_lab; N MotionLog motion_log motion_log; N LongClips long_clips long_clips; N WiFiSync wifi_sync wifi_sync; N RawProbe raw_probe raw_probe
N Hdmi4kInfo hdmi_4k_info hdmi_4k_info; N EncoderModes encoder_modes encoder_modes; N HdProbe hd_opengate hd_probe; out HdProbe || logs+=(--log hd_probe1.log --log hd_probe2.log --log hd_probe3.log)
N ButtonC1 button_keys button_c1; N ButtonC2 button_keys button_c2; N ButtonC3 button_keys button_c3; N ButtonTrash button_keys button_trash
# finished mods for this body from AlphaPrism-dev/prism-research (MIT), byte for byte; the first two were confirmed on a real A7 III 4.04 (its record E0843)
M() { out $1 || { file[$1]=components/more/$1.mod; seq+=($1); logs+=(--log $2.log); } }
M RearLcd60fps rear_lcd_60fps; M SLog3Ext slog3_ext; M SilentShutterUnlock silent_shutter_unlock
order=(${=LAB_ORDER}); for m in $order ${seq:|order}; do [[ -n $file[$m] ]] && a+=(--add $file[$m]); done
# a build older than its own source is a mistake
for f in src/*/build/*.mod; do s=${f:h:h}; n=$(find $s -maxdepth 1 \( -name '*.c' -o -name '*.S' -o -name '*.h' -o -name 'build_*.py' \) -newer $f | head -3); [[ -n $n ]] && echo "OLDER THAN ITS SOURCE: $f ($n)"; done
# The loader's guard: ours leaves Sony's screen thread alone (cures the dead screen after a load). LAB_GUARD=author takes the author's.
G=(--guard src/guard/guard_ilce7m3_screen); [[ $LAB_GUARD == author ]] && G=()
C=(--core src/loader_big/build/core.bin); [[ $LAB_CORE == author* ]] && C=()   # author16: the author's core, but LAB_DROP alone says what stays out
[[ -n $LAB_BEHIND ]] && C+=(--behind)
$SP/re_venv/bin/python tools/cinema/build_lab_pack.py $OUT $a $logs $G $C --version $V
