"""dl.py LIB sym REGEX | dis NAME-or-0xADDR [N]  : small disassembler with PLT names for the extra libs"""
import sys, struct, re
from elftools.elf.elffile import ELFFile
from capstone import *
p=sys.argv[1]; e=ELFFile(open(p,"rb")); raw=open(p,"rb").read()
syms={s.name:(s["st_value"],s["st_size"]) for s in e.get_section_by_name(".dynsym").iter_symbols() if s["st_value"]}
rel=e.get_section_by_name(".rel.plt"); sy=e.get_section_by_name(".dynsym"); got={}
if rel:
    for r in rel.iter_relocations(): got[r["r_offset"]]=sy.get_symbol(r["r_info_sym"]).name
plt={}; ps=e.get_section_by_name(".plt"); d=ps.data(); base=ps["sh_addr"]; i=20
rot=lambda x:((x&0xff)>>(((x>>8)&15)*2)|((x&0xff)<<(32-((x>>8)&15)*2)))&0xffffffff if (x>>8)&15 else x&0xff
while i+12<=len(d):
    w=struct.unpack_from("<3I",d,i)
    if (w[0]&0xfffff000)==0xe28fc000:
        a=(base+i+8+rot(w[0]&0xfff)+rot(w[1]&0xfff)+(w[2]&0xfff))&0xffffffff
        plt[base+i]=got.get(a,hex(a)); plt[base+i-4]=plt[base+i]; i+=12
    else: i+=4
def dis(x,n):
    a=syms[x][0] if x in syms else int(x,0); th=a&1; a&=~1
    sz=syms[x][1] if x in syms and syms[x][1] else n*4
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB if th else CS_MODE_ARM); print("==",x,hex(a),sz)
    for ins in md.disasm(raw[a:a+sz],a):
        note=""
        if ins.mnemonic.startswith(("bl","b")) and ins.op_str.startswith("#"):
            t=int(ins.op_str[1:],0); nm=plt.get(t) or plt.get(t&~3) or next((k for k,v in syms.items() if v[0]&~1==t),""); note="; "+nm
        m=re.search(r"\[pc, #(0x[0-9a-f]+)\]",ins.op_str)
        if m and ins.mnemonic.startswith("ldr"):
            pc=(ins.address+(4 if th else 8))&~3; v=struct.unpack_from("<I",raw,pc+int(m.group(1),0))[0]; note=f"= {v:#x}"
        print(f"{ins.address:#x}: {ins.mnemonic:8s}{ins.op_str:32s}{note}")
if sys.argv[2]=="sym":
    for k,v in sorted(syms.items(),key=lambda t:t[1][0]):
        if re.search(sys.argv[3],k): print(hex(v[0]),v[1],k)
else: dis(sys.argv[3],int(sys.argv[4]) if len(sys.argv)>4 else 60)
