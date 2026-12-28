import sys,cv2,numpy as np
# side by side: files, optional crop x,y,w,h, scale
out=sys.argv[1]; crop=[int(v) for v in sys.argv[2].split(',')] if sys.argv[2]!='-' else None; sc=float(sys.argv[3]); ims=[]
for f in sys.argv[4:]:
    a=cv2.imread(f,cv2.IMREAD_UNCHANGED if f.endswith('.tif') else cv2.IMREAD_COLOR)
    if a.dtype==np.uint16: a=(a>>8).astype(np.uint8)
    if crop: x,y,w,h=crop; a=a[y:y+h,x:x+w]
    if sc!=1: a=cv2.resize(a,None,fx=sc,fy=sc,interpolation=cv2.INTER_AREA if sc<1 else cv2.INTER_NEAREST)
    ims.append(a); ims.append(np.full((a.shape[0],8,3),255,np.uint8))
cv2.imwrite(out,np.concatenate(ims[:-1],1),[cv2.IMWRITE_JPEG_QUALITY,92])
