"""post.py RUN PORT EVENT[:type] ... : make Shot Lab's own thread push events into Sony's queue (Sony's EventManager::push).
Needs the mod switched ON. Values are hex. Waits 0.7 s between them."""
import sys, os, time, subprocess, re
SP="/Users/jovanxin/a7iii-lab"; sys.path[:0]=[SP+"/tools",SP+"/dev/src/shot_lab"]
os.environ["FW_LIB"]=SP+"/fw404/lib"; a=sys.argv[1:]; sys.argv=["x"]
if os.path.exists(SP+"/t/build_%s/ShotLab.mod"%a[0]): os.environ["MOD_PATH"]=SP+"/t/build_%s/ShotLab.mod"%a[0]     # the build this camera runs
from gdbr import *
import test_shot_lab_unicorn as t
run,port,evs=a[0],int(a[1]),a[2:]
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep libObj.so /proc/$P/maps | grep r-xp","20"],capture_output=True,text=True).stdout
base=int(re.search(r"([0-9a-f]{8})-[0-9a-f]{8} r-xp 00000000 .*?/libObj\.so",o)[1],16); d=base-0x062C0000
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
g=Gdb(port); site=base+0x863fac; g.bp(site); p=g.cont(20); th=thread_of(p); g.regs(th)
h=g.u32(site+8); st=(h&~1)-t.SYMS["sl_push_hook"]+((len(t.MODF["code"])+3)&~3); mod=(h&~1)-t.SYMS["sl_push_hook"]
if g.u32(st+8)!=0x31424c53: g.rmbp(site); g.detach(); sys.exit("the mod is not ON")
g.rmbp(site); g.step(th)
tick=mod+(t.SYMS["tick"]&~1)
A_NEW,A_CTOR,A_PUSH=0,0,0
import struct as S
MGR,NEW,CTOR,PUSH=[int(x,16) for x in os.environ["POST_ADDRS"].split(",")]        # reference addresses, from shot_lab_trampoline.S
def call(th,fn,args,keep):
    """run fn(args) on this stopped thread, then put its registers back"""
    r=list(keep); 
    for i,v in enumerate(args): r[i]=v&0xffffffff
    ret=tick; r[14]=ret|1; r[15]=fn&~1; cpsr=keep[16]
    cpsr=(cpsr|0x20) if fn&1 else (cpsr&~0x20); cpsr&=~0x0600fc00
    g.cmd("Hg"+th); 
    for i in list(range(16)): g.cmd("P%x=%s"%(i,S.pack("<I",r[i]).hex()))
    g.cmd("P19=%s"%S.pack("<I",cpsr).hex())
    while True:
        p=g.cont(15)
        if p is None: raise SystemExit("call did not come back")
        if thread_of(p) and g.regs(thread_of(p))[15]&~1==tick and g.regs(thread_of(p))[13]==keep[13]: return g.regs(thread_of(p))[0],thread_of(p)
g.bp(tick)
for e in evs:
    ident,typ=(e.split(":")+["4"])[:2]; ident=int(ident,16); typ=int(typ,16)
    p=g.cont(20); th=thread_of(p); keep=g.regs(th); cp=S.unpack("<I",bytes.fromhex(g.cmd("p19")))[0]; k=keep+[cp]
    mgr=g.u32(MGR+d); ev,th=call(th,NEW+d,[0x10],k); _,th=call(th,CTOR+d,[ev,ident,typ,1],k); _,th=call(th,PUSH+d,[mgr,ev,1],k)
    g.cmd("Hg"+th)
    for i in range(16): g.cmd("P%x=%s"%(i,S.pack("<I",keep[i]).hex()))
    g.cmd("P19=%s"%S.pack("<I",cp).hex())
    print("posted %08x type %x (event at %x)"%(ident,typ,ev),flush=True)
    g.rmbp(tick); g.step(th); t0=time.time()
    while time.time()-t0<0.7: g.cont(0.7)
    g.bp(tick)
g.rmbp(tick); g.detach(); print("done")
