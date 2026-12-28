"""Sony's names for all setting values (0..0xdc6) -> fw404/values.txt"""
import struct
SP=__import__("os").environ.get("LAB","/Users/jovanxin/a7iii-lab")
d=open(SP+"/fw404/lib/libObj.so","rb").read()
# value names: array of char* indexed by value, base such that 0x31d -> 0x1210410
base=0x1210410-0x31d*4; out=[]; i=0
while True:
    p,=struct.unpack_from("<I",d,base+4*i)
    if not 0xd00000<p<0x1100000:
        if i>0x100: break
    e=d.find(b"\0",p); t=d[p:e].decode("latin1") if 0xd00000<p<0x1100000 else "?"
    out.append((i,t)); i+=1
print(len(out),hex(out[-1][0]),out[-1][1]); open(SP+"/fw404/values.txt","w").write("".join("V %#06x %s\n"%x for x in out))
