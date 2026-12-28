import sys,time; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
import numpy as np, cv2
from stackphotos import exif, frames, align
A=lambda f: frames.Photo(exif.read('real/'+f+'.ARW')).ready()
names=sys.argv[1:]; ref=A(names[0]); t=time.time(); va=align.View(ref); print('view %.2f'%(time.time()-t),[l.shape for l in va.levels])
for f in names[1:]:
    b=A(f); t=time.time(); vb=align.View(b); t1=time.time()
    for model,bend in (('free',0),('free',14)):
        t1=time.time(); m=align.align(va,vb,model,bend); print(f,model,bend,'time %.2f'%(time.time()-t1),'ok',m.ok,'share %.2f'%m.share,'err %.3f px'%m.error,'score %.3f'%m.score,'shift %.1f'%m.shift(), 'bend max %.2f'%(np.abs(m.bend).max() if m.bend is not None else 0)); print(np.round(m.H,5).tolist())
