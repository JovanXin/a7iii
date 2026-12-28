"""addimm.py CONST : add.w rd,rn,#CONST in libObj"""
import sys; sys.path.insert(0,"/private/tmp/claude-501/s/658422414494/scratchpad/incam")
import struct, callers_near as C
b=C.b;a0=C.a0
def enc(v):
    if v<256: return v
    for r in range(8,32):
        x=((v<<r)|(v>>(32-r)))&0xffffffff
        if 0x80<=x<=0xff: return (r<<7)|(x&0x7f)
for c in sys.argv[1:]:
    e=enc(int(c,16)); i,imm3,imm8=e>>11&1,e>>8&7,e&255
    out=[]
    for k in range(0,len(b)-4,2):
        h,h2=struct.unpack_from("<HH",b,k)
        if h&0xFBE0==0xF100 and (h>>10&1)==i and (h2>>12&7)==imm3 and (h2&255)==imm8 and not h2&0x8000: out.append(hex(a0+k))
    print(c,len(out),out)
