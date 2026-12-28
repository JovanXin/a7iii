#!/bin/bash
# runs tests one after the other at low priority; results in log_NAME.txt
cd ~/a7iii-lab/stack/dev/tests
for t in "$@"; do s=$(date +%s); ~/a7iii-lab/stack/py $t.py > ~/a7iii-lab/stack/log_$t.txt 2>&1; echo "exit $? after $(( $(date +%s) - s )) s" >> ~/a7iii-lab/stack/log_$t.txt; done
echo finished >> ~/a7iii-lab/stack/log_$1.txt
