#!/bin/zsh
# release.sh [MODS_FOLDER] : the finished master pack with guides and sources, the loading command, the Mac tools and the monitor app into the user's mods folder
# (default ~/a7iii-mods). Never touches the author's own files. NO_SETUP=1 leaves the app A7 Mods and its Mac side out. PACK=... = the pack folder (default dev/experimental/master, made by master_pack.sh and tested as it is).
set -e
L=/Users/jovanxin/a7iii-lab; M=${1:-/Users/jovanxin/a7iii-mods}; M=${M:A}; PACK=${PACK:-$L/dev/experimental/master}; OLD=${OLD:-${PACK}_old}; T=$M/experimental/master_pack; N=$T.new
U=$L/ext/upstream_main; R=$L/dev/port/release; W=$(mktemp -d); trap "rm -rf $W" EXIT; stamp=$(date +%m%d_%H%M%S); bak=$L/t/bak/release_$stamp
[[ -d $M/tools/loader && -d $M/experimental ]] || { echo "not a mods folder: $M"; exit 1; }
for p in $PACK $OLD; do [[ -f $p/MLV2.TAR && -f $p/SHA256SUMS ]] || { echo "no pack in $p"; exit 1; }; ( cd $p; shasum -a 256 -c --quiet SHA256SUMS ) || { echo "$p does not match its SHA256SUMS"; exit 1; }; done
# What is inside, by content: the author's twelve are the camera-tested bytes (new pack: except the ones repaired in dev/master), ours are the same in both packs.
sums() { mkdir -p $W/$1; tar xf $2/MLV2.TAR -C $W/$1; ( cd $W/$1; shasum -a 256 *.mod | awk '{print $2" "$1}' | sort ) > $W/$1.txt }
sums new $PACK; sums old $OLD; sums his $U/experimental/final_update_v2
[[ $(wc -l < $W/his.txt) -eq 12 ]] || { echo "the author's pack does not hold 12 mods"; exit 1; }
[[ -z $(comm -23 $W/his.txt $W/old.txt) ]] || { echo "master_old does not hold the author's twelve unchanged"; exit 1; }
rep=($(comm -23 $W/his.txt $W/new.txt | awk '{print $1}')); fix=($(cd $L/dev/master; ls *.mod)); [[ "$rep" == "$fix" ]] || { echo "changed in the new pack: $rep; meant to be changed: $fix"; exit 1; }
comm -23 $W/old.txt $W/his.txt > $W/ours_old.txt; [[ -z $(comm -23 $W/ours_old.txt $W/new.txt) ]] || { echo "one of ours is not the same in both packs"; exit 1; }
echo "author's mods unchanged: $((12-${#rep})), repaired: $rep, ours: $(( $(wc -l < $W/new.txt) - 12 ))"
rm -rf $N; mkdir -p $N/guides $N/src $N/old_loader; cp $PACK/*(.) $N/; cp $OLD/*(.) $N/old_loader/; cp $L/notes/drafts/MASTER_README.md $N/README.md; cp $U/LICENSE $N/LICENSE
ours=(shot_lab pre_capture incam_stack focus_lab frame_lab expo_lab motion_log long_clips wifi_sync raw_probe hdmi_4k_info encoder_modes hd_opengate); if grep -q '^ButtonC1.mod ' $W/new.txt; then ours+=(button_keys); fi
cd $L/dev/src; for d in $ours; do [[ -f $d/README.md ]] && cp $d/README.md $N/guides/${${d/incam_stack/multi_shot}}.md || echo "no README: $d"; done
# sources of every mod that is ours or repaired, with the shared parts and the tests; no builds, no caches, nothing of Sony's. The author's sources: src/ of the repository, commit b7ace77
ex=(--exclude build --exclude __pycache__ --exclude '*.o' --exclude '*.elf' --exclude '*.mod' --exclude '*.ko' --exclude STATE.md --exclude lab --exclude probe --exclude mut --exclude '*skiplevel*' --exclude '.*')
rsync -a $ex $ours cinema_common mod_common open_gate_common guard loader_big $N/src/ 2>/dev/null || { for d in $ours cinema_common mod_common open_gate_common guard loader_big; do [[ -d $d ]] && rsync -a $ex $d $N/src/; done; }
mkdir -p $N/src/repaired; rsync -a $ex $L/dev/port/hud/src/ $N/src/repaired/
cp $L/dev/tools/cinema/build_lab_pack.py $L/tools/lab_pack.sh $L/tools/master_pack.sh $N/src/
if grep -rlE "@@?[A-Z]+@@?|\bRESULTS\b|TODO|TBD" $N/README.md $N/guides; then echo "placeholders are left"; exit 1; fi
if find $N \( -name '*.so' -o -name '*.ko' -o -name 'av-cam*' \) ! -name libJit.so | grep .; then echo "a file that does not belong here"; exit 1; fi
( cd $N; shasum -a 256 -c --quiet SHA256SUMS ); ( cd $N/old_loader; shasum -a 256 -c --quiet SHA256SUMS )
mkdir -p $bak; keep() { [[ -e $M/$1 ]] && { mkdir -p $bak/${1:h}; mv $M/$1 $bak/$1; } || true }      # everything of ours that is replaced goes to the lab's backup folder
keep experimental/master_pack; mv $N $T; keep experimental/lab_pack
# the loading command, its texts and tests; the looks tool; the Mac side of the mods; the photo merger
keep load-mod.sh; cp $R/load-mod.sh $M/load-mod.sh; chmod +x $M/load-mod.sh
for f in a7m3_loader.py test_loader.py; do keep tools/loader/$f; cp $R/$f $M/tools/loader/$f; done
mkdir -p $M/tools/motion $M/tools/wifi $M/tools/rawvideo
cp $L/tools/motion/{motion_gyroflow.py,test_motion_gyroflow.py} $M/tools/motion/; cp $L/tools/motion/motion-gyroflow.sh $M/motion-gyroflow.sh
cp $L/tools/wifi/{sync_photos.py,test_sync_photos.py} $M/tools/wifi/; sed 's#pwd)/sync_photos.py#pwd)/tools/wifi/sync_photos.py#' $L/tools/wifi/sync-photos.sh > $M/sync-photos.sh; chmod +x $M/sync-photos.sh; grep -q 'tools/wifi/sync_photos.py' $M/sync-photos.sh
cp $L/tools/rawvideo/{rawvideo.py,test_rawvideo.py} $M/tools/rawvideo/; cp $L/tools/rawvideo/raw-burst.sh $M/raw-burst.sh
cp $L/dev/port/encoder/check-clip.sh $M/check-clip.sh; chmod +x $M/check-clip.sh
sed -i '' 's/^PREFERRED = ("lab_pack", /PREFERRED = ("master_pack", /' $M/tools/looks/camlooks/main.py; grep -q '^PREFERRED = ("master_pack", ' $M/tools/looks/camlooks/main.py
# the setup app's Mac side (tools/setup); the owner's own files in $M/my and experimental/my_pack are never touched
B=$L/dev/port/setup
if [[ -z $NO_SETUP && -f $B/setup.py ]]; then keep tools/setup; mkdir -p $M/tools/setup; cp $B/{setup.py,mods.json,test_setup.py,README.md} $M/tools/setup/; $M/.venv/bin/python -B -I $M/tools/setup/setup.py --mods $M overview > /dev/null || { echo "setup.py does not answer"; exit 1; }; fi
sed -i '' 's/^\(# *\)timelapse, highres or clean$/\1timelapse, highres, clean, vanish or pano/' $M/stack-photos.sh; grep -q 'vanish or pano' $M/stack-photos.sh
if [[ -d $L/dev/tools/stack ]]; then mkdir -p $bak/tools; rsync -a --exclude .venv $M/tools/stack $bak/tools/; rsync -a --delete --exclude .venv --exclude __pycache__ --exclude '.DS_Store' $L/dev/tools/stack/ $M/tools/stack/; fi
# the monitor app: built parts on top, sources in app/src
A=$M/app.new; rm -rf $A; mkdir -p $A/src; codesign --verify $L/app/mac/build/"A7 Monitor.app"
cp -Rc $L/app/mac/build/"A7 Monitor.app" $A/; cp $L/app/ios/build/"A7 Monitor iPad.zip" $A/"A7 Monitor iPad.zip"; cp $L/app/README.md $A/README.md; cp $L/app/ios/README.md $A/iPhone_iPad.md; cp $L/app/LINK.md $L/app/SETS.md $A/src/
rsync -a --exclude build --exclude __pycache__ --exclude '.*' $L/app/{mac,ios,page,sony} $A/src/
S=$L/app/setup; if [[ -z $NO_SETUP && -d $S/mac/build/"A7 Mods.app" ]]; then codesign --verify $S/mac/build/"A7 Mods.app"; cp -Rc $S/mac/build/"A7 Mods.app" $A/; rsync -a --exclude build --exclude __pycache__ --exclude '.*' --exclude shots $S $A/src/; fi
keep app; mv $A $M/app
du -sh $T $M/app; ls $T $T/guides $T/src | tr '\n' ' '; echo; echo "in place: $T; what it replaced: $bak"
