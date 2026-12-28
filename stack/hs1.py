import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, time
from stackphotos import exif, frames, color, hdrstack, hdr, focus, finish
from stackphotos.talk import Talk
W,H=1200,800; n=int(sys.argv[1]) if len(sys.argv)>1 else 7; order=sys.argv[2] if len(sys.argv)>2 else 'both'; hand=len(sys.argv)>3 and sys.argv[3]=='hand'; drop=[int(v) for v in sys.argv[4].split(',')] if len(sys.argv)>4 else []
d='syn/hs_%d_%s'%(n,order); os.makedirs(d,exist_ok=True)
layers=synth.depth_scene(W,H,4); yy,xx=np.mgrid[0:H,0:W].astype(np.float32); M=(2.0**(-3.5+6*(1/(1+np.exp(-(xx-W*.55)/70)))))[...,None]
mid=(n-1)//2; idx={'both':[mid]+list(range(mid))+list(range(mid+1,n)),'far':list(range(n)),'near':list(range(n))[::-1]}[order]
rng=np.random.default_rng(5); shots=[]; k=0; views={}
for j,i in enumerate(idx):
    v=synth.depth_view(layers,i/(n-1),10.0)*M; views[i]=v
    for ev in (0,-2,2):
        k+=1
        if k in drop: continue
        a=v
        if hand: a=cv2.warpAffine(v,np.float32([[1,0,rng.normal()*2],[0,1,rng.normal()*2]]),(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
        p='%s/h%03d.dng'%(d,k); synth.write_dng(p,synth.sensor(a,2.0**ev,12000,3,np.random.default_rng(900+k)),synth.later(k),0.02*2.0**ev,bias=ev); shots.append(exif.read(p))
truth=synth.depth_view(layers,0,0)*M
g=hdrstack.positions(shots); print('positions',len(g[0]),[len(x) for x in g[0]],'plan',g[1])
t=time.time(); r=hdrstack.merge(shots,Talk(True)); dt=time.time()-t; print('order',r['order'],'still',r['still'],'short',r['short'],'middle %.2f'%r['middle'],'%.1f s'%dt)
zero=[s for s in shots if abs(np.log2(s.exposure/shots[0].exposure))<.1]; f0=focus.focus(zero,Talk(True)); one=hdr.merge(g[0][0],Talk(True)); 
S=lambda x: np.clip(np.log2((x+.004)/(truth+.004)),-3,3); E=lambda x: np.sqrt((S(x)[20:-20,20:-20]**2).mean())
sc=2.0**one['ev'][0]
print('error in stops: focus stack of the normal photos %.3f | HDR of one position %.3f | this %.3f'%(E(f0['image']),E(one['image']*sc),E(r['image'])))
F=finish.Finish(r['series'].size,r['series']); hdr.finish(r,F); 
T=dict(r,image=truth.astype(np.float32)); G=finish.Finish(r['series'].size,r['series']); hdr.finish(T,G)
P=lambda a: color.develop(np.clip(a,0,1).astype(np.float32),synth.CAM,'srgb',8)
print('finished picture against the finished truth: %.2f dB'%(10*np.log10(65025/np.mean((F.p8.astype(float)-G.p8)**2))))
cv2.imwrite('out/hs1.jpg',np.concatenate([np.concatenate([P(views[mid]),P(f0['image'])],1),np.concatenate([F.p8,G.p8],1)],0)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,92])
