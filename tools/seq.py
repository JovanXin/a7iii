"""Decode av-cam's mode sequencer: request table and scripts."""
import struct, collections, sys
raw=open("/Users/jovanxin/a7iii-lab/fw404/av-cam.bin","rb").read(); B=0x635C6000
def u32(a): return struct.unpack_from("<I",raw,a-B)[0]
def u16(a): return struct.unpack_from("<H",raw,a-B)[0]
REQ=0x6473E0C0; N=0x181
recs=[struct.unpack_from("<4I",raw,REQ-B+i*16) for i in range(N)]
# script records {id, table, count, ...}: 16-byte stride somewhere in 0x6473a000..0x6473e0c0
scripts={}
for a in range(0x6473A000,REQ,4):
    i,t,c=u32(a),u32(a+4),u32(a+8)
    if 0<i<0x200 and 0x63E80000<=t<0x63E8F000 and 0<c<200: scripts.setdefault(i,set()).add((t,c))
def steps(t,c): return [u16(t+2*k) for k in range(c)]
def last(mod,t,c):
    v=[x for x in steps(t,c) if not x&0x8000 and x>>8==mod]; return v
if __name__=="__main__":
    print("requests:",collections.Counter(hex(r[1]) for r in recs).most_common(60))
    print("paths:",sorted({hex(r[0]) for r in recs}))
    print("scripts:",len(scripts), "ids",[hex(i) for i in sorted(scripts)][:80])
