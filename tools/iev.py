"""iev.py RUN PORT SECONDS KEY[:ms] ... : what the key driver hands to InputService (callback_convert / callback_direct / ..., with the event struct)"""
import sys,time,threading,subprocess,re,struct
SP="/Users/jovanxin/a7iii-lab"; sys.path.insert(0,SP+"/tools")
from gdbr import *
run,port,secs=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]); keys=sys.argv[4:]
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep r-xp /proc/$P/maps","25"],capture_output=True,text=True).stdout
segs=[(int(m[1],16),int(m[2],16),int(m[3],16),m[4].split("/")[-1]) for m in (re.match(r"([0-9a-f]{8})-([0-9a-f]{8}) r-xp ([0-9a-f]{8}) \S+ \d+\s+(\S+)",l) for l in o.splitlines()) if m]
lo={}
for a,b,off,n in segs: lo[n]=min(lo.get(n,1<<32),a-off)
def nm(x):
    for a,b,off,n in segs:
        if a<=x<b: return f"{n}+{x-lo[n]:x}"
    return hex(x)
base=lo["libObj.so"]; subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
FN={0x116d18:"convert",0x116c20:"direct*",0x116c10:"direct",0x116bc4:"direct_nomss",0x116264:"convert_cap",0x113c18:"to_servant",0x883d40:"infra",0x863fac:"PUSH",0x116d24:"convert_tail"}
g=Gdb(port); t0=time.time(); last=t0
for a in FN: g.bp(base+a)
def presser(): time.sleep(1.0); subprocess.run(E+["key"]+keys,capture_output=True)
threading.Thread(target=presser,daemon=True).start()
while time.time()-t0<secs:
    p=g.cont(max(0.3,secs-(time.time()-t0)))
    if p is None: break
    th=thread_of(p); r=g.regs(th); a=r[15]-base; n=FN.get(a,"?"); now=time.time()-t0
    if n=="PUSH":
        m=g.mem(r[5],16); eid,=struct.unpack("<I",m[4:8])
        if eid not in (0x17005007,0x15070310) and eid>>16 in (0x1501,0x1507): print(f"{now:6.2f}        push {eid:08x} type {m[8]} dest {m[9]}",flush=True)
    else:
        ptr=r[0] if n in("to_servant","infra") else r[1]
        w=g.mem(ptr,40); print(f"{now:6.2f} {n:12} r0={r[0]:x} r1={r[1]:x} lr={nm(r[14]&~1)} ev="+(" ".join("%x"%x for x in struct.unpack("<10I",w)) if len(w)==40 else "?"),flush=True)
    g.rmbp(r[15]); g.step(th); g.bp(r[15])
for a in FN: g.rmbp(base+a)
g.detach(); print("done")
