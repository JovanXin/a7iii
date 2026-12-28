"""stk.py RUN PORT SECS LIB:HEX N KEY... : at the Nth.. first hits of a function print the return addresses on the stack (heuristic) and the arguments' memory"""
import sys,time,threading,subprocess,re,struct
SP="/Users/jovanxin/a7iii-lab"; sys.path[:0]=[SP+"/tools"]
from gdbr import *
run,port,secs,at,n=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]),sys.argv[4],int(sys.argv[5]); keys=sys.argv[6:]
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep r-xp /proc/$P/maps","25"],capture_output=True,text=True).stdout
segs=[(int(m[1],16),int(m[2],16),int(m[3],16),m[4].split("/")[-1]) for m in (re.match(r"([0-9a-f]{8})-([0-9a-f]{8}) r-xp ([0-9a-f]{8}) \S+ \d+\s+(\S+)",l) for l in o.splitlines()) if m]
lo={}
for x,y,off,nn in segs: lo[nn]=min(lo.get(nn,1<<32),x-off)
def nm(x):
    x&=~1
    for p,q,off,nn in segs:
        if p<=x<q: return f"{nn[:-3]}+{x-lo[nn]:x}"
    return None
l,h=at.split(":"); A=lo[l+".so"]+int(h,16)
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True); g=Gdb(port); t0=time.time(); g.bp(A); k=0
threading.Thread(target=lambda:(time.sleep(1.0),subprocess.run(E+["key"]+keys,capture_output=True)),daemon=True).start()
while time.time()-t0<secs and k<n:
    p=g.cont(max(0.3,secs-(time.time()-t0)))
    if p is None: break
    th=thread_of(p); r=g.regs(th)
    if r[15]!=A: g.step(th); continue
    k+=1; print(f"--- hit {k} at {time.time()-t0:.2f}  regs "+" ".join("%x"%v for v in r[:13])+f" lr {nm(r[14]) or hex(r[14])}")
    s=g.mem(r[13],4096) or g.mem(r[13],2048); out=[]
    for i in range(0,len(s)-3,4):
        v,=struct.unpack_from("<I",s,i); m=nm(v) if v&1 else None
        if m:
            b=g.mem((v&~1)-4,4)
            if len(b)==4:
                hi,lw=struct.unpack("<HH",b)
                if (hi&0xf800)==0xf000 and (lw&0xc000)==0xc000 or (lw&0xff87)==0x4780: out.append(f"{i:x}:{m}")
    print("   "+"  ".join(out[:46]))
    g.rmbp(A); g.step(th); g.bp(A)
g.rmbp(A); g.detach()
