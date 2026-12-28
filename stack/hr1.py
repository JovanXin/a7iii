import sys,time,os,glob; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests')
import numpy as np, cv2, synth
from stackphotos import exif, frames, color, align, merge, talk, refine
N=int(sys.argv[1]); full=float(sys.argv[2]); lens=float(sys.argv[3]); O=4
w,h=1200,800; rng=np.random.default_rng(7); big0=synth.scene(O*w,O*h,5); big=cv2.GaussianBlur(big0,(0,0),lens*O) if lens>0 else big0
def shake(shift,rot,persp=0):
    a=np.deg2rad(rng.normal()*rot); c=np.array([[1,0,-w/2],[0,1,-h/2],[0,0,1.]]); R=np.array([[np.cos(a),-np.sin(a),0],[np.sin(a),np.cos(a),0],[0,0,1]]); P=np.eye(3); P[2,:2]=rng.normal(size=2)*persp
    T=np.eye(3); T[:2,2]=rng.normal(size=2)*shift; return T@np.linalg.inv(c)@P@R@c
def view(b,H,s):   # box pixels of 1/s sensor pixel
    S=np.array([[1/s,0,(1/s-1)/2],[0,1/s,(1/s-1)/2],[0,0,1]]); M=H@S; W_,H_=int(w*s),int(h*s); out=np.zeros((H_,W_,3),np.float32); yy,xx=np.mgrid[0:H_,0:W_].astype(np.float64); n=int(O/s)
    for a in range(n):
        for c in range(n):
            x,y=xx+(a+.5)/n-.5,yy+(c+.5)/n-.5; d=M[2,0]*x+M[2,1]*y+M[2,2]; u=((M[0,0]*x+M[0,1]*y+M[0,2])/d+.5)*O-.5; v=((M[1,0]*x+M[1,1]*y+M[1,2])/d+.5)*O-.5
            out+=cv2.remap(b,u.astype(np.float32),v.astype(np.float32),cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
    return out/n/n
for f in glob.glob('syn/h*.dng'): os.unlink(f)
Hs=[shake(12,.25,1e-6) for i in range(N)]
for i in range(N): synth.write_dng('syn/h%02d.dng'%i,synth.sensor(view(big,Hs[i],1),1,full,3,np.random.default_rng(100+i)),synth.later(i),1/250,iso=400)
shots=[exif.read('syn/h%02d.dng'%i) for i in range(N)]
st=refine.Store(); t=time.time(); r=merge.average(shots,talk.Talk(True),ghosts=True,store=st); print('average %.1fs'%(time.time()-t)); ref=r['ref']
P=lambda a,b: synth.psnr(a,b,40)
t1=view(big,Hs[ref],1); t2=view(big,Hs[ref],2); t2s=view(big0,Hs[ref],2)     # t2: through the same lens; t2s: perfect lens
one=frames.Photo(shots[ref]).ready().rgb(); up=lambda a: cv2.resize(a,(2*w,2*h),interpolation=cv2.INTER_CUBIC)
print('N %d full %g lens %.2f'%(N,full,lens)); print('1x: single %.2f clean %.2f'%(P(one,t1),P(r['image'],t1))); print('2x (same lens): single+cubic %.2f clean+cubic %.2f best possible from 1x %.2f'%(P(up(one),t2),P(up(r['image']),t2),P(up(t1),t2)),' vs perfect lens: %.2f %.2f'%(P(up(one),t2s),P(up(r['image']),t2s)))
half=lambda a: cv2.resize(a,(w,h),interpolation=cv2.INTER_AREA)
for rounds in (1,2,3,4,6,10):
    for reach in (1.1,):
        out=np.empty((2*h,2*w,3),np.float32); t=time.time(); refine.refine(r['image'],st,2,rounds,None,lambda y,p: out.__setitem__(slice(y,y+len(p)),p),reach=reach); print('rounds',rounds,'reach',reach,'2x: %.2f (perfect lens %.2f)  back at 1x: %.2f'%(P(out,t2),P(out,t2s),P(half(out),t1)),'%.2fs'%(time.time()-t))
np.save('out/hr_out.npy',out.astype(np.float16)); np.save('out/hr_t2.npy',t2.astype(np.float16)); np.save('out/hr_one.npy',up(one).astype(np.float16))
