"""Extract Sony's {address, name, size, 0} debug variable tables from av-cam.bin -> fw404/vars.tsv"""
import struct, sys
SP=__import__("os").environ.get("LAB","/Users/jovanxin/a7iii-lab")
b=open(SP+"/fw404/av-cam.bin","rb").read(); B=0x635C6000; E=B+len(b)
def s(va):
    o=va-B
    if not (0<=o<len(b)): return None
    e=b.find(b"\0",o,o+96)
    if e<=o: return None
    t=b[o:e]
    return t.decode() if all(32<=c<127 for c in t) else None
out={}; o=0; W=struct.Struct("<4I")
n=len(b)-16
while o<n:
    a,nm,sz,z=W.unpack_from(b,o)
    if z==0 and 0<sz<=0x4000 and B<=nm<E and 0x63500000<a<0x64800000 and (t:=s(nm)) and len(t)>2 and " " not in t:
        out.setdefault((t,a,sz),o+B)
    o+=4
rows=sorted(out.items(), key=lambda k:k[0][1])
with open(SP+"/fw404/vars.tsv","w") as f:
    for (t,a,sz),at in rows: f.write(f"{a:08x}\t{sz}\t{t}\t{at:08x}\n")
print(len(rows))
