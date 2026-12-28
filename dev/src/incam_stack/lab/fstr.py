"""fstr.py ADDR.. : for each address in libObj: enclosing function (nearest push), the first strings it loads"""
import sys,struct,re
sys.path.insert(0,"/private/tmp/claude-501/s/658422414494/scratchpad/incam")
import callers_near as C
raw=C.raw
from elftools.elf.elffile import ELFFile
import io
e=ELFFile(io.BytesIO(raw))
segs=[(s["p_vaddr"],s["p_filesz"],s["p_offset"]) for s in e.iter_segments() if s["p_type"]=="PT_LOAD"]
def off(va):
    for a,n,o in segs:
        if a<=va<a+n: return va-a+o
def s_at(va):
    o=off(va)
    if o is None: return None
    t=raw[o:raw.find(b"\0",o)]
    return t.decode("latin1") if len(t)>5 and all(31<c<127 or c==10 for c in t) else None
def start(a):
    o=a-C.a0
    for k in range(o,max(0,o-0x9000),-2):
        h,=struct.unpack_from("<H",C.b,k); h2,=struct.unpack_from("<H",C.b,k+2)
        if (h&0xFF00)==0xB500 or (h==0xE92D and h2&0x4000): return C.a0+k
def strings(a,n=0x1200,mx=6):
    out=[]; o=a-C.a0
    regs={}
    for k in range(o,o+n,2):
        h,=struct.unpack_from("<H",C.b,k)
        if (h&0xF800)==0x4800:
            L=((C.a0+k+4)&~3)+(h&255)*4; regs[h>>8&7]=struct.unpack_from("<I",C.b,L-C.a0)[0]
        elif h==0xF8DF:
            h2,=struct.unpack_from("<H",C.b,k+2); L=((C.a0+k+4)&~3)+(h2&0xfff); regs[h2>>12]=struct.unpack_from("<I",C.b,L-C.a0)[0]
        elif (h&0xFF78)==0x4478:
            r=(h&7)|((h>>4)&8)
            if r in regs:
                t=s_at((regs.pop(r)+C.a0+k+4)&0xffffffff)
                if t and t not in out: out.append(t[:90])
                if len(out)>=mx: break
    return out
if __name__=="__main__":
    seen=set()
    for x in sys.argv[1:]:
        s=start(int(x,16))
        if s in seen: continue
        seen.add(s); print(x,"in",hex(s),strings(s))
