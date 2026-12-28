"""callsync.py RUN PORT : one full press in the virtual camera, then follow Shot Lab's focus command: where does the answer come from?"""
import sys,subprocess,re,threading,time,os
SP="/Users/jovanxin/a7iii-lab"; sys.path[:0]=[SP+"/tools"]
from gdbr import *
run,port=sys.argv[1],int(sys.argv[2])
E=[SP+"/re_venv/bin/python",SP+"/tools/emu.py","-r",run]
o=subprocess.run(E+["sh","P=$(pidof im.elf); grep -E 'libObj.so|libMWF|libBizFw.so' /proc/$P/maps | grep r-xp","20"],capture_output=True,text=True).stdout
b={}
for l in o.splitlines():
    m=re.match(r"([0-9a-f]{8})-[0-9a-f]{8} r-xp 00000000 .*?/(lib\w+)\.so",l)
    if m: b[m[2]]=int(m[1],16)
print({k:hex(v) for k,v in b.items()})
O,M=b["libObj"],b["libMWF"]
def nm(x):
    for k,v in b.items():
        if v<=x<v+0x1400000: 
            if k=="libObj" or x<v+0x60000: return "%s+%x"%(k,x-v)
    return "%x"%x
subprocess.run(E+["hmp",f"gdbserver tcp:127.0.0.1:{port}"],capture_output=True)
g=Gdb(port); t0=time.time()
site=O+0x863fac; g.bp(site)                                   # any key: get into im.elf
threading.Thread(target=lambda:(time.sleep(.4),subprocess.run(E+["key"]+sys.argv[3:],capture_output=True)),daemon=True).start()
p=g.cont(15); th=thread_of(p); g.regs(th); g.rmbp(site)
sync=M+0x243da; ret=M+0x243dc
print("bp",g.bp(sync),g.bp(ret))
n=0
while time.time()-t0<60:
    p=g.cont(max(.5,60-(time.time()-t0)))
    if p is None: print("nothing more"); break
    th=thread_of(p); r=g.regs(th)
    if r[15]==sync:
        cmd=g.mem(r[1],16); print("%5.1f"%(time.time()-t0),"sync call obj",hex(r[0]),"->",nm(r[3]),"cmd",cmd.hex(),"from",nm(r[14]))
        g.rmbp(sync); g.step(th); g.bp(sync)
    elif r[15]==ret:
        print("%5.1f"%(time.time()-t0),"  result",hex(r[0])); g.rmbp(ret); g.step(th); g.bp(ret); n+=1
        if n>=int(os.environ.get("N","6")): break
g.rmbp(sync); g.rmbp(ret); g.detach(); print("done")
