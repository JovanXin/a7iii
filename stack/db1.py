import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, time
from stackphotos import exif, frames, color, double
from stackphotos.talk import Talk
w,h=1500,1000; full=float(sys.argv[1]) if len(sys.argv)>1 else 4000
ph=[]; yy,xx=np.mgrid[0:h,0:w].astype(np.float32)
a=synth.scene(w,h,41)*.8; moon=np.clip((60-np.hypot(xx-1050,yy-260))/1.5+.5,0,1)[...,None]*(.45+.35*synth.scene(w,h,5)); b=synth.scene(w,h,43)*np.clip(1.3-xx/w*1.5,0.01,1)[...,None]
ph=[a.astype(np.float32),np.minimum(moon+.004,1).astype(np.float32),b.astype(np.float32)]
os.makedirs('syn/db',exist_ok=True); shots=[]
for i,v in enumerate(ph):
    p='syn/db/d%02d.dng'%i; synth.write_dng(p,synth.sensor(v,1,full,3,np.random.default_rng(370+i)),synth.later(60*i),.01); shots.append(exif.read(p))
raw=[frames.Photo(s).ready().rgb() for s in shots]; S=np.stack(ph)
truth=dict(lighten=S.max(0),darken=S.min(0),add=np.minimum(S.sum(0),1),average=S.mean(0),screen=1-np.prod(1-S,0))
R=np.stack(raw); plain=dict(lighten=R.max(0),darken=R.min(0)); out=[]
for m in double.BLENDS:
    t=time.time(); r=double.double(shots,Talk(True),m); dt=time.time()-t; g=np.minimum(r['image'],1); dark=truth[m].mean(2)<np.quantile(truth[m].mean(2),.25)
    print('%-8s %.2f dB%s | dark quarter level %+.1f %% | burnt %.3f | %.1f s'%(m,synth.psnr(g,truth[m]),' (plain %.2f, dark %+.1f %%)'%(synth.psnr(plain[m],truth[m]),(plain[m][dark].mean()/truth[m][dark].mean()-1)*100) if m in plain else ' (one photo\'s noise %.2f)'%synth.psnr(R[0],S[0]),(g[dark].mean()/truth[m][dark].mean()-1)*100,r['burnt'],dt)); out.append(g)
P=lambda a: color.develop(np.clip(a,0,1).astype(np.float32),synth.CAM,'srgb',8)[::2,::2]
pics=[P(v) for v in ph]+[P(v) for v in out]+[P(truth['lighten'])]
cv2.imwrite('out/db1.jpg',np.concatenate([np.concatenate(pics[i:i+3],1) for i in (0,3,6)],0)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,92])
