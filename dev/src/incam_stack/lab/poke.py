"""poke.py OFFSET NEWHEX [OLDHEX] : change bytes of libObj.so in the running camera (emulator experiment only)"""
import sys,subprocess,re
SP="/Users/jovanxin/a7iii-lab"; sys.path[:0]=[SP+"/tools"]
from gdbr import *
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r","incam"]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep r-xp /proc/$P/maps","25"],capture_output=True,text=True).stdout
base=min(int(l.split("-")[0],16)-int(l.split()[2],16) for l in o.splitlines() if "libObj.so" in l)
off=int(sys.argv[1],16); new=bytes.fromhex(sys.argv[2])
subprocess.run(E+["hmp","gdbserver tcp:127.0.0.1:5564"],capture_output=True); g=Gdb(5564)
g.bp(base+0x863fac); p=g.cont(20); th=thread_of(p); g.regs(th); g.rmbp(base+0x863fac)
print("libObj %x"%base,"old",g.mem(base+off,len(new)).hex(),end=" ")
if len(sys.argv)>3 and g.mem(base+off,len(new)).hex()!=sys.argv[3]: print("NOT the expected bytes"); g.detach(); sys.exit(1)
print(g.cmd("M%x,%x:%s"%(base+off,len(new),new.hex())),"now",g.mem(base+off,len(new)).hex()); g.detach()
