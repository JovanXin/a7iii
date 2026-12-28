#!/bin/zsh
# control in one boot: patched HUD, its repaint allowed / switched off from outside / allowed
clean() { zsh /Users/jovanxin/a7iii-lab/tools/cam.sh free hud; p=$(cat /Users/jovanxin/a7iii-lab/emu/hud/pid 2>/dev/null); [[ -n $p ]] && ps -ww -o command= -p $p 2>/dev/null | grep -q "emu/hud/" && { kill $p; echo "stopped my own leftover camera $p"; } }
trap clean EXIT INT TERM
zsh /Users/jovanxin/a7iii-lab/tools/cam.sh take hud /Users/jovanxin/a7iii-lab/dev/port/hud/pack48
if ! /Users/jovanxin/a7iii-lab/re_venv/bin/python -u /Users/jovanxin/a7iii-lab/tools/emu.py -r hud sh 'ls /tmp_bt/mods | wc -l' 20 | grep -q "exit 0"; then
  echo "== retry"; p=$(cat /Users/jovanxin/a7iii-lab/emu/hud/pid 2>/dev/null); [[ -n $p ]] && ps -ww -o command= -p $p | grep -q "emu/hud/" && kill $p; sleep 3
  zsh /Users/jovanxin/a7iii-lab/tools/cam.sh reload hud /Users/jovanxin/a7iii-lab/dev/port/hud/pack48 || exit 1
fi
/Users/jovanxin/a7iii-lab/re_venv/bin/python -u /Users/jovanxin/a7iii-lab/dev/port/hud/tests/hud_cam.py ab ab
