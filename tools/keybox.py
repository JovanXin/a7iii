"""keybox.py RUN PORT : Sony's button state table in the running virtual camera (InfraInput instance -> listener type 3 -> mailbox and records)"""
import sys,subprocess,re,struct
SP="/Users/jovanxin/a7iii-lab"; sys.path.insert(0,SP+"/tools")
from gdbr import *
run,port=sys.argv[1],int(sys.argv[2]); E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep -E 'libObj.so' /proc/$P/maps | grep r-xp","20"],capture_output=True,text=True).stdout
base=int(re.search(r"([0-9a-f]{8})-[0-9a-f]{8} r-xp 0+ ",o)[1],16); subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
g=Gdb(port); site=base+0x863fac; g.bp(site); p=g.cont(15); g.cmd("Hg"+thread_of(p)); u=g.u32
inst=u(base+0x1328d04); print("instance slot",hex(base+0x1328d04),"->",hex(inst or 0),"inhibited byte",g.mem(inst+0x20,1).hex()); n=u(inst+0x9c)
k=0
while n and k<4:
    k+=1
    w=struct.unpack("<13I",g.mem(n,52)); print(f"listener {n:x}: type {w[5]} mailbox {w[6]:x} callback {w[7]:x} (libObj+{w[7]-base:x} / viewUnified2+{w[7]-0x1288c000:x}) records {w[10]} at {w[11]:x}")
    if w[5] in (1,2):
        for i in range(w[10]):
            r=struct.unpack("<17I",g.mem(w[11]+0x44*i,68)); print("   ",i," ".join("%x"%x for x in r[:12]))
    if w[5]==3:
        for i in range(w[10]):
            r=struct.unpack("<17I",g.mem(w[11]+0x44*i,68))
            if r[1] in (0x15010020,0x15010250,0x150102b0,0x15010030,0x15010010): print("   ",i," ".join("%x"%x for x in r[:12]))
    n=w[0]
g.rmbp(site); g.step(thread_of(p)); g.detach()
