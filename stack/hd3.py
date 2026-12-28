import sys,time,os,glob,resource; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests')
import numpy as np, cv2, synth
from stackphotos import exif, frames, color, talk, hdr, finish
# a scene with a wide range: indoor + bright window; bracket -2 0 +2, hand-held, noise, clipping, one moving thing
mode=sys.argv[1] if len(sys.argv)>1 else 'hand'; full=float(sys.argv[2]) if len(sys.argv)>2 else 30000; evs=[float(v) for v in (sys.argv[3] if len(sys.argv)>3 else '0,-2,2').split(',')]
w,h=1500,1000; rng=np.random.default_rng(3); big=synth.scene(2*w,2*h,5)
yy,xx=np.mgrid[0:2*h,0:2*w].astype(np.float32)
win=np.zeros((2*h,2*w),np.float32); cv2.rectangle(win,(1700,300),(2500,1300),1.0,-1); win=cv2.GaussianBlur(win,(0,0),1.0)
light=0.10+win*6.0+0.25*np.exp(-((xx-2100)**2+(yy-1000)**2)/(2*500**2)); light*=1-0.7*np.exp(-((xx-400)**2+(yy-1500)**2)/(2*400**2))
big=(big*light[...,None]).astype(np.float32); print('scene range: 1%%..99.9%% = %.4f .. %.2f'%(np.quantile(big[...,1],.01),np.quantile(big[...,1],.999)))
def shake(): 
    if mode=='tripod': return np.eye(3)
    a=np.deg2rad(rng.normal()*.2); c=np.array([[1,0,-w/2],[0,1,-h/2],[0,0,1.]]); R=np.array([[np.cos(a),-np.sin(a),rng.normal()*8],[np.sin(a),np.cos(a),rng.normal()*8],[0,0,1]]); return np.linalg.inv(c)@R@c
for f in glob.glob('syn/b*.dng'): os.unlink(f)
Hs=[shake() for _ in evs]; Hs[0]=np.eye(3); T=[]
for i,ev in enumerate(evs):
    b=big.copy()
    if mode!='still': cv2.circle(b,(int(900+i*160),1500),90,(0.10,.05,.03),-1,cv2.LINE_AA); cv2.circle(b,(int(1800+i*180),600),80,(1.2,1.0,.5),-1,cv2.LINE_AA)
    v=synth.moved(b,Hs[i],w,h); T.append(v)
    synth.write_dng('syn/b%d.dng'%i,synth.sensor(v,2.0**ev,full,3,np.random.default_rng(50+i)),synth.later(i),1/60*2**ev,bias=ev)

for i,ev in enumerate(evs):
    a=synth.sensor(T[i],2.0**ev,full,3,np.random.default_rng(50+i)); synth.write_dng('syn/b%d.dng'%i,a,synth.later(i),1/60*2**ev,bias=ev)
    p=frames.Photo(exif.read('syn/b%d.dng'%i)).ready(); synth.write_jpg('syn/b%d.jpg'%i,color.develop(p.rgb(),p.cam,'srgb',8),synth.later(i),1/60*2**ev,bias=ev)
shots=[exif.read('syn/b%d.jpg'%i) for i in range(len(evs))]
t=time.time(); r=hdr.merge(shots,talk.Talk(True)); print('ref',r['ref'],'ev',np.round(r['ev'],3),'still',r['still'],'%.1fs'%(time.time()-t))
F=finish.Finish((w,h),r['series'],deep=True); hdr.finish(r,F)
import subprocess
F2=finish.Finish((w,h),r['series']); img=r['image']*np.float32(r['middle']); F2.whole(np.minimum(img,1))
ref=[i for i,v in enumerate(evs) if v==0][0]; jp=cv2.imread('syn/b%d.jpg'%ref)[...,::-1]
print('merged at the middle exposure against the camera JPEG of that exposure: mean difference (8 bit)',np.abs(F2.p8.astype(int)-jp).mean(0).mean(0),'(photos are moved against each other: only a rough check)')
cv2.imwrite('out/hdj.jpg',np.concatenate([np.concatenate([cv2.imread('syn/b%d.jpg'%i) for i in range(2)],1),np.concatenate([F2.p8[...,::-1],F.p8[...,::-1]],1)],0),[cv2.IMWRITE_JPEG_QUALITY,92])
