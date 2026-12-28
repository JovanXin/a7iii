"""gq.py RUN PORT ADDR[+OFF][:N] ... : read words of im.elf in the virtual camera; ADDR is a libObj offset (o:HEX), viewUnified2 (v:HEX) or absolute."""
import sys,subprocess,re
SP="/Users/jovanxin/a7iii-lab"; sys.path[:0]=[SP+"/tools"]
from gdbr import *
run,port=sys.argv[1],int(sys.argv[2])
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep -E 'libObj.so|viewUnified2' /proc/$P/maps | grep r-xp","20"],capture_output=True,text=True).stdout
b={}
for l in o.splitlines():
    m=re.match(r"([0-9a-f]{8})-[0-9a-f]{8} r-xp 00000000 .*?(libObj|viewUnified2)",l)
    if m: b[m[2][0] if m[2]!="libObj" else "o"]=int(m[1],16)
print({k:hex(v) for k,v in b.items()})
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
g=Gdb(port)
# get into im.elf's address space: break in the event push, any key notice will do
import threading,time
site=b["o"]+0x863fac; g.bp(site)
threading.Thread(target=lambda:(time.sleep(.4),subprocess.run(E+["key","s:200"],capture_output=True)),daemon=True).start()
p=g.cont(15); th=thread_of(p); g.regs(th)
for a in sys.argv[3:]:
    n=4
    if a.count(":")>(1 if a[1]==":" else 0): a,n=a.rsplit(":",1); n=int(n)
    chain=a.split(">"); base=chain[0]
    v=(b[base[0]]+int(base[2:],16)) if base[1]==":" else int(base,16)
    for c in chain[1:]: v=(g.u32(v) or 0)+int(c or "0",16)
    w=g.mem(v,n*4); ws=struct.unpack("<%dI"%(len(w)//4),w)
    print(a,"@%x"%v,[("o:%x"%(x-b["o"]) if b["o"]<=x<b["o"]+0x1400000 else "%x"%x) for x in ws])
g.rmbp(site); g.detach()
