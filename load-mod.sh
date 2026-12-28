#!/bin/bash
# Loads mods into the A7 III's memory, says whether they are in, and gets their logs back.
#   ./load-mod.sh             loads the 20 Dec pack (the one already used on this camera)
#   ./load-mod.sh v2          loads the author's newer 22 Dec pack: the 12 camera-tested mods, nothing of ours
#   ./load-mod.sh master      loads the big pack: the same 12 mods and 20 more, most of them ours
#   ./load-mod.sh master-old  the 12 mods and four of ours with the author's loader (if "master" ends with -92 or -96 twice)
#   ./load-mod.sh looks       loads the pack with your own looks (once ./add-look.sh has made it)
#   ./load-mod.sh my          loads My setup, the big pack the way you set it up in the app A7 Mods (once the app has made it)
#   ./load-mod.sh check       tests the cable, the USB mode, the Mac's driver and the packs; sends nothing
#   ./load-mod.sh logs        copies the mods' logs into camera_logs/
# Load again after every full battery-out reset. The work is done by tools/loader/a7m3_loader.py.
cd "$(dirname "$0")" || exit 1

usual=experimental/final_update v2=experimental/final_update_v2 master=experimental/master_pack looks=experimental/looks_pack my=experimental/my_pack
packs=("$usual" "$v2") names="v2" pack=
[ -d "$master" ] && packs+=("$master") && names+="|master"
[ -d "$master/old_loader" ] && packs+=("$master/old_loader") && names+="|master-old"
[ -d "$looks" ] && packs+=("$looks") && names+="|looks"
[ -d "$my" ] && packs+=("$my") && names+="|my"
usage() { echo "Usage: ./load-mod.sh [$names|check|logs]"; exit 1; }

[ $# -le 1 ] || usage
case "${1:-}" in
  "")         pack=$usual ;;
  v2)         pack=$v2 ;;
  master)     pack=$master ;;
  master-old) pack=$master/old_loader ;;
  looks)      pack=$looks ;;
  my)         pack=$my ;;
  check|logs) ;;
  *)          usage ;;
esac
[ -z "$pack" ] || [ -d "$pack" ] || usage

if [ ! -x .venv/bin/python ]; then
  echo "The loader's Python is missing. Run this once, in this folder:"
  echo "  python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt"
  exit 1
fi
# -B: nothing that belongs to root is left in the folder.
loader=(.venv/bin/python -B tools/loader/a7m3_loader.py) again=(--again "./load-mod.sh${1:+ $1}")
as_root=(sudo -p "Your Mac password, to take over the camera's USB connection: ")

# Everything that can be checked without a password comes first; it is only asked for when all of that is fine.
case "${1:-}" in
  check) "${loader[@]}" check "${packs[@]}" "${again[@]}" ;;
  logs)  "${loader[@]}" check --service-ok "${again[@]}" && "${as_root[@]}" "${loader[@]}" logs "${again[@]}" ;;
  *)     "${loader[@]}" check "$pack" "${again[@]}" && "${as_root[@]}" "${loader[@]}" load "$pack" "${again[@]}" ;;
esac
