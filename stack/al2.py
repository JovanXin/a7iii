import sys,time,os; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests')
import numpy as np, cv2, synth
from stackphotos import exif, frames, color, align
big=synth.scene(3000,2000,5); w,h=1500,1000
cv2.imwrite('out/syn.jpg',color.develop(cv2.resize(big,(1500,1000),interpolation=cv2.INTER_AREA),synth.CAM,'srgb',8)[...,::-1])
def photo(H,full,seed,name,ex=1.0,dist=0):
    im=synth.moved(big,H,w,h) if not dist else distort(big,H,dist); synth.write_dng('syn/%s.dng'%name,synth.sensor(im,ex,full,3,np.random.default_rng(seed)),synth.T0,1/250); return frames.Photo(exif.read('syn/%s.dng'%name)).ready()
def lens(x,y,k):   # simple barrel distortion about the centre: undistorted -> distorted position
    cx,cy=(w-1)/2,(h-1)/2; r2=((x-cx)**2+(y-cy)**2)/(cx**2+cy**2); f=1+k*r2; return cx+(x-cx)*f, cy+(y-cy)*f
def inv(x,y,k):
    u,v=x.copy(),y.copy()
    for _ in range(12): a,b=lens(u,v,k); u,v=u-(a-x),v-(b-y)
    return u,v
def distort(big,H,k):
    yy,xx=np.mgrid[0:h,0:w].astype(float); u,v=inv(xx,yy,k); q=align.apply(H,np.stack([u,v],-1)); 
    o=np.zeros((h,w,3),np.float32)
    for a in (-.25,.25):
        for b in (-.25,.25): o+=cv2.remap(big,((q[...,0]+a+.5)*2-.5).astype(np.float32),((q[...,1]+b+.5)*2-.5).astype(np.float32),cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
    return o/4
rng=np.random.default_rng(2)
def shake(shift,rot,persp=0):
    a=np.deg2rad(rng.normal()*rot); c=np.array([[1,0,-w/2],[0,1,-h/2],[0,0,1.]]); R=np.array([[np.cos(a),-np.sin(a),0],[np.sin(a),np.cos(a),0],[0,0,1]]); P=np.eye(3); P[2,:2]=rng.normal(size=2)*persp
    T=np.eye(3); T[:2,2]=rng.normal(size=2)*shift; return T@np.linalg.inv(c)@P@R@c
yy,xx=np.mgrid[20:h-20:20,20:w-20:20]; G=np.stack([xx.ravel(),yy.ravel()],-1).astype(float)
for full,nm in ((60000,'ISO 100'),(6000,'ISO 1600'),(1000,'ISO 8000')):
    ref=photo(np.eye(3),full,1,'r'); va=align.View(ref)
    for sh,ro,pe in ((0.3,0,0),(5,.1,1e-7),(30,.5,2e-6),(120,1.5,2e-6)):
        e=[]; 
        for k in range(3):
            H=shake(sh,ro,pe); b=photo(H,full,10+k,'b'); t=time.time(); vb=align.View(b); m=align.align(va,vb,'free'); dt=time.time()-t
            # photo b shows scene point H(x) at pixel x; reference shows x at x: so ref pixel p is found in b at inv(H)(p)
            tr=align.apply(np.linalg.inv(H),G); d=np.sqrt(((align.apply(m.H,G)-tr)**2).sum(1)); e.append((d.mean(),d.max(),m.ok))
        print(nm,'shake %g px %g deg'%(sh,ro),'mean/max error px:',[('%.3f/%.3f'%(a,b),ok) for a,b,ok in e],'%.2fs'%dt)
for k in (0.0,-0.03):
    ref=photo(np.eye(3),20000,1,'r',dist=k or 1e-9); va=align.View(ref)
    for j in range(3):
        H=shake(25,.3,1e-6); b=photo(H,20000,20+j,'b',dist=k or 1e-9); vb=align.View(b)
        ux,uy=inv(G[:,0],G[:,1],k); q=align.apply(np.linalg.inv(H),np.stack([ux,uy],-1)); tr=np.stack(lens(q[:,0],q[:,1],k),-1)
        for bend in (0,8,14):
            m=align.align(va,vb,'free',bend); p=align.apply(m.H,G); 
            if bend: p=p+align._sample(m.bend,G)
            d=np.sqrt(((p-tr)**2).sum(1)); print('distortion',k,'bend',bend,'mean %.3f p95 %.3f max %.3f'%(d.mean(),np.quantile(d,.95),d.max()),m.ok)
