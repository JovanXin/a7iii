#!/bin/zsh
trap 'zsh /Users/jovanxin/a7iii-lab/tools/cam.sh free hud' EXIT INT TERM
for t in 48 16; do
  if [[ $t == 48 ]]; then zsh /Users/jovanxin/a7iii-lab/tools/cam.sh take hud /Users/jovanxin/a7iii-lab/dev/port/hud/pack48 || exit 1; else zsh /Users/jovanxin/a7iii-lab/tools/cam.sh reload hud /Users/jovanxin/a7iii-lab/dev/port/hud/pack16 || exit 1; fi
  x=(base tiles red); [[ $t == 48 ]] && x=(base tiles red fnoff fnset)
  /Users/jovanxin/a7iii-lab/re_venv/bin/python -u /Users/jovanxin/a7iii-lab/dev/port/hud/tests/hud_cam.py $t $x
done
