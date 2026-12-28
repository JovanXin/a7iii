import sys,time,os,glob; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests')
import numpy as np, cv2, synth
from stackphotos import exif, frames, color, align, merge, talk
w,h=1500,1000; big=synth.scene(2*w,2*h,5); rng=np.random.default_rng(7)
N=int(sys.argv[1]) if len(sys.argv)>1 else 8; full=float(sys.argv[2]) if len(sys.argv)>2 else 1500
def shake(shift,rot,persp=0):
    a=np.deg2rad(rng.normal()*rot); c=np.array([[1,0,-w/2],[0,1,-h/2],[0,0,1.]]); R=np.array([[np.cos(a),-np.sin(a),0],[np.sin(a),np.cos(a),0],[0,0,1]]); P=np.eye(3); P[2,:2]=rng.normal(size=2)*persp
    T=np.eye(3); T[:2,2]=rng.normal(size=2)*shift; return T@np.linalg.inv(c)@P@R@c
objs=[(300,300,60,40,(0.5,0.3,0.1),1.0),(900,500,90,60,(0.05,0.05,0.05),1.0),(700,800,120,60,None,1.12),(1200,250,100,80,None,1.25)]   # last two: faint, brighten the ground by 12 / 25 %
def frame(i,H):
    b=big.copy(); 
    for k,(x,y,a,c,col,g) in enumerate(objs):
        cx,cy=(x+(i-N//2)*(25 if k%2==0 else -31))*2,(y+(i-N//2)*(9 if k<2 else -14))*2; m=np.zeros(b.shape[:2],np.uint8); cv2.ellipse(m,(int(cx),int(cy)),(a,c),20*i,0,360,255,-1,cv2.LINE_AA); m=m[...,None].astype(np.float32)/255
        b=b*(1-m)+m*(np.array(col,np.float32) if col else b*g)
    return synth.moved(b,H,w,h)
for f in glob.glob('syn/c*.dng'): os.unlink(f)
Hs=[shake(12,.25,1e-6) for i in range(N)]; ims=[]
for i in range(N):
    im=frame(i,Hs[i]); ims.append(im); synth.write_dng('syn/c%02d.dng'%i,synth.sensor(im,1,full,3,np.random.default_rng(100+i)),synth.later(i),1/60,iso=6400)
shots=[exif.read('syn/c%02d.dng'%i) for i in range(N)]
t=time.time(); r=merge.average(shots,talk.Talk(True),ghosts=True); dt=time.time()-t; ref=r['ref']; truth=ims[ref]
one=frames.Photo(shots[ref]).ready().rgb()
r2=merge.average(shots,talk.Talk(True),ghosts=False); im2=r2["image"]; t2=ims[r2['ref']]
naive=np.mean([frames.Photo(s).ready().rgb() for s in shots],0)
print('N',N,'full',full,'ref',ref,'time %.1f'%dt,'kept %.2f of %d'%(r['kept'].mean(),N))
P=synth.psnr
print('single %.2f | no alignment %.2f | aligned plain mean %.2f | clean %.2f dB'%(P(one,truth),P(naive,truth),P(im2,t2),P(r['image'],truth)))
# areas touched by the objects
diff=np.max([np.abs(synth.moved(synth.moved(big*0+1,np.eye(3),w,h),np.eye(3),w,h)[...,0]*0) for _ in range(1)],0)
yy,xx=np.mgrid[0:h,0:w]
for k,(x,y,a,c,col,g) in enumerate(objs):
    m=np.zeros((h,w),bool)
    for i in range(N):
        cx,cy=x+(i-N//2)*(25 if k%2==0 else -31),y+(i-N//2)*(9 if k<2 else -14); m|=((xx-cx)**2+(yy-cy)**2)<(max(a,c)/2+18)**2
    e=lambda a,b: -10*np.log10(np.mean((color.encode(np.clip(a,0,1))-color.encode(np.clip(b,0,1)))[m]**2))
    bias=lambda a,b: np.abs(cv2.blur((color.encode(np.clip(a,0,1))-color.encode(np.clip(b,0,1))),(15,15)))[m].max()
    print('  object',k,'(contrast %s)'%('strong' if col else '%d%%'%(g*100-100)),'single %.1f plain %.1f clean %.1f dB'%(e(one,truth),e(im2,t2),e(r['image'],truth)),'largest ghost (15 px mean): plain %.3f clean %.3f single %.3f'%(bias(im2,t2),bias(r['image'],truth),bias(one,truth)))
cv2.imwrite('out/cl2.jpg',color.develop(np.concatenate([one,r['image']],1),synth.CAM,'srgb',8)[...,::-1]); cv2.imwrite('out/cl2k.jpg',(r['kept']/N*255).astype(np.uint8))
