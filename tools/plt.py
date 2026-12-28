"""Resolve PLT stubs of a camera library to import names. Usage: plt.py lib.so out.json [regex]"""
from elftools.elf.elffile import ELFFile
import struct, subprocess, sys, json, re
f=open(sys.argv[1],"rb"); e=ELFFile(f)
dyn=e.get_section_by_name(".dynsym"); rel=e.get_section_by_name(".rel.plt"); plt=e.get_section_by_name(".plt")
got={r['r_offset']:dyn.get_symbol(r['r_info_sym']).name for r in rel.iter_relocations()}
data=plt.data(); base=plt['sh_addr']; out={}
def ror(v,n):
    n&=31; return ((v>>n)|(v<<(32-n)))&0xffffffff if n else v
i=0
while i+12<=len(data):
    a,b,c=struct.unpack_from("<III",data,i)
    if (a&0xfffff000)==0xe28fc000 and (b&0xfffff000)==0xe28cc000 and (c&0xfffff000)==0xe5bcf000:
        ip=(base+i+8+ror(a&0xff,2*((a>>8)&15))+ror(b&0xff,2*((b>>8)&15))+(c&0xfff))&0xffffffff
        if ip in got: out[base+i]=got[ip]
        i+=12
    else: i+=4
json.dump({hex(k):v for k,v in out.items()},open(sys.argv[2],"w"))
print("entries",len(out),"of",len(got))
if len(sys.argv)>3:
    names=subprocess.run(["c++filt"],input="\n".join(out.values()),capture_output=True,text=True).stdout.split("\n")
    for (a,m),n in zip(out.items(),names):
        if re.search(sys.argv[3],n): print(hex(a),n[:150])
