import sys,os,cv2,numpy as np; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev'))
from stackphotos import exif,frames,align,motion,best
from stackphotos.talk import Talk
names=sys.argv[1:]; shots=[exif.read('real/%s.ARW'%n) for n in names]
print([(s.stem,s.shutter_text,s.aperture,s.iso,s.focal,s.orientation,s.drive) for s in shots])
ims=[cv2.imread('real/%s.JPG'%n,cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION) for n in names]
s=motion.watch(shots,Talk(True),'auto',4); H=[np.eye(3) if m is None else m.H for m in s.moves]; print('moving share restless %.2f'%s.restless,'chosen',[bool(m and m.chosen) for m in s.moments],'reference',names[s.ref])
g=cv2.cvtColor(ims[s.ref],cv2.COLOR_BGR2GRAY).astype(np.float32); e=cv2.blur(np.abs(cv2.Laplacian(g,cv2.CV_32F)),(400,400)); e[:300]=0; e[-300:]=0; e[:,:300]=0; e[:,-300:]=0
P=[]
for k in range(2):
    y,x=np.unravel_index(e.argmax(),e.shape); e[max(0,y-700):y+700,max(0,x-700):x+700]=0; row=[]
    for im,h in zip(ims,H):
        p=h@np.array([x,y,1.]); a,b=int(p[0]/p[2]),int(p[1]/p[2]); row.append(im[b-210:b+210,a-300:a+300])
    P.append(np.concatenate(row,1))
cv2.imwrite('out/look1.png',np.concatenate(P,0))
