"""inhwho.py COND... : for each condition number, the functions in libObj that load it, with the strings those functions print."""
import io,struct,sys,re,collections
from elftools.elf.elffile import ELFFile
B="/Users/jovanxin/a7iii-lab/fw404/lib/libObj.so"
raw=open(B,"rb").read(); e=ELFFile(io.BytesIO(raw)); t=e.get_section_by_name(".text"); a0,b=t["sh_addr"],t.data()
import array
hw=array.array("H",b[:len(b)&~1]); want={int(a,16) for a in sys.argv[1:]}; hits=collections.defaultdict(list)
for i in range(len(hw)-1):
    h1,h2=hw[i],hw[i+1]
    if (h1&0xFBF0)==0xF240 and not h2&0x8000:
        v=((h1&15)<<12)|((h1>>10&1)<<11)|((h2>>12&7)<<8)|(h2&255)
        if v in want: hits[v].append((a0+2*i,h2>>8&15))
# literal pools / tables: 32-bit words in .text and data
for v in sorted(want):
    print(hex(v),"movw at",[(hex(a),"r%d"%r) for a,r in hits[v]][:14])
