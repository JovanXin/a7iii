#!/bin/zsh
# build.sh MOD ... : build the sources in this folder (src/<mod>/build). Their build scripts read A7M3_*.
L=/Users/jovanxin/a7iii-lab; H=${0:A:h}; Z=${ZIG_CACHE:-$H/.zig}
export A7M3_RE_PYTHON=$L/re_venv/bin/python A7M3_BIONZ=$L/ext/prism RE_PYTHON=$L/re_venv/bin/python MLV2_ROOT=$L/ext/prism/tools/native_camera/mlv2 AVCAM=$L/fw404/av-cam.bin FW_LIB=$L/fw404/lib \
       ZIG_LOCAL_CACHE_DIR=$Z ZIG_GLOBAL_CACHE_DIR=$Z PYTHONDONTWRITEBYTECODE=1
for m in ${@:-cinema_hud}; do
  export BIONZ_ROOT=$L/ext/prism; [[ $m == expo_lab ]] && BIONZ_ROOT=$L/ext/bionz_alex
  o=$(nice -n 10 $RE_PYTHON $H/src/$m/build_$m.py 2>&1) || { echo "BUILD FAILED: $m"; print -r -- $o | grep -v '^+' | tail -15; exit 1; }
  for f in $H/src/$m/build/*.mod; do printf '%-12s %7d B  %s\n' $m $(wc -c < $f) $(shasum -a 256 $f | cut -c1-64); done
done
