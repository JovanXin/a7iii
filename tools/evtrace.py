"""evtrace.py RUN PORT SECONDS KEY[:ms] ... : press keys on the virtual camera and list every UI event that passes EventManager::push."""
import sys, time, threading, subprocess, re
SP="/Users/jovanxin/a7iii-lab"; sys.path.insert(0, SP+"/tools")
from gdbr import *
run, port, secs, keys = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4:]
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); echo PID=$P; grep libObj.so /proc/$P/maps | grep r-xp","20"],capture_output=True,text=True).stdout
print(o.strip()[:300])
base=int(re.search(r"([0-9a-f]{8})-[0-9a-f]{8} r-xp 0+ ",o)[1],16); print("libObj base",hex(base))
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
g=Gdb(port); site=base+0x863fac; code=g.mem(site,12)
print("bytes at hook site:",code.hex()); 
save=base+0x8cb0f8
print("bp",g.bp(site),g.bp(save)); t0=time.time(); out=[]
def presser():
    time.sleep(1.0)
    subprocess.run(E+["key"]+keys,capture_output=True)
threading.Thread(target=presser,daemon=True).start()
while time.time()-t0<secs:
    p=g.cont(max(0.5,secs-(time.time()-t0)))
    if p is None: break
    th=thread_of(p); r=g.regs(th)
    if r[15]==save:
        print(f"{time.time()-t0:6.2f}s *** WriteStillComp r0={r[0]:08x} r1={r[1]:08x} lr={r[14]-base:x} thread={th}",flush=True)
        g.rmbp(save); g.step(th); g.bp(save); continue
    ev=r[5]; m=g.mem(ev,0x10)
    if len(m)==16: print(f"{time.time()-t0:6.2f}s id={struct.unpack('<I',m[4:8])[0]:08x} type={m[8]} thread={th}",flush=True)
    if len(m)==16:
        vt,eid=struct.unpack("<II",m[:8]); out.append((time.time()-t0,eid,m[8],m[9],r[8],th,r[14]))
    g.rmbp(site); g.step(th); g.bp(site)
g.rmbp(site); g.rmbp(save); g.detach()
print("done")
