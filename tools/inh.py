"""inh.py : Sony's table of what blocks what (libSysDef sm_refTbl). factors(feature) -> condition numbers; users(cond) -> code that sets it."""
import io,struct
from elftools.elf.elffile import ELFFile
B="/Users/jovanxin/a7iii-lab/fw404/"
_r=open(B+"lib/libSysDef.so","rb").read(); _e=ELFFile(io.BytesIO(_r))
def _off(va):
    for s in _e.iter_segments():
        if s["p_type"]=="PT_LOAD" and s["p_vaddr"]<=va<s["p_vaddr"]+s["p_filesz"]: return va-s["p_vaddr"]+s["p_offset"]
T=_off(0x20794); ROW=193
def row(f): return struct.unpack_from("<%dI"%ROW,_r,T+f*ROW*4)
def factors(f): return [w*32+b for w,v in enumerate(row(f)) for b in range(32) if v>>b&1]
N=2524440//(ROW*4)
if __name__=="__main__":
    import sys
    for a in sys.argv[1:]:
        f=int(a,16); q=factors(f); print("feature",a,":",len(q),"conditions:",[hex(x) for x in q])

# value constant <-> condition (libObj table at 0x103aafc, indexed by the value of a camera setting)
def _valtab():
    raw=open(B+"lib/libObj.so","rb").read(); e=ELFFile(io.BytesIO(raw)); s=e.get_section_by_name(".rodata"); a,d=s["sh_addr"],s.data()
    n=(0x1045b80-0x103aafc)//4
    return struct.unpack_from("<%dI"%n,d,0x103aafc-a)
VAL=_valtab()
def values(cond): return [i for i,v in enumerate(VAL) if v==cond]
