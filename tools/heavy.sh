#!/bin/zsh
# One heavy job at a time on this 16 GB Mac: zsh ~/a7iii-lab/tools/heavy.sh NAME command...
# Heavy = the virtual camera, full test suites, 24-megapixel merges, Xcode builds, a simulator. Waits for its turn, needs 5 GB of free disk.
L=/Users/jovanxin/a7iii-lab/.heavy; me=$1; shift
while ! mkdir $L 2>/dev/null; do
  p=$(cat $L/pid 2>/dev/null); if [[ -n $p ]] && ! kill -0 $p 2>/dev/null; then rm -f $L/pid $L/name; rmdir $L 2>/dev/null; continue; fi
  sleep 3
done
echo $$ > $L/pid; echo "$me $(date +%H:%M)" > $L/name
trap 'rm -f $L/pid $L/name; rmdir $L 2>/dev/null' EXIT INT TERM
f=$(df -m / | tail -1 | awk '{print $4}'); if (( f < 5000 )); then echo "heavy.sh: only $f MB of disk free, not started" >&2; exit 75; fi
nice -n 10 "$@"
