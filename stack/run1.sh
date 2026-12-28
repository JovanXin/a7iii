#!/bin/bash
# one full-size run as the user starts it: run1.sh NAME MODE [options] FILES -> time and peak memory into full_results.txt
name="$1"; shift
/usr/bin/time -l ~/a7iii-mods/stack-photos.sh "$@" > ~/a7iii-lab/stack/full_$name.txt 2>&1; code=$?
awk -v n="$name" -v c=$code '/ real /{t=$1} /maximum resident/{r=$1} /peak memory footprint/{p=$1} END{printf "%-12s exit %d  %6.1f s  peak memory %.2f GB (footprint %.2f GB)\n",n,c,t,r/1e9,p/1e9}' ~/a7iii-lab/stack/full_$name.txt | tee -a ~/a7iii-lab/stack/full_results.txt
