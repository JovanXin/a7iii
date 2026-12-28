"""slrun.py RUN PORT SECONDS [--set NAME=VALUE ...] [--nofake] [--cmds] [--quiet N] KEY[:ms] ... : Shot Lab in the virtual camera.
Presses keys, lists every key event, pretends a photo was saved each time the full press is let go (unless --nofake),
and with --cmds lists the mod's own commands to the camera object with the answer to each. Stops N s after the last event (12)."""
import sys, time, threading, subprocess, re, os
SP="/Users/jovanxin/a7iii-lab"; sys.path[:0]=[SP+"/tools",SP+"/dev/src/shot_lab"]
os.environ["FW_LIB"]=SP+"/fw404/lib"; a=sys.argv[1:]; sys.argv=["x"]
if os.path.exists(SP+"/t/build_%s/ShotLab.mod"%a[0]): os.environ["MOD_PATH"]=SP+"/t/build_%s/ShotLab.mod"%a[0]     # the build this camera runs
from gdbr import *
import test_shot_lab_unicorn as t
run,port,secs=a[0],int(a[1]),float(a[2]); a=a[3:]; sets=[]; fake=True; cmds=False; quiet=12.0; every=False; pre=False; npre=0
while a and a[0].startswith("--"):
    if a[0]=="--set": sets.append(a[1].split("=")); a=a[2:]
    elif a[0]=="--nofake": fake=False; a=a[1:]
    elif a[0]=="--cmds": cmds=True; a=a[1:]
    elif a[0]=="--all": every=True; a=a[1:]
    elif a[0]=="--pre": pre=True; a=a[1:]          # turn the mod's 1st and 4th notice per shot into Sony's 0x15070010 / 0x15070240
    elif a[0]=="--quiet": quiet=float(a[1]); a=a[2:]
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep -E 'libObj.so|libMWF.so' /proc/$P/maps | grep r-xp","20"],capture_output=True,text=True).stdout
lib={}
for l in o.splitlines():
    m=re.match(r"([0-9a-f]{8})-[0-9a-f]{8} r-xp 00000000 .*?/(lib\w+)\.so",l)
    if m: lib[m[2]]=int(m[1],16)
base,mwf=lib["libObj"],lib["libMWF"]
def nm(x):
    for k,v,n in (("libObj",base,0x1400000),("libMWF",mwf,0x42000)):
        if v<=x<v+n: return "%s+%x"%(k,x-v)
    return "%x"%x
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
g=Gdb(port); site=base+0x863fac; g.bp(site); t0=time.time(); last=t0; st=None; pend={}
S_CALL,S_RET,A_IN=mwf+0x243da,mwf+0x243dc,mwf+0x24448
if cmds:
    for x in (S_CALL,S_RET,A_IN): g.bp(x)
def follow(g,th,r):
    """single-step into the virtual call and note calls until it comes back"""
    pass
def params(msg):
    """ObjMsg -> id and its int parameters, best effort (std::map of param id -> Param*)"""
    return g.mem(msg,16).hex()
def presser():
    time.sleep(1.0); subprocess.run(E+["key"]+a,capture_output=True)
threading.Thread(target=presser,daemon=True).start()
def over(site,th): g.rmbp(site); g.step(th); g.bp(site)
while time.time()-t0<secs and time.time()-last<quiet:
    p=g.cont(max(0.3,min(secs-(time.time()-t0),quiet-(time.time()-last))))
    if p is None: break
    th=thread_of(p); r=g.regs(th); pc=r[15]; now=time.time()-t0
    if pc in (S_CALL,S_RET,A_IN):
        lo,hi=(st-0x4000,st) if st else (0,0)
        if pc==S_CALL:
            lr=g.u32(r[13]+0x44) or 0
            if lo<=lr<hi: pend[r[13]]=1; print(f"{now:6.2f}   SYNC  obj {r[0]:x} -> {nm(r[3])}",flush=True); last=time.time()
            if lo<=lr<hi and os.environ.get("INTO"):                    # follow the call: list where it returns the odd value from
                follow(g,th,r)
        elif pc==S_RET:
            if pend.pop(r[13],None): print(f"{now:6.2f}   SYNC  = {r[0]:x}",flush=True); last=time.time()
        elif lo<=r[14]<hi: print(f"{now:6.2f}   ASYNC obj {r[0]:x} from mod+{r[14]-(st-((len(t.MODF['code'])+3)&~3)):x}",flush=True); last=time.time()
        over(pc,th); continue
    if st is None:
        h=g.u32(site+8); st=(h&~1)-t.SYMS["sl_push_hook"]+((len(t.MODF["code"])+3)&~3)
        tp=g.u32(st+t.F["worker_tp"]); print("libObj %x state %x magic %s worker %s"%(base,st,hex(g.u32(st+8) or 0),hex(tp or 0)),flush=True)
        if g.u32(st+8)!=0x31424c53: print("the mod is not ON"); g.rmbp(site); g.detach(); sys.exit(1)
        for k,v in sets:
            k,_,o=k.partition("+"); g.cmd("M%x,4:%s"%(st+t.F[k]+int(o or 0),struct.pack("<I",int(v,0)).hex()))
    m=g.mem(r[5],16); eid,=struct.unpack("<I",m[4:8])
    if pre and eid==0x150701a0 and g.u32(st+t.F['run'])==2:
        npre+=1
        if npre%16 in (1,): new=0x15070010
        elif npre%16 in (4,): new=0x15070240
        else: new=0
        # the thread also posts notices for repaints: only count those followed by a key (checked below)
        if new: pend_new=(r[5],new)
    if eid>>16 in (0x1501,0x3100) and m[8] in (2,4):
        txt=g.mem(st+t.F["text"],44).split(b"\0")[0].decode("latin1"); last=time.time()
        if eid>>16==0x1501: print(f"{now:6.2f} {eid:08x} run={g.u32(st+t.F['run'])} done={g.u32(st+t.F['done'])} saves={g.u32(st+t.F['saves'])} [{txt}]",flush=True)
    elif every and eid not in (0x17005007,0x15070310,0x150701a0): print(f"{now:6.2f}     {eid:08x} type {m[8]}",flush=True)
    if fake and eid==0x15010031:
        s=g.u32(st+t.F["saves"])+1; g.cmd("M%x,4:%s"%(st+t.F["saves"],struct.pack("<I",s).hex()))
    over(site,th)
for x in (site,)+((S_CALL,S_RET,A_IN) if cmds else ()): g.rmbp(x)
g.detach(); print("done")
