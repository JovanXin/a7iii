"""conv.py : run Sony's own message-to-core translators from libObj in Unicorn with stubbed message objects"""
import sys,struct,io,re
sys.path.insert(0,"/Users/jovanxin/a7iii-lab/tools")
from unicorn import *; from unicorn.arm_const import *
raw=open("/Users/jovanxin/a7iii-lab/fw404/lib/libObj.so","rb").read()
from elftools.elf.elffile import ELFFile
E=ELFFile(io.BytesIO(raw))
VAL={}
for l in open("/Users/jovanxin/a7iii-lab/fw404/values.txt"):
    m=re.search(r'(0x[0-9a-f]+)\s+(\S+)',l)
    if m: VAL[int(m[1],16)]=m[2].replace("VALUEID_","")
def run(fn,mid,params,seq=1,extra=None,n=64):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    top=0
    for s in E.iter_segments():
        if s["p_type"]=="PT_LOAD": top=max(top,s["p_vaddr"]+s["p_memsz"])
    uc.mem_map(0,(top+0xffff)&~0xffff)
    for s in E.iter_segments():
        if s["p_type"]=="PT_LOAD": uc.mem_write(s["p_vaddr"],raw[s["p_offset"]:s["p_offset"]+s["p_filesz"]])
    uc.mem_map(0x70000000,0x100000); uc.mem_map(0x60000000,0x1000); uc.mem_map(0x50000000,0x10000)
    uc.reg_write(UC_ARM_REG_SP,0x70080000); uc.reg_write(UC_ARM_REG_LR,0x60000001)
    buf=0x50000000; uc.mem_write(buf,b"\0"*n)
    pid={}; vals={}; nxt=0x50008000
    for k,v in params.items(): pid[k]=nxt; vals[nxt]=v; nxt+=16
    log=[]
    def ret(v=None):
        if v is not None: uc.reg_write(UC_ARM_REG_R0,v&0xffffffff)
        uc.reg_write(UC_ARM_REG_PC,uc.reg_read(UC_ARM_REG_LR))
    def cstr(a):
        o=b""
        while 1:
            c=bytes(uc.mem_read(a,1))
            if c==b"\0" or len(o)>200: return o.decode("latin1")
            o+=c; a+=1
    def hk(u,a,s,_):
        r=[u.reg_read(x) for x in(UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
        if a==0x105754: ret(mid)
        elif a==0x104cec: ret(0x3100)
        elif a==0x10598c: ret(pid.get(r[1],0)); 
        elif a in(0x102e34,): ret(vals[r[0]] if r[0] in vals else struct.unpack("<I",uc.mem_read(r[0],4))[0])
        elif a==0xa8d390: log.append((cstr(r[0]),[hex(x) for x in r[1:]])); ret(0)
        elif extra and a in extra: ret(extra[a](u,r))
        elif 0x100000<=a<0x108000: log.append(("PLT",hex(a),[hex(x) for x in r])); ret(0)
    uc.hook_add(UC_HOOK_CODE,hk)
    uc.reg_write(UC_ARM_REG_R0,0x50009000); uc.reg_write(UC_ARM_REG_R1,buf); uc.reg_write(UC_ARM_REG_R2,seq)
    try: uc.emu_start(fn|1,0x60000000,count=200000)
    except UcError as e: log.append((str(e),hex(uc.reg_read(UC_ARM_REG_PC))))
    return uc.reg_read(UC_ARM_REG_R0),bytes(uc.mem_read(buf,n)),log
if __name__=="__main__":
    iso=lambda v,lv=0x454,mn=None,mx=None:{0x951e:v,0x96fe:mn or 0x24,0x96ff:mx or 0x3e,0x989e:0x24,0x98a1:0x3e,0x9989:lv}
    for v in [0x21,0x24,0x3c]+list(range(0x21f,0x229))+list(range(0x3f3,0x3f8))+list(range(0x51d,0x523)):
        r,b,l=run(0xabc694,0x75d0,iso(v))
        print(hex(v),VAL.get(v),"ret",r,b[:16].hex(" "),l[:2] if l else "")
    r,b,l=run(0xabc694,0x75d0,iso(0x224,0x455)); print("HIGH",r,b[:16].hex(" "),l)
