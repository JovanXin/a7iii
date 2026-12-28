#!/bin/zsh
# install_app.sh [--wait] [MODS_FOLDER] : only the app A7 Mods with its sources, the setup tool, the loader and load-mod.sh into the user's mods folder (default ~/a7iii-mods).
# No packs, guides or other tools: that is release.sh. Not while A7 Mods is open or a loader runs (--wait: waits until both are closed, looks every two seconds).
# What it replaces goes to t/bak/app_TIME; if anything goes wrong, all of it is put back.
set -e
L=/Users/jovanxin/a7iii-lab; wait=; if [[ $1 == --wait ]]; then wait=1; shift; fi
M=${1:-/Users/jovanxin/a7iii-mods}; M=${M:A}; R=$L/dev/port/release; B=$L/dev/port/setup; A=$L/app/setup; app="A7 Mods.app"
[[ -d $M/tools/loader && -d $M/experimental && -d $M/app/src ]] || { echo "not a mods folder with the app: $M"; exit 1; }
for f in a7m3_loader.py test_loader.py load-mod.sh; do cmp $R/$f $B/$f; done
[[ -z $(find $A/mac/Sources -newer "$A/mac/build/$app/Contents/MacOS/A7 Mods" -name '*.swift') ]] || { echo "the app is older than its sources: run $A/mac/build.sh first"; exit 1; }
codesign --verify "$A/mac/build/$app"
busy() { ps -axo command= | grep -F -e "$M/app/$app/Contents/MacOS/" -e "a7m3_loader.py load" -e "a7m3_loader.py logs" | grep -v -F -e "grep -F" -e "zsh -c" | cut -c1-120; }
while [[ -n $(busy) ]]; do [[ -n $wait ]] || { echo "still open, nothing was changed:"; busy; exit 2; }; sleep 2; done
bak=$L/t/bak/app_$(date +%m%d_%H%M%S); mkdir $bak; mkdir -p $bak/app/src $bak/tools/loader; new=$M/app/.new_parts      # the backup is always a folder of its own
parts=("app/$app" app/src/setup tools/setup tools/loader/a7m3_loader.py tools/loader/test_loader.py load-mod.sh)
back() { trap - ZERR INT TERM HUP; echo "something is wrong: putting everything back"; for p in $parts; do if [[ -e $bak/$p ]]; then rm -rf "$M/$p"; mv "$bak/$p" "$M/$p"; fi; done; rm -rf $new; exit 1; }
trap back ZERR INT TERM HUP
rm -rf $new; mkdir -p $new/app/src $new/tools/setup $new/tools/loader
cp -Rc "$A/mac/build/$app" $new/app/; rsync -a --exclude build --exclude __pycache__ --exclude '.*' --exclude shots $A/ $new/app/src/setup/; cp $B/{setup.py,mods.json,test_setup.py,README.md} $new/tools/setup/; cp $R/{a7m3_loader.py,test_loader.py} $new/tools/loader/; cp $R/load-mod.sh $new/; chmod +x $new/load-mod.sh
codesign --verify "$new/app/$app"; if ! cmp -s $new/tools/setup/mods.json $M/tools/setup/mods.json; then echo "note: the words about the mods (mods.json) are different from the ones in place"; fi
for p in $parts; do if [[ -e $M/$p ]]; then mv "$M/$p" "$bak/$p"; fi; mv "$new/$p" "$M/$p"; done
codesign --verify "$M/app/$app"; $M/.venv/bin/python -B -I $M/tools/setup/setup.py --mods $M overview | grep -q '"ok": *true'; $M/load-mod.sh wrong 2>&1 | grep -q '^Usage'
trap - ZERR INT TERM HUP; rm -rf $new; echo "in place since $(date +%T): app/$app, app/src/setup, tools/setup, tools/loader, load-mod.sh; what was there before: $bak"
