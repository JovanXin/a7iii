import struct,sys,os,glob
P=os.path.expanduser('~/Pictures/2026/2026-12-22/')
dec=[0]*256
for i in range(249): dec[(i*i*i)%249]=i
for i in range(249,256): dec[i]=i
dec=bytes(dec)
SZ={1:1,2:1,3:2,4:4,5:8,6:1,7:1,8:2,9:4,10:8,13:4}
def ifd(b,off,e='<'):
    n=struct.unpack_from(e+'H',b,off)[0]; d={}
    for i in range(n):
        t,ty,c=struct.unpack_from(e+'HHI',b,off+2+12*i); sz=SZ.get(ty,1)*c; p=off+2+12*i+8
        if sz>4: p=struct.unpack_from(e+'I',b,p)[0]
        d[t]=(ty,c,p,sz)
    return d
for f in sorted(glob.glob(P+'*.ARW')):
    with open(f,'rb') as h: b=h.read(300000)
    d=ifd(b,8); x=ifd(b,struct.unpack_from('<I',b,d[34665][2])[0]); m=ifd(b,x[0x927c][2])
    def sub(t):
        ty,c,p,s=m[t]; return b[p:p+s].translate(dec)
    a=sub(0x9400); q=sub(0x9402); s5=sub(0x9405)
    et=struct.unpack_from('<II',b,x[0x829a][2])
    print(os.path.basename(f)[:8],b[x[0x9003][2]+11:x[0x9003][2]+19].decode(),'et %d/%d'%et,
      '| rel2',a[9],'shot#',struct.unpack_from('<I',a,10)[0],'seqimg',struct.unpack_from('<I',a,18)[0],'len',a[22],'seqfile',struct.unpack_from('<I',a,26)[0],'lenf',a[30],
      '| fm',q[22]&0x7f,'area',q[23],'pos',q[45],'temp',struct.unpack_from('b',q,4)[0],
      '| 9405 iso',struct.unpack_from('<H',s5,4)[0],struct.unpack_from('<H',s5,6)[0],'et2 %.6f'%(2**(16-struct.unpack_from('<H',s5,14)[0]/256)),'et %d/%d'%struct.unpack_from('<II',s5,16),'style',s5[74],'dist',s5[90],s5[91],
      '| b049',struct.unpack_from('<H',b,m[0xb049][2])[0] if 0xb049 in m else None, struct.unpack_from('<H',b,m[0xb04a][2])[0] if 0xb04a in m else None)
print([hex(t) for t in m])
