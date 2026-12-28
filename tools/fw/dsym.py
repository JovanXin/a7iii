"""dsym.py LIB SYMREGEX [maxins] : disassemble exported functions by name"""
import sys,re,json
from elftools.elf.elffile import ELFFile
from capstone import *
p,rx=sys.argv[1],re.compile(sys.argv[2]); mx=int(sys.argv[3]) if len(sys.argv)>3 else 80
raw=open(p,"rb").read(); e=ELFFile(open(p,"rb")); segs=[(s['p_vaddr'],s['p_offset'],s['p_filesz']) for s in e.iter_segments() if s['p_type']=="PT_LOAD"]
def off(v):
    for a,o,z in segs:
        if a<=v<a+z: return o+v-a
syms=[(s['st_value'],s['st_size'],s.name) for s in e.get_section_by_name(".dynsym").iter_symbols() if s['st_value'] and s['st_info']['type']=='STT_FUNC']
at={}
for v,z,n in syms: at.setdefault(v&~1,n)
# PLT
plt={}
try:
    import struct
    dyn=e.get_section_by_name(".dynsym"); rel=e.get_section_by_name(".rel.plt"); s=e.get_section_by_name(".plt")
    got={r['r_offset']:dyn.get_symbol(r['r_info_sym']).name for r in rel.iter_relocations()}
    d=s.data(); b=s['sh_addr']; i=0
    ror=lambda v,n:((v>>n)|(v<<(32-n)))&0xffffffff if n else v
    while i+12<=len(d):
        x,y,z=struct.unpack_from("<III",d,i)
        if (x&0xfffff000)==0xe28fc000 and (y&0xfffff000)==0xe28cc000 and (z&0xfffff000)==0xe5bcf000:
            ip=(b+i+8+ror(x&0xff,2*((x>>8)&15))+ror(y&0xff,2*((y>>8)&15))+(z&0xfff))&0xffffffff
            plt[b+i]=got.get(ip,"?"); i+=12
        else: i+=4
except Exception as ex: print("plt:",ex)
for v,z,n in sorted(syms):
    if not rx.search(n): continue
    md=Cs(CS_ARCH_ARM, CS_MODE_THUMB if v&1 else CS_MODE_ARM); a=v&~1
    print(f"== {n} {v:#x} size {z}")
    for k,i in enumerate(md.disasm(raw[off(a):off(a)+(z or 200)],a)):
        if k>=mx: print("  ..."); break
        t=i.op_str; g=re.search(r"#(0x[0-9a-f]+)$",t); c=""
        if g and i.mnemonic[0]=='b': q=int(g[1],16); c=plt.get(q) or plt.get(q-4) or at.get(q&~1) or ""
        print(f"  {i.address:#x}: {i.mnemonic} {t} {'; '+c if c else ''}")
