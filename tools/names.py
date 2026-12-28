"""names.py : Sony's own names. pname(id) for parameters 0x9500.., mname(id) for messages 0x6500.., 0x7500.., 0x8500.."""
import io,struct
from elftools.elf.elffile import ELFFile
B=__import__("os").environ.get("LAB","/Users/jovanxin/a7iii-lab")+"/fw404/lib/libObj.so"
raw=open(B,"rb").read(); e=ELFFile(io.BytesIO(raw)); seg=[s for s in e.iter_segments() if s["p_type"]=="PT_LOAD"]
def off(v):
    for s in seg:
        if s["p_vaddr"]<=v<s["p_vaddr"]+s["p_filesz"]: return v-s["p_vaddr"]+s["p_offset"]
def u32(v): o=off(v); return struct.unpack_from("<I",raw,o)[0] if o is not None else 0
def cs(v):
    o=off(v)
    if not o: return None
    j=raw.find(b"\0",o,o+120); s=raw[o:j]; return s.decode("latin1") if s and all(32<=c<127 for c in s) else None
def pname(i): return cs(u32(0x1208424+4*(i-0x9500))) if 0x9500<=i<=0x9500+0xbf0 else None
def mname(i):
    for lo,n,t in ((0x6500,0x34,0x120c7d8),(0x7500,0x282,0x1216d90),(0x8500,0x1aa,0x12166e4)):
        if lo<=i<=lo+n: return cs(u32(t+4*(i-lo)))
if __name__=="__main__":
    import sys,re
    if sys.argv[1]=="grep":
        rx=re.compile(sys.argv[2],re.I)
        for i in range(0x9500,0x9500+0xbf1):
            n=pname(i)
            if n and rx.search(n): print("P",hex(i),n)
        for lo,n in ((0x6500,0x34),(0x7500,0x282),(0x8500,0x1aa)):
            for i in range(lo,lo+n+1):
                q=mname(i)
                if q and rx.search(q): print("M",hex(i),q)
    else:
        for a in sys.argv[1:]: i=int(a,16); print(a,pname(i),mname(i))
