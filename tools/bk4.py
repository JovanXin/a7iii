"""Read items from the A7 III Backup.bin (BK4).  bk4.py ID[-ID] ..."""
import struct, sys
SP="/Users/jovanxin/a7iii-lab"
b=open(SP+"/emu/r2/Backup.bin","rb").read()
ns,np_,doff,dlen=struct.unpack_from("<4I",b,16)
sub=[struct.unpack_from("<HI",b,0x100+6*i) for i in range(ns)]
po=0x100+6*ns
def ent(k): return b[po+6*k:po+6*k+6]
def item(i):
    """(attribute, value bytes) of one item, or None"""
    hi,lo=i>>16,i&0xffff
    if hi>=ns or lo>=sub[hi][0]: return None
    e=ent(sub[hi][1]+lo); at=e[0]|e[1]<<8; o=e[2]|e[3]<<8|e[4]<<16; n=e[5]
    if n==0xff or n==0: n=struct.unpack_from("<H",b,o)[0] if o+2<=len(b) else 0; o+=2
    return at,b[o:o+n],o
if __name__=="__main__":
    if len(sys.argv)<2:
        print(ns,np_,hex(doff),hex(dlen),"props at",hex(po), "total",sum(n for n,_ in sub))
        for k in (0,1,2,3,500,501,502,503,504,20000,20001,28060,28061,28062,28063): print(k,ent(k).hex(" "))
        print("0xF9:",[hex(x) for x in sub[0xF9]])
    for a in sys.argv[1:]:
        lo,_,hi=a.partition("-"); lo=int(lo,16); hi=int(hi,16) if hi else lo
        for i in range(lo,hi+1):
            v=item(i)
            print(f"{i:08x}", "-" if v is None else f"attr {v[0]:04x} len {len(v[1])} at {v[2]:x}: {v[1][:40].hex(' ')}")
