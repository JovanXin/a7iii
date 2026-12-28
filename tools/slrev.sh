#!/bin/zsh
# slrev.sh : the reviewer's fault tests (t/review_sl/rev) on the current Shot Lab build, in parallel parts (at most 7 at once). Prints what went wrong and the sums.
SP=/Users/jovanxin/a7iii-lab; R=$SP/t/review_sl/rev; T=$(mktemp -d $SP/t/slrev.XXXXXX) || exit 1
export BIONZ_ROOT=$SP/ext/bionz_alex MLV2_ROOT=$SP/ext/prism/tools/native_camera/mlv2 FW_LIB=$SP/fw404/lib SL_SRC=$SP/dev/src/shot_lab MOD_PATH=$SP/dev/src/shot_lab/build/ShotLab.mod
cp $R/*.py $T/; cd $T
L='(40, 1000, 2500, 4000)'
for l in 1000 2500 4000; do sed "s/$L/($l,)/" c3e.py > c3e_$l.py; done; sed "s/$L/(40, 2500)/" c3d.py > c3d_a.py; rm c3e.py c3d.py c10.py c4.py
sed 's/in (False, True):/in (False,):/' c2.py > c2_a.py; sed 's/in (False, True):/in (True,):/' c2.py > c2_b.py; rm c2.py
ls c*.py | xargs -P 7 -I{} sh -c '/usr/bin/time -p '$SP'/re_venv/bin/python {} > {}.out 2> {}.err; echo "exit $?" >> {}.err'
for f in c*.py.out; do
  e=$(sed -n 's/^exit //p' ${f%.out}.err); s=$(sed -n 's/^real //p' ${f%.out}.err)
  print -- "== ${f%.py.out}: exit $e, $s s, $(grep -c 'LOST\|WRONG\|STILL ON\|NOT BACK' $f) bad lines"
  grep 'LOST\|WRONG\|STILL ON\|NOT BACK\|^ *worst\| of [0-9]*$' $f | cut -c1-230 | head -${1:-9}; [[ $e = 0 ]] || grep -v '^real\|^user\|^sys' ${f%.out}.err | tail -4
done
rm -rf $T
