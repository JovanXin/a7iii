import sys,os,cv2,numpy as np; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev'))
from stackphotos import exif,frames,color
# look2.py REF RESULT X Y [X Y]: one photo converted alone | the result, 1:1
s=[exif.read('real/%s.ARW'%sys.argv[1])]; S=frames.Series(s); S.set_reference(0); one=color.develop(S.load(0).rgb(),S.cam,'srgb',8)[...,::-1]; r=cv2.imread(sys.argv[2],cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION); print(one.shape,r.shape)
P=[]
for i in range(3,len(sys.argv),2):
    x,y=int(sys.argv[i]),int(sys.argv[i+1]); P.append(np.concatenate([a[y-210:y+210,x-450:x+450] for a in (one,r)],1))
cv2.imwrite('out/look2.png',np.concatenate(P,0))
