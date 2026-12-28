"""callers_near.py TARGET LO HI : bl sites to TARGET within a range of libObj, plus every caller of functions found"""
import sys,io,struct
from elftools.elf.elffile import ELFFile
raw=open("/Users/jovanxin/a7iii-lab/fw404/lib/libObj.so","rb").read(); e=ELFFile(io.BytesIO(raw)); t=e.get_section_by_name(".text"); a0,b=t["sh_addr"],t.data()
def bls(lo=None,hi=None):
    lo=lo or a0; hi=hi or a0+len(b)-4
    for o in range(lo-a0,hi-a0,2):
        h1,h2=struct.unpack_from("<HH",b,o)
        if (h1&0xF800)==0xF000 and (h2&0xD000)==0xD000:
            s=h1>>10&1; j1=h2>>13&1; j2=h2>>11&1; i1=1-(j1^s); i2=1-(j2^s)
            off=(s<<24)|(i1<<23)|(i2<<22)|((h1&0x3ff)<<12)|((h2&0x7ff)<<1)
            if s: off-=1<<25
            yield a0+o,a0+o+4+off
if __name__=="__main__":
    T=int(sys.argv[1],16); lo=int(sys.argv[2],16) if len(sys.argv)>2 else None; hi=int(sys.argv[3],16) if len(sys.argv)>3 else None
    print([hex(s) for s,d in bls(lo,hi) if d==T])
