import sys,time; sys.path.insert(0,"/Users/jovanxin/a7iii-lab/tools")
from gdbr import *
g=Gdb(int(sys.argv[1])); t0=time.time(); lim=float(sys.argv[2]); W=[int(x,16) for x in sys.argv[3:]]
for a in W: print("watch",hex(a),g.watch(a))
last={}; n=0
while time.time()-t0<lim and n<400:
    p=g.cont(max(1,lim-(time.time()-t0)))
    if p is None: break
    th=thread_of(p); r=g.regs(th); 
    for a in W:
        v=g.u32(a)
        if v!=last.get(a): print(f"{time.time()-t0:6.1f}s {a:08x} = {v if v is None else hex(v)}  pc={r[15]:08x} lr={r[14]:08x} r0={r[0]:x} r1={r[1]:x}"); last[a]=v; n+=1
for a in W: g.unwatch(a)
g.detach(); print("done")
