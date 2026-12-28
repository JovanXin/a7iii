"""calls.py RUN PORT SECONDS --at LIB:HEX=NAME ... -- KEY[:ms] ... : break on functions, print arguments, caller and (when --ret) results.
--set NAME=VALUE writes Shot Lab state first; saves are faked at each full-press release unless --nofake."""
import sys,time,threading,subprocess,re,struct,os
SP="/Users/jovanxin/a7iii-lab"; sys.path[:0]=[SP+"/tools",SP+"/dev/src/shot_lab"]; os.environ["FW_LIB"]=SP+"/fw404/lib"
a=sys.argv[1:]; sys.argv=["x"]
from gdbr import *
import test_shot_lab_unicorn as t
run,port,secs=a[0],int(a[1]),float(a[2]); a=a[3:]; at=[]; sets=[]; ret=False; fake=True; keys=[]
while a:
    x=a.pop(0)
    if x=="--at": at.append(a.pop(0))
    elif x=="--set": sets.append(a.pop(0).split("="))
    elif x=="--ret": ret=True
    elif x=="--nofake": fake=False
    elif x=="--": keys=a; break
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
base=lo["libObj.so"]; site=base+0x863fac; FN={site:"EVENT"}
for s in at:
    l,r=s.split(":"); h,n=r.split("="); FN[lo[l+".so"]+int(h,16)]=n
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True); g=Gdb(port); t0=time.time(); st=None; rets={}
for x in FN: g.bp(x)
def presser(): time.sleep(1.0); subprocess.run(E+["key"]+keys,capture_output=True)
threading.Thread(target=presser,daemon=True).start()
while time.time()-t0<secs:
    p=g.cont(max(0.3,secs-(time.time()-t0)))
    if p is None: break
    th=thread_of(p); r=g.regs(th); pc=r[15]; now=time.time()-t0
    if pc==site:
        if st is None:
            h=g.u32(site+8); st=(h&~1)-t.SYMS["sl_push_hook"]+((len(t.MODF["code"])+3)&~3)
            for k,v in sets: g.cmd("M%x,4:%s"%(st+t.F[k],struct.pack("<I",int(v,0)).hex()))
        m=g.mem(r[5],16); eid,=struct.unpack("<I",m[4:8])
        if eid not in (0x17005007,0x15070310,0x150701a0): print(f"{now:6.2f} EVENT {eid:08x} type {m[8]} run={g.u32(st+t.F['run'])}",flush=True)
        if fake and eid==0x15010031: s=g.u32(st+t.F["saves"])+1; g.cmd("M%x,4:%s"%(st+t.F["saves"],struct.pack("<I",s).hex()))
    elif pc in FN:
        print(f"{now:6.2f}    {FN[pc]:22} r0={r[0]:x} r1={r[1]:x} r2={r[2]:x} r3={r[3]:x} from {nm(r[14])}",flush=True)
        if ret and (r[14]&~1) not in FN and (r[14]&~1) not in rets: rets[r[14]&~1]=FN[pc]; g.bp(r[14]&~1)
    elif pc in rets:
        print(f"{now:6.2f}    = {rets[pc]:20} -> {r[0]:x}",flush=True); g.rmbp(pc); del rets[pc]; continue
    g.rmbp(pc); g.step(th); g.bp(pc)
for x in list(FN)+list(rets): g.rmbp(x)
g.detach(); print("done")
