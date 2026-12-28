"""evtab.py: the parameter tables of core events 0x101f, 0x1003, 0x1006 (dispatcher libObj 0xad0034)"""
import struct, json
from elftools.elf.elffile import ELFFile
p="/Users/jovanxin/a7iii-lab/fw404/lib/libObj.so"
f=open(p,"rb"); e=ELFFile(f); raw=open(p,"rb").read()
segs=[(s['p_vaddr'],s['p_offset'],s['p_filesz']) for s in e.iter_segments() if s['p_type']=="PT_LOAD"]
def rd(va,n):
    for v,o,z in segs:
        if v<=va<v+z: return raw[o+va-v:o+va-v+n]
    return b""
def u32(va):
    b=rd(va,4); return struct.unpack("<I",b)[0] if len(b)==4 else None
rel={}
sym=e.get_section_by_name(".dynsym")
for n in (".rel.dyn",".rel.plt"):
    s=e.get_section_by_name(n)
    if s:
        for r in s.iter_relocations(): rel[r['r_offset']]=(r['r_info_type'],sym.get_symbol(r['r_info_sym']).name if r['r_info_sym'] else "")
import sys
for a in sys.argv[1:]:
    a=int(a,16); print("==",hex(a),"value",hex(u32(a) or 0),rel.get(a))
    t=u32(a)
    if t:
        for i in range(24):
            w=[u32(t+16*i+4*k) for k in range(4)]
            print("  ",hex(t+16*i),[hex(x or 0) for x in w],[rel.get(t+16*i+4*k) for k in range(4) if rel.get(t+16*i+4*k)])
