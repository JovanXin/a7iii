#!/bin/bash
# like bg.sh, but runs the tests of the published version in the repo
cd ~/a7iii-mods/tools/stack/tests || exit 1
for t in "$@"; do s=$(date +%s); ~/a7iii-lab/stack/py $t.py > ~/a7iii-lab/stack/pub_$t.txt 2>&1; echo "exit $? after $(( $(date +%s) - s )) s" >> ~/a7iii-lab/stack/pub_$t.txt; done
