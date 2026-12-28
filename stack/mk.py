# list the TIFF/EXIF/MakerNote structure of an ARW: tag numbers, types, counts (values only for harmless shooting data)
import struct,sys
def ifd(b,off,base=0,e='<'):
    n=struct.unpack_from(e+'H',b,base+off)[0]; out=[]
    for i in range(n):
        t,ty,c=struct.unpack_from(e+'HHI',b,base+off+2+12*i); sz={1:1,2:1,3:2,4:4,5:8,6:1,7:1,8:2,9:4,10:8,11:4,12:8,13:4}.get(ty,1)*c
        p=base+off+2+12*i+8
        if sz>4: p=base+struct.unpack_from(e+'I',b,p)[0]
        out.append((t,ty,c,p,sz))
    nxt=struct.unpack_from(e+'I',b,base+off+2+12*n)[0]
    return out,nxt
b=open(sys.argv[1],'rb').read()
print(b[:8]); o=struct.unpack_from('<I',b,4)[0]
def val(x):
    t,ty,c,p,sz=x
    if ty==2: return b[p:p+sz][:40]
    f={1:'B',3:'H',4:'I',6:'b',7:'B',8:'h',9:'i'}.get(ty)
    if f and c<=8: return struct.unpack_from('<%d%s'%(c,f),b,p)
    if ty in(5,10) and c<=4: return struct.unpack_from('<%d%s'%(2*c,'I' if ty==5 else 'i'),b,p)
    return '...'
k=0
while o:
    tags,n=ifd(b,o); print('IFD',k,'at',o,'next',n)
    for x in tags: print('   %04x %5d type%d n=%d'%(x[0],x[0],x[1],x[2]),val(x) if x[0] not in (315,33432,700) else '(hidden)')
    if k==0: t0=tags
    o=n;k+=1
d={x[0]:x for x in t0}
for tag in (330,34665,50740):
    if tag in d:
        for s in struct.unpack_from('<%dI'%d[tag][2] if d[tag][1]==4 or d[tag][1]==13 else '<I',b,d[tag][3]):
            tags,n=ifd(b,s); print('SUB',tag,'at',s,'next',n)
            for x in tags: print('   %04x %5d type%d n=%d'%(x[0],x[0],x[1],x[2]),val(x) if x[0] not in (0xa431,0xa435,0xa430) else '(hidden)')
            if tag==34665: ex={x[0]:x for x in tags}
mn=ex[0x927c]; print('maker', mn[2:], b[mn[3]:mn[3]+16])
