# sheet.sh out.png height a.png b.png ... : pictures side by side, all of one height
out=$1;h=$2;shift 2;i=0;in="";f="";l=""
for p in "$@";do in="$in -i $p";f="$f[$i:v]scale=-2:$h,pad=iw+16:ih:8:0:0x5a5a5a[v$i];";l="$l[v$i]";i=$((i+1));done
ffmpeg -v error -y $in -filter_complex "$f${l}hstack=inputs=$i" -frames:v 1 $out
