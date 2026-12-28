"""inhlive.py RUN PORT FEATURE... : which of the conditions that block a feature are active right now in the virtual camera."""
import sys,subprocess,re,threading,time
SP="/Users/jovanxin/a7iii-lab"; sys.path[:0]=[SP+"/tools"]
from gdbr import *; import inh
run,port=sys.argv[1],int(sys.argv[2]); E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep -E 'libObj.so|libMWF.so' /proc/$P/maps","20"],capture_output=True,text=True).stdout
b={}
for l in o.splitlines():
    m=re.match(r"([0-9a-f]{8})-[0-9a-f]{8} r-xp 00000000 .*?/(lib\w+)\.so",l)
    if m: b[m[2]]=int(m[1],16)
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
g=Gdb(port); site=b["libObj"]+0x863fac; g.bp(site)
threading.Thread(target=lambda:(time.sleep(.4),subprocess.run(E+["key","s:200"],capture_output=True)),daemon=True).start()
p=g.cont(15); th=thread_of(p); g.regs(th)
ptr=g.u32(b["libMWF"]+0x41cb4); w=struct.unpack("<193I",g.mem(ptr,193*4)); act={i*32+k for i,v in enumerate(w) for k in range(32) if v>>k&1}
g.rmbp(site); g.detach()
print("active conditions in all:",len(act))
for a in sys.argv[3:]:
    f=int(a,16); q=inh.factors(f); print("feature",a,"blocked by",[hex(x) for x in q if x in act],"of",len(q))
import json; json.dump(sorted(act),open(SP+"/emu/%s/inh.json"%run,"w"))
