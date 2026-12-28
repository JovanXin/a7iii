import sys,cv2,numpy as np
# rows = crops, columns = files
out=sys.argv[1]; size=[int(v) for v in sys.argv[2].split('x')]; sc=float(sys.argv[3]); pts=[tuple(int(v) for v in p.split(',')) for p in sys.argv[4].split('/')]; fs=sys.argv[5:]
def rd(f):
    a=cv2.imread(f,cv2.IMREAD_UNCHANGED|cv2.IMREAD_IGNORE_ORIENTATION); return (a>>8).astype(np.uint8) if a.dtype==np.uint16 else a
I=[rd(f) for f in fs]; rows=[]
for x,y in pts:
    r=[]
    for a in I:
        c=a[y:y+size[1],x:x+size[0]]; c=cv2.resize(c,None,fx=sc,fy=sc,interpolation=cv2.INTER_NEAREST if sc>1 else cv2.INTER_AREA) if sc!=1 else c
        r+= [c,np.full((c.shape[0],6,3),255,np.uint8)]
    r=np.concatenate(r[:-1],1); rows+=[r,np.full((6,r.shape[1],3),255,np.uint8)]
cv2.imwrite(out,np.concatenate(rows[:-1],0),[cv2.IMWRITE_JPEG_QUALITY,95])
