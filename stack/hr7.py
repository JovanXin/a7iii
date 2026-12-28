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

from stackphotos import highres
class Out:
    def __init__(self,size,series): self.a=np.empty((size[1],size[0],3),np.float32)
    def put(self,y,p): self.a[y:y+len(p)]=p
highres.CURVES={}; t=time.time(); f=highres.highres(shots,talk.Talk(True),float(sys.argv[4]) if len(sys.argv)>4 else None,Out); o=f.pop('out').a; print(f,'%.1fs'%(time.time()-t))
sc=int(round(f['scale']*4))/4; ref=f['ref']; P=lambda a,b: synth.psnr(a,b,40)
B=big; O2=O
def view_any(b,H,s):
    k=6; W_,H_=int(w*s),int(h*s); out=np.zeros((H_,W_,3),np.float32); yy,xx=np.mgrid[0:H_,0:W_].astype(np.float64)
    for a in range(k):
        for c in range(k):
            x=(xx+(a+.5)/k)/s-.5; y=(yy+(c+.5)/k)/s-.5; d=H[2,0]*x+H[2,1]*y+H[2,2]; u=((H[0,0]*x+H[0,1]*y+H[0,2])/d+.5)*O-.5; v=((H[1,0]*x+H[1,1]*y+H[1,2])/d+.5)*O-.5
            out+=cv2.remap(b,u.astype(np.float32),v.astype(np.float32),cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
    return out/k/k
tr=view_any(big,Hs[ref],sc); one=frames.Photo(shots[ref]).ready().rgb(); mx,my=np.meshgrid((np.arange(tr.shape[1])+.5)/sc-.5,(np.arange(tr.shape[0])+.5)/sc-.5); up=cv2.remap(one,mx.astype(np.float32),my.astype(np.float32),cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
print('scale',sc,'single enlarged %.2f dB, merged %.2f dB'%(P(up,tr),P(o[:tr.shape[0],:tr.shape[1]],tr)))
# true limits: correlation with the truth
from stackphotos.highres import _rings,_limit
def lim(a):
    S=np.zeros((3,24)); n=256
    for y in range(40,tr.shape[0]-n-40,n):
        for x in range(40,tr.shape[1]-n-40,n): S+=np.stack(_rings(np.sqrt(np.maximum(a[y:y+n,x:x+n,1],0)+.003),np.sqrt(np.maximum(tr[y:y+n,x:x+n,1],0)+.003)))
    c=S[0]/np.sqrt(S[1]*S[2]); print('   true corr^2',' '.join('%.2f'%v for v in c*np.abs(c))); return _limit(c,np.sqrt(.5))*500*sc
print('  freq (lp/1000px)',' '.join('%4d'%((i+.5)/24*1000) for i in range(24))); print('  curve one     ',' '.join('%.2f'%v for v in highres.CURVES['one'])); print('  curve many    ',' '.join('%.2f'%v for v in highres.CURVES['many'])); a,b=lim(up),lim(o); print('true limits: single %.0f merged %.0f gain %.2f'%(a,b,b/a))
np.save('out/hr_out.npy',o.astype(np.float16)); np.save('out/hr_t2.npy',tr.astype(np.float16)); np.save('out/hr_one.npy',up.astype(np.float16))
