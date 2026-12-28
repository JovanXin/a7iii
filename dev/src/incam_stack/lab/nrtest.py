"""nrtest.py : where does a library compare a value with the _NR ISO values: movw rX,#0x3f3 / 0x3f7 / 0x51d / 0x522 / 0x21f / 0x228 or sub.w / subw with them"""
import sys, struct
sys.path.insert(0,"/private/tmp/claude-501/s/658422414494/scratchpad/incam")
lib=sys.argv[1] if len(sys.argv)>1 else "lib/libObj.so"
from elftools.elf.elffile import ELFFile
p="/Users/jovanxin/a7iii-lab/fw404/"+lib
e=ELFFile(open(p,"rb")); s=e.get_section_by_name(".text"); b=s.data(); a0=s["sh_addr"]
want=set(int(x,16) for x in (sys.argv[2:] or ["0x3f3","0x3f7","0x51d","0x522","0x21f","0x228","0x3f4"]))
def t32imm(i,imm3,imm8):
    v=(i<<11)|(imm3<<8)|imm8
    if v>>10==0:
        k=(v>>8)&3; x=v&255
        return [x,x|x<<16,(x<<8)|(x<<24),x*0x01010101][k]
    r=v>>7; x=0x80|(v&0x7f)
    return ((x>>r)|(x<<(32-r)))&0xffffffff
out={}
for k in range(0,len(b)-4,2):
    h,h2=struct.unpack_from("<HH",b,k)
    if h&0xFBF0==0xF240 and not h2&0x8000:                          # movw
        v=((h&15)<<12)|((h>>10&1)<<11)|((h2>>12&7)<<8)|(h2&255)
        if v in want: out.setdefault(a0+k,[]).append("movw %x"%v)
    elif h&0xFBE0 in(0xF1A0,0xF1B0,0xF1C0) and not h2&0x8000:        # sub.w / cmp.w
        v=t32imm(h>>10&1,h2>>12&7,h2&255)
        if v in want: out.setdefault(a0+k,[]).append("sub/cmp %x"%v)
    elif h&0xFBF0==0xF2A0 and not h2&0x8000:                          # subw
        v=((h>>10&1)<<11)|((h2>>12&7)<<8)|(h2&255)
        if v in want: out.setdefault(a0+k,[]).append("subw %x"%v)
# group by nearness
prev=None;grp=[]
for a in sorted(out):
    if prev is not None and a-prev>0x80: 
        print(hex(grp[0]),len(grp),"; ".join(sum([out[x] for x in grp],[]))[:150]); grp=[]
    grp.append(a); prev=a
if grp: print(hex(grp[0]),len(grp),"; ".join(sum([out[x] for x in grp],[]))[:150])
