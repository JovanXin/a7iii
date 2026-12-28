"""bt.py RUN PORT SECONDS ID[,ID..] KEY[:ms] ... : who posts these UI events? Prints the return addresses on the stack at the first push of each id."""
import sys,time,threading,subprocess,re,struct
SP="/Users/jovanxin/a7iii-lab"; sys.path.insert(0,SP+"/tools")
from gdbr import *
run,port,secs=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]); ids=[int(x,16) for x in sys.argv[4].split(",")]; keys=sys.argv[5:]
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep r-xp /proc/$P/maps","25"],capture_output=True,text=True).stdout
segs=[]
for l in o.splitlines():
    m=re.match(r"([0-9a-f]{8})-([0-9a-f]{8}) r-xp ([0-9a-f]{8}) \S+ \d+\s+(\S+)",l)
    if m: segs.append((int(m[1],16),int(m[2],16),int(m[3],16),m[4].split("/")[-1]))
lo={}
for a,b,off,n in segs: lo[n]=min(lo.get(n,1<<32),a-off)
def nm(x):
    for a,b,off,n in segs:
        if a<=x<b: return f"{n}+{x-lo[n]:x}"
base=lo["libObj.so"]; subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
g=Gdb(port); site=base+0x863fac; g.bp(site); t0=time.time(); seen=set()
def presser(): time.sleep(1.0); subprocess.run(E+["key"]+keys,capture_output=True)
threading.Thread(target=presser,daemon=True).start()
while time.time()-t0<secs and len(seen)<len(ids):
    p=g.cont(max(0.3,secs-(time.time()-t0)))
    if p is None: break
    th=thread_of(p); r=g.regs(th); m=g.mem(r[5],16); eid,=struct.unpack("<I",m[4:8])
    if eid in ids and eid not in seen:
        seen.add(eid); print(f"--- {eid:08x} event {m.hex()} push lr {nm(r[14])}")
        w=struct.unpack("<200I",g.mem(r[13],800)); out=[]
        for i,x in enumerate(w):
            if not x&1: continue
            n=nm(x&~1)
            if not n: continue
            c=g.mem((x&~1)-4,4)
            if len(c)==4 and ((c[1]&0xf8)==0xf0 or (c[3]&0xff)==0x47 and (c[2]&0x80)): out.append(f"  sp+{i*4:03x} {n}")
        print("\n".join(out[:28]),flush=True)
    g.rmbp(site); g.step(th); g.bp(site)
g.rmbp(site); g.detach(); print("done")
