#!/bin/zsh
# many random users for Pre-Capture.  pcplay.sh SECONDS [FIRST_SEED] [PROCESSES]
export FW_LIB=/Users/jovanxin/a7iii-lab/fw404/lib
cat > /Users/jovanxin/a7iii-lab/t/pcplay.py <<'PY'
import sys,time,traceback
sys.path.insert(0,"/Users/jovanxin/a7iii-lab/dev/src/pre_capture")
import test_pre_capture_unicorn as T
sec,first,k,n=int(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4])
t,s,ok,ph,sv=time.time(),first+k,0,0,0
while time.time()-t<sec:
    grain=(0,0,2000,300,40)[s//n%5]
    try:
        c=T.play(s,grain); ok+=1; ph+=len(c.photos); sv+=len(c.saved)
    except Exception as e:
        print(f"FAIL seed {s} grain {grain}: {type(e).__name__} {str(e)[:330]}",flush=True)
    s+=n
print(f"process {k}: {ok} users fine, {ph} photos, {sv} saved")
PY
n=${3:-5}
for k in $(seq 0 $((n-1))); do /Users/jovanxin/a7iii-lab/re_venv/bin/python /Users/jovanxin/a7iii-lab/t/pcplay.py $1 ${2:-1000} $k $n & done; wait
