#!/bin/zsh
# Makes small High 4:2:2 10-bit clips, damages them on purpose in four ways and looks whether check-clip.sh names the right frames.
emulate -L zsh; D=${0:A:h}; T=$(mktemp -d ${TMPDIR:-/tmp}/clipXXXX); trap "rm -rf $T" EXIT; bad=0
# a real picture of an A7 III (sample in the third-party repo), slowly panned, with noise: natural colours, natural detail
SRC=(-f lavfi -i "movie=$D/theirs/tests/10bit/hd50_8bit_graded.jpg,loop=80:1,setpts=N/(24000/1001)/TB,fps=24000/1001,scale=2304:1296,crop=1920:1080:x='n*4':y='n*2',noise=c0s=8:c0f=t:c1s=2:c1f=t:c2s=2:c2f=t,format=yuv422p10le,trim=end_frame=72")
X=(-c:v libx264 -profile:v high422 -preset ultrafast -b:v 60M -g 12 -bf 2 -an -y -v error)
ffmpeg $SRC $X $T/clean.mp4
# their fault: colour of the right half replaced by the brightness detail, every frame, perfectly decodable
ffmpeg $SRC -vf "geq=lum='lum(X,Y)':cb='if(gte(X,W/2),lum(X/SW,Y/SH),cb(X,Y))':cr='if(gte(X,W/2),1023-lum(X/SW,Y/SH),cr(X,Y))'" $X $T/half.mp4
# the REAL fault: the frame their repository shows as proof of 4K 4:2:2 (it is full of it), as a clip that decodes without any message
ffmpeg ${SRC/hd50_8bit/4k25_10bit} $X $T/real.mp4 2>/dev/null || ffmpeg "${(@)SRC//hd50_8bit/4k25_10bit}" $X $T/real.mp4
# the mild form: the right half only slightly magenta, no noise at all
ffmpeg $SRC -vf "geq=lum='lum(X,Y)':cb='cb(X,Y)+if(gte(X,W/2),24,0)':cr='cr(X,Y)+if(gte(X,W/2),40,0)'" $X $T/tint.mp4
# a hard cut to the mirrored picture at frame 36: normal editing, must not be reported
ffmpeg $SRC -vf "hflip=enable=gte(n\\,36)" $X $T/cut.mp4
# one frame with a torn block, perfectly decodable
ffmpeg $SRC -vf "drawbox=x=900:y=300:w=500:h=300:color=magenta:t=fill:enable='eq(n,30)'" $X $T/flash.mp4
# one thin row of blocks blacked out in one frame: too weak for a verdict, must be on the list to look at
ffmpeg $SRC -vf "drawbox=x=0:y=300:w=960:h=16:color=black:t=fill:enable='eq(n,30)'" $X $T/row.mp4
# broken data: 400 bytes overwritten in the middle of frame 40's packet
python3 -I - $T <<'PY'
import json, subprocess, sys
T = sys.argv[1]; d = bytearray(open(T + "/clean.mp4", "rb").read())
k = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,pos,size", "-of", "json", T + "/clean.mp4"], capture_output=True, text=True).stdout)["packets"]
q = min(k, key=lambda x: abs(float(x["pts_time"]) - k0) if (k0 := 40 * 1001 / 24000 + min(float(y["pts_time"]) for y in k)) else 0)
a = int(q["pos"]) + int(q["size"]) // 2; d[a:a + 400] = bytes((i * 37 + 11) & 255 for i in range(400)); open(T + "/broken.mp4", "wb").write(d)
PY
ck() { local n=$1 want=$2 pat=$3; $D/check-clip.sh $T/$n.mp4 $T/$n > $T/$n.txt 2>&1; local rc=$?
  if [[ $rc == $want ]] && { [[ -z $pat ]] || grep -qE "$pat" $T/$n.txt }; then echo "ok    $n: $(grep RESULT $T/$n.txt)"; else echo "FAIL  $n (exit $rc)"; cat $T/$n.txt; bad=1; fi }
ck clean 0 "no damage found in 7[12] frames"
ck cut 0 "no damage found"
ffmpeg -v error -y -ss 0.7 -i $T/clean.mp4 -c copy $T/trim.mp4          # cut without re-encoding: hidden frames at the start are normal
ck trim 0 "no damage found"
ck half 1 "frame 0 .*COLOUR (noise in the right half|break)"
ck real 1 "COLOUR"
ck tint 1 "frame 0 .*COLOUR break"
ck flash 1 "frame 30 .*FLASH"
ck row 0 "Look at these too.* frame 30 "
ck broken 1 "frame (3[6-9]|4[0-4]) .*(DECODE|FLASH)"
[[ -s $T/flash/frame_30.jpg && -s $T/row/look_30.jpg && -s $T/clean/overview.jpg ]] && echo "ok    pictures written" || { echo "FAIL  pictures"; bad=1; }
grep -c . $T/half/decode_errors.txt | sed 's/^/      ffmpeg messages on the visibly broken "half" clip: /'
exit $bad
