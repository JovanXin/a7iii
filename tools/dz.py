"""dz.py LIB ADDR N : plain thumb disassembly with PLT names (works for any of the 4.04 libraries)"""
import sys,io,struct
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from elftools.elf.elffile import ELFFile
raw=open(sys.argv[1],"rb").read(); e=ELFFile(io.BytesIO(raw)); a=int(sys.argv[2],16)&~1; n=int(sys.argv[3])
seg=[s for s in e.iter_segments() if s["p_type"]=="PT_LOAD"]
def off(v):
    for s in seg:
        if s["p_vaddr"]<=v<s["p_vaddr"]+s["p_filesz"]: return v-s["p_vaddr"]+s["p_offset"]
got={}
ds=e.get_section_by_name(".dynsym")
for sec in e.iter_sections():
    if sec["sh_type"]=="SHT_REL":
        for r in sec.iter_relocations(): got[r["r_offset"]]=ds.get_symbol(r["r_info_sym"]).name
def plt(v):
    o=off(v)
    if o is None: return ""
    w=struct.unpack_from("<4I",raw,o)
    pc=v+8; reg=0
    for i,x in enumerate(w[:4]):
        if x&0x0fff0000==0x028f0000 or x&0x0fff0000==0x028c0000:
            imm=x&0xff; rot=((x>>8)&15)*2; val=((imm>>rot)|(imm<<(32-rot)))&0xffffffff if rot else imm
            reg=(pc+val if x&0xf0000==0xf0000 else reg+val)&0xffffffff
        elif x&0x0fff0000==0x05bc0000: return got.get((reg+(x&0xfff))&0xffffffff,"?")
    return ""
sym={s["st_value"]&~1:s.name for s in ds.iter_symbols() if s["st_value"]}
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB); o=off(a); k=0
for i in md.disasm(raw[o:o+n*4],a):
    c=""
    if i.mnemonic in("bl","blx") and i.op_str.startswith("#"):
        t=int(i.op_str[1:],16); c="  ; "+(sym.get(t&~1) or plt(t))
    if i.mnemonic.startswith("ldr") and "[pc" in i.op_str:
        import re
        m=re.search(r"#(0x[0-9a-f]+|\d+)",i.op_str); v=((i.address+4)&~3)+(int(m[1],0) if m else 0); c="  = "+hex(struct.unpack_from("<I",raw,off(v))[0])
    print(f"{i.address:#x}: {i.mnemonic:7} {i.op_str}{c}"); k+=1
    if k>=n: break
