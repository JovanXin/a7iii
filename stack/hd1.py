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
shots=[exif.read('syn/b%d.dng'%i) for i in range(len(evs))]
t=time.time(); r=hdr.merge(shots,talk.Talk(True)); t1=time.time()-t; ref=r['ref']; img=r['image']; e_ref=2.0**evs[ref]; truth=T[ref]*e_ref
print('ref',ref,'ev',np.round(r['ev'],3),'true',[v-evs[ref] for v in evs],'still',r['still'],'middle %.3f'%r['middle'],'%.1fs'%t1)
def err(a,cut=16):     # error in stops (log2) where there is light
    d=np.log2(np.maximum(a,1e-4)/np.maximum(truth,1e-4))[cut:-cut,cut:-cut]; return np.sqrt(np.mean(np.clip(d,-2,2)**2)), np.quantile(np.abs(d),.99)
one=frames.Photo(shots[ref]).ready().rgb()
print('error in stops (rms, 99%%): one photo %.3f %.3f | merged %.3f %.3f'%(err(one)+err(img)))
D=lambda a,k: synth.psnr(a*k,truth*k,16)
print('dB at -2/0/+2 stops: one photo %.1f %.1f %.1f | merged %.1f %.1f %.1f'%(D(one,.25),D(one,1),D(one,4),D(img,.25),D(img,1),D(img,4)))
F=finish.Finish((w,h),r['series'],deep=True); t=time.time(); hdr.finish(r,F); print('finish %.1fs'%(time.time()-t))
S=lambda a: color.develop(a,r['series'].cam,'srgb',8)
cv2.imwrite('out/hd1.jpg',np.concatenate([np.concatenate([S(one/4),S(one)],1),np.concatenate([S(np.minimum(one*4,1)),F.p8],1)],0)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,93])
cv2.imwrite('out/hd1t.jpg',np.concatenate([np.concatenate([S(img/4),S(img)],1),np.concatenate([S(img*4),S(truth*4)],1)],0)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,93])
print('peak MB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6)
g=None
import stackphotos.hdr as hh
k=color.WIDE_Y@np.asarray(r['series'].cam,np.float32); L=np.empty(img.shape[:2],np.float32); hh._bright(img,np.float32(k*r['middle']),L); ev=np.log2(2.0**r['ev']/r['middle']); G=np.log2(hh.local_exposure(L,(ev.min(),ev.max())))
for lo,hi in ((0,.005),(.005,.01),(.01,.02),(.02,.05),(.05,.1),(.1,.2),(.2,.5),(.5,1),(1,2),(2,9)):
    m=(L>=lo)&(L<hi)
    if m.any(): print('  light %.3f-%.3f share %.2f gain stops median %.2f (10%% %.2f, 90%% %.2f)'%(lo,hi,m.mean(),np.median(G[m]),*np.quantile(G[m],(.1,.9))))
