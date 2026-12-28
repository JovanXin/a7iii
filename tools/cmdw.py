"""cmdw.py RUN PORT SECONDS [--ev] -- KEY[:ms] ... : every command sent to a camera object, with its parameters and sender (by name), while keys are pressed."""
import sys,time,threading,subprocess,re,struct
SP="/Users/jovanxin/a7iii-lab"; sys.path[:0]=[SP+"/tools"]
from gdbr import *
a=sys.argv[1:]; run,port,secs=a[0],int(a[1]),float(a[2]); a=a[3:]; ev="--ev" in a; keys=a[a.index("--")+1:]
N={}
for l in open(SP+"/fw404/names.txt"):
    x=l.split()
    if len(x)>=3: N[(x[0],int(x[1],16))]=x[2]
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep r-xp /proc/$P/maps","25"],capture_output=True,text=True).stdout
segs=[(int(m[1],16),int(m[2],16),int(m[3],16),m[4].split("/")[-1]) for m in (re.match(r"([0-9a-f]{8})-([0-9a-f]{8}) r-xp ([0-9a-f]{8}) \S+ \d+\s+(\S+)",l) for l in o.splitlines()) if m]
lo={}
for x,y,off,n in segs: lo[n]=min(lo.get(n,1<<32),x-off)
def nm(x):
    x&=~1
    for p,q,off,n in segs:
        if p<=x<q: return f"{n[:-3]}+{x-lo[n]:x}"
    return hex(x)
M=lo["libMWF.so"]; site=lo["libObj.so"]+0x863fac
CT,AP,AS,SY,RL=M+0x20774,M+0x20848,M+0x24448,M+0x2437c,M+0x20966
B=[CT,AP,AS,SY,RL]+([site] if ev else [])
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True); g=Gdb(port); t0=time.time(); msg={}
for x in B: g.bp(x)
threading.Thread(target=lambda:(time.sleep(1.0),subprocess.run(E+["key"]+keys,capture_output=True)),daemon=True).start()
while time.time()-t0<secs:
    p=g.cont(max(0.3,secs-(time.time()-t0)))
    if p is None: break
    th=thread_of(p); r=g.regs(th); pc=r[15]; now=time.time()-t0
    if pc==CT: msg[r[0]]=(r[1],r[2],[])
    elif pc==AP and r[0] in msg:
        w=struct.unpack("<3I",g.mem(r[2],12).ljust(12,b"\0")); msg[r[0]][2].append((r[1],w[0]))
    elif pc==RL and r[0] in msg: msg[r[0]][2].append((r[1],struct.unpack("<I",g.mem(r[2],4))[0]))
    elif pc in (AS,SY):
        c=msg.pop(r[1],None)
        if c and not (0x6500<=c[1]<0x6600 or 0x7500<=c[1]<0x7800): pass
        elif c: print(f"{now:6.2f} {'SYNC ' if pc==SY else 'ASYNC'} {c[1]:04x} {N.get(('M',c[1]),'?')[6:]}  "+"  ".join(f"{N.get(('P',i),'%x'%i)[8:]}={w:#x}" for i,w in c[2])+f"   from {nm(r[14])}",flush=True)
    elif pc==site:
        m=g.mem(r[5],16); eid,=struct.unpack("<I",m[4:8])
        if eid not in (0x17005007,0x15070310,0x150701a0): print(f"{now:6.2f}       EVENT {eid:08x} type {m[8]} {N.get(('M',eid&0xffff),'') if eid>>16==0x3100 else ''}",flush=True)
    g.rmbp(pc); g.step(th); g.bp(pc)
for x in B: g.rmbp(x)
g.detach(); print("done")
