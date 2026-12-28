#!/bin/zsh
# slmany.sh NAME PORT FILE : many slgo.sh runs, one per line of FILE: "OUT DIALKEY CFG CFG4 SECONDS KEYS..." ; prints each log in one line
SP=/Users/jovanxin/a7iii-lab; cd $SP
while read -r o d c0 c4 s k; do [[ -z $o || $o == \#* ]] && continue
  echo "== $o: $(zsh tools/slgo.sh $1 $2 $d $c0 $c4 $s $o ${=k} 2>&1 | grep -v '^t/' | tr '\n' ' ' | sed 's/sl_//g')"
done < $3
