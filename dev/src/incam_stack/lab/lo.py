"""lo.py : libObj data words with relocations applied. w(va) -> value or symbol name"""
import struct,io
from elftools.elf.elffile import ELFFile
raw=open("/Users/jovanxin/a7iii-lab/fw404/lib/libObj.so","rb").read(); e=ELFFile(io.BytesIO(raw))
segs=[(s["p_vaddr"],s["p_filesz"],s["p_offset"]) for s in e.iter_segments() if s["p_type"]=="PT_LOAD"]
def off(va):
    for a,n,o in segs:
        if a<=va<a+n: return va-a+o
rel={}
for s in e.iter_sections():
    if s["sh_type"]=="SHT_REL":
        st=e.get_section(s["sh_link"])
        for r in s.iter_relocations():
            t=r["r_info_type"]
            if t==23: rel[r["r_offset"]]=("rel",None)
            else:
                y=st.get_symbol(r["r_info_sym"]); rel[r["r_offset"]]=(y.name,y["st_value"])
def w(va):
    o=off(va); v=struct.unpack_from("<I",raw,o)[0] if o is not None else None
    r=rel.get(va)
    if not r or r[0]=="rel": return v
    return (r[0],hex(r[1]))
if __name__=="__main__":
    import sys
    a=int(sys.argv[1],16)
    for i in range(int(sys.argv[2])):
        x=w(a+4*i); print(hex(a+4*i),"+%x"%(4*i),hex(x) if isinstance(x,int) else x)
