"""fnd.py LIB VA [BYTES] : disassemble the function around VA (start = nearest push {..,lr} before it), names from libObj_plt.json, skipping data"""
import sys,struct,json,capstone,os
lib,va=sys.argv[1],int(sys.argv[2],16); n=int(sys.argv[3],0) if len(sys.argv)>3 else 0x200
b=open(lib,"rb").read(); plt={}
p=os.path.join(os.path.dirname(os.path.abspath(lib)),"..","libObj_plt.json")
if "libObj" in lib and os.path.exists(p): plt={int(k,0) if isinstance(k,str) else k:v for k,v in json.load(open(p)).items()}
s=va&~1
while s>va-0x800:
    h=struct.unpack_from("<H",b,s)[0]; h2=struct.unpack_from("<H",b,s+2)[0]
    if (h&0xff00)==0xb500 or (h==0xe92d and h2&0x4000): break
    s-=2
md=capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_THUMB); md.skipdata=True
print("function at",hex(s))
for x in md.disasm(b[s:s+n],s):
    t=""
    if x.mnemonic in("bl","blx","b.w") and x.op_str.startswith("#"):
        t=plt.get(int(x.op_str[1:],16),"")
    if x.mnemonic.startswith("ldr") and "[pc" in x.op_str and "#" in x.op_str:
        off=int(x.op_str.split("#")[1].rstrip("]"),0); a=((x.address+4)&~3)+off
        t="= "+hex(struct.unpack_from("<I",b,a)[0])
    print(f"{x.address:#x}: {x.mnemonic:7s} {x.op_str:34s} {t}"[:150])
