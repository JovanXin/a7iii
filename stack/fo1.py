import sys,time,os,glob,resource; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests')
import numpy as np, cv2, synth
from stackphotos import exif, frames, color, talk, focus
n=int(sys.argv[1]); full=float(sys.argv[2]); strength=float(sys.argv[3]); move=float(sys.argv[4]) if len(sys.argv)>4 else 1.0
w,h=1200,800; key='%d_%g_%g_%g'%(n,full,strength,move); rng=np.random.default_rng(3)
L=synth.depth_scene(w+60,h+40,5); zs=np.linspace(0,1,n); c=np.array([[1,0,-(w+59)/2],[0,1,-(h+39)/2],[0,0,1.]])
def H(i): s=1+0.04*move*(i/(n-1)); T=np.eye(3); T[:2,2]=rng.normal(size=2)*0.8*move; return np.linalg.inv(c)@np.diag([s,s,1.])@T@c     # output px -> scene px
Hs=[]; tr=synth.depth_view(L,0,0)
off=np.array([[1,0,30],[0,1,20],[0,0,1.]])
for f in glob.glob('syn/f*.dng'): os.unlink(f)
view=lambda a,M: cv2.warpPerspective(a,M,(w,h),flags=cv2.INTER_LANCZOS4|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REFLECT_101)
for i,z in enumerate(zs):
    M=H(i)@off; Hs.append(M); v=np.clip(view(synth.depth_view(L,z,strength),M),0,1); synth.write_dng('syn/f%03d.dng'%i,synth.sensor(v,1,full,3,np.random.default_rng(i)),synth.later(i),1/60)
shots=[exif.read('syn/f%03d.dng'%i) for i in range(n)]
t=time.time(); r=focus.focus(shots,talk.Talk(True)); dt=time.time()-t; img=r['image']; truth=np.clip(view(tr,Hs[r['ref']]),0,1)
edge=view(synth.near_edges(L,14).astype(np.float32),Hs[r['ref']])>.5
def P(a):
    f=lambda x: color.encode(np.clip(x,0,1)); d=((f(a)-f(truth))**2).mean(2)[24:-24,24:-24]; e=edge[24:-24,24:-24]; q=lambda m: -10*np.log10(d[m].mean()); return '%.2f dB (near depth edges %.2f, elsewhere %.2f)'%(q(d>=0),q(e),q(~e))
from stackphotos import align
print('n',n,'full',full,'blur',strength,'ref',r['ref'],'bad',r['bad'],'%.1fs'%dt)
# alignment error
S=frames.Series(shots); S.set_reference(r['ref']); mv=focus.chain(S,talk.Talk(True))[0]; g=np.stack(np.meshgrid(np.linspace(0,w,9),np.linspace(0,h,7)),-1).reshape(-1,2)
E=[np.sqrt(((align.apply(np.linalg.inv(Hs[i])@Hs[r['ref']],g)-align.apply(mv[i].H,g))**2).sum(1)).max() for i in range(n)]; print('alignment error px: largest corner error mean %.3f max %.3f'%(np.mean(E),np.max(E)))
ph=[S.load(i).rgb() for i in range(n)]
print('best single',max(P(mv[i].warp(ph[i],fill=0)) for i in range(n)))
al=np.stack([np.nan_to_num(mv[i].warp(ph[i],fill=0)) for i in range(n)]); print('mean of all',P(al.mean(0)))
def simple(a):   # the usual simple method: strongest smoothed Laplacian decides per pixel
    e=np.stack([cv2.GaussianBlur(np.abs(cv2.Laplacian(np.sqrt(np.maximum(v@focus.LUMA,0)),cv2.CV_32F)),(0,0),3) for v in a]); k=e.argmax(0); return np.take_along_axis(a,k[None,...,None],0)[0]
b=simple(al); print('simple sharpest-pixel method',P(b),'; without lining up',P(simple(np.stack(ph))))
print('this tool',P(img))
synth.write_dng('syn/ideal.dng',synth.sensor(truth,1,full,3,np.random.default_rng(99)),synth.later(0),1/60); print('one ideal all-sharp photo with the same noise:',P(frames.Photo(exif.read('syn/ideal.dng')).ready().rgb()))
S8=lambda a: color.develop(a,r['series'].cam,'srgb',8)[...,::-1]
for k,a in (('truth',truth),('simple',b),('tool',img),('first',ph[r['ref']])): cv2.imwrite('out/fo_%s.png'%k,S8(a.astype(np.float32)))
np.save('out/fo_idx.npy',r['index'][0])
