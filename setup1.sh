#!/bin/zsh
# Step 1 of rebuilding the lab: Python tools, public sources at the exact versions that worked (Dec 2026), a work copy of the mod sources.
# Existing files are never overwritten. LAB=... puts it in another folder (for tests).
L=${LAB:-/Users/jovanxin/a7iii-lab}; mkdir -p $L/ext $L/dev; cd $L; export GIT_TERMINAL_PROMPT=0
[ -x re_venv/bin/python ] || uv venv -q --python /opt/homebrew/bin/python3.13 re_venv
uv pip install -q --python re_venv/bin/python -r /Users/jovanxin/a7iii-lab/tools/requirements.txt 2>&1 | tail -2
get() {   # NAME COMMIT URL [clone options]: newest version first, then the pinned one if the newest is a different one
  [ -d ext/$1/.git ] || git clone -q --depth 1 "${@:4}" $3 ext/$1 2>&1 | tail -2
  [ "$(git -C ext/$1 rev-parse HEAD)" = $2 ] || { git -C ext/$1 fetch -q --depth 1 origin $2 && git -C ext/$1 checkout -q $2; }
  [ "$(git -C ext/$1 rev-parse HEAD)" = $2 ] && echo "$1 $2" || { echo "$1 is NOT at $2"; return 1; }
}
get prism      c9acb6dba70f9a00f52b0cf6ec4bd41a276883f4 https://github.com/AlphaPrism-dev/prism-research.git --filter=blob:none || exit 1
get bionz_alex 7fe608ce6516ebf60aab903773f52b192fbf484b https://github.com/AlexAzarcoya97/bionz-x-research.git --filter=blob:none --sparse || exit 1
get fwtool     cdba742b73eed5981480c326aeb30033aabf0223 https://github.com/ma1co/fwtool.py.git || exit 1
T=/Users/jovanxin/a7iii-lab/tools; B=ext/bionz_alex                 # only the needed parts of the big repo; never `git grep HEAD` or grep -r over it
[ -f $B/project_paths.py -a -d $B/emulators/qemu-a6400 -a -d $B/mods/mods_ui ] || { git -C $B sparse-checkout init --no-cone; git -C $B sparse-checkout set --no-cone $(cat $T/sparse_paths.txt); git -C $B checkout -q HEAD; }
LAB=$L re_venv/bin/python $T/patch_run.py || exit 1
[ -d dev/src ] || git -C ~/a7iii-mods archive 89934f0d6a428445182608e2923c3d50653ac900 | tar -x -C dev     # origin/experimental/opengate-r726
mkdir -p dev/src/shot_lab; for f in ~/a7iii-mods/wip_shot_lab/src/*(.); do [ -e dev/src/shot_lab/${f:t} ] || cp $f dev/src/shot_lab/; done
[ -e dev/tools/cinema/build_shotlab_pack.py ] || cp ~/a7iii-mods/wip_shot_lab/build_shotlab_pack.py dev/tools/cinema/
echo STEP1_DONE
