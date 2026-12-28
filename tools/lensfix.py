"""lensfix.py RUN PORT [undo] : TEST ONLY, virtual camera. Its lens does not work, so Sony's rule table refuses focus steps ("lens switch on MF",
condition 0x913, plus the AF modes when wanted). Clears that one condition for feature 0x346 in the table libSysDef holds in memory."""
import sys,subprocess,re,struct
SP="/Users/jovanxin/a7iii-lab"; sys.path.insert(0,SP+"/tools")
from gdbr import *
run,port=sys.argv[1],int(sys.argv[2]); E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep -E 'libSysDef.so|libObj.so' /proc/$P/maps","20"],capture_output=True,text=True).stdout
def lo(n): return min(int(m,16) for m in re.findall(r"^([0-9a-f]{8})-[0-9a-f]{8} .*/"+n+r"\.so",o,re.M))
base,obj=lo("libSysDef"),lo("libObj"); print("libSysDef",hex(base),"libObj",hex(obj))
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
g=Gdb(port); cond=0x913; a=base+0x20794+0x346*772+(cond>>5)*4
site=obj+0x863fac; g.bp(site); p=g.cont(15)               # im.elf's memory is only visible while one of its threads runs
if p is None: print("no event seen"); g.rmbp(site); g.detach(); sys.exit(1)
g.cmd("Hg"+thread_of(p)); v=g.u32(a); print("word before",hex(v) if v is not None else None)
if v is not None:
    bit=1<<(cond&31); n=(v|bit) if len(sys.argv)>3 else v&~bit
    print(g.cmd("M%x,4:%s"%(a,struct.pack("<I",n).hex())),"after",hex(g.u32(a)))
g.rmbp(site); g.step(thread_of(p)); g.detach()
