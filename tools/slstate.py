"""slstate.py NAME PORT FIELD ... : read fields of Shot Lab's state in a virtual camera (mod ON). FIELD=VALUE writes one (32 bits)."""
import sys, time, subprocess, re, os, struct
SP="/Users/jovanxin/a7iii-lab"; sys.path[:0]=[SP+"/tools",SP+"/dev/src/shot_lab"]
os.environ["FW_LIB"]=SP+"/fw404/lib"; a=sys.argv[1:]; sys.argv=["x"]
if os.path.exists(SP+"/t/build_%s/ShotLab.mod"%a[0]): os.environ["MOD_PATH"]=SP+"/t/build_%s/ShotLab.mod"%a[0]     # the build this camera runs
from gdbr import *
import test_shot_lab_unicorn as t
run,port=a[0],int(a[1])
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep libObj.so /proc/$P/maps | grep r-xp","20"],capture_output=True,text=True).stdout
base=int(re.search(r"([0-9a-f]{8})-[0-9a-f]{8} r-xp 00000000 .*?/libObj\.so",o)[1],16)
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
g=Gdb(port); site=base+0x863fac; g.bp(site)
try:
    p=g.cont(20); th=thread_of(p); g.regs(th); h=g.u32(site+8); st=(h&~1)-t.SYMS["sl_push_hook"]+((len(t.MODF["code"])+3)&~3)
    print("state %x magic %x"%(st,g.u32(st+8)))
    for f in a[2:]:
        k,_,v=f.partition("="); k,_,off=k.partition("+")
        if v: g.cmd("M%x,4:%s"%(st+t.F[k]+int(off or 0),struct.pack("<I",int(v,0)&0xffffffff).hex()))
        if k=="text": print("text",g.mem(st+t.F[k],44).split(b"\0")[0].decode("latin1"))
        else: x=g.u32(st+t.F[k]+int(off or 0)); print("%s = %d (%#x)"%(f,x,x))
finally:
    g.rmbp(site); g.detach()
