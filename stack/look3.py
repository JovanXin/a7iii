import sys,os,cv2,numpy as np; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev'))
from stackphotos import exif,frames,color
# look3.py SERIES_FILE RESULT.jpg SCALE X Y ...: one photo enlarged | result, same place, 1:1 of the result
s=[exif.read(sys.argv[1])]; S=frames.Series(s); S.set_reference(0); one=color.develop(S.load(0).rgb(),S.cam,'srgb',8)[...,::-1]; r=cv2.imread(sys.argv[2],cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION); k=float(sys.argv[3]); print(one.shape,r.shape)
P=[]
for i in range(4,len(sys.argv),2):
    x,y=int(sys.argv[i]),int(sys.argv[i+1]); w,h=int(900/k),int(420/k); a=cv2.resize(one[y:y+h,x:x+w],(900,420),interpolation=cv2.INTER_CUBIC); X,Y=int(x*k),int(y*k); P.append(np.concatenate([a,r[Y:Y+420,X:X+900]],1))
cv2.imwrite('syn/v4.png',np.concatenate(P,0))
