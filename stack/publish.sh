#!/bin/bash
# Copies the tested development version into the repo. Only files that changed; nothing is removed.
cd ~/a7iii-lab/stack/dev || exit 1
for f in stackphotos/*.py tests/*.py stack.py README.md requirements.txt requirements.in; do
  [ -f "$f" ] || continue
  cmp -s "$f" ~/a7iii-mods/tools/stack/"$f" || { cp -p "$f" ~/a7iii-mods/tools/stack/"$f.new" && mv ~/a7iii-mods/tools/stack/"$f.new" ~/a7iii-mods/tools/stack/"$f" && echo "updated $f"; }
done
