#!/bin/zsh
# slnew.sh [NAME]: build Shot Lab, pack it with all of the author's mods (dev/experimental/sl2) and start camera NAME (default sl) with it, mod ON
SP=/Users/jovanxin/a7iii-lab; R=${1:-sl}
export BIONZ_ROOT=$SP/ext/bionz_alex MLV2_ROOT=$SP/ext/prism/tools/native_camera/mlv2
cd $SP/dev && ../re_venv/bin/python src/shot_lab/build_shot_lab.py && ../re_venv/bin/python tools/cinema/build_lab_pack.py experimental/sl2 --add src/shot_lab/build/ShotLab.mod --version sl2 | grep "ShotLab.mod  " || exit 1
rm -rf $SP/t/build_$R; cp -Rc src/shot_lab/build $SP/t/build_$R
C=take; zsh $SP/tools/cam.sh list | grep -q ": $R since" && C=reload
zsh $SP/tools/cam.sh $C $R experimental/sl2 > $SP/t/take_$R.txt 2>&1 || zsh $SP/tools/cam.sh reload $R experimental/sl2 > $SP/t/take_$R.txt 2>&1 || { tail -5 $SP/t/take_$R.txt; exit 1; }
PORT=$(sed -n 's/^place.*port \([0-9]*\).*/\1/p' $SP/t/take_$R.txt | head -1)
zsh $SP/tools/slon.sh $R $PORT 2 0 >> $SP/t/take_$R.txt 2>&1; tail -7 $SP/t/take_$R.txt; echo "port $PORT"
