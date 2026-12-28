import sys,time; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
import numpy as np, cv2
from stackphotos import exif, frames
rng=np.random.default_rng(0)
# calibration on pure noise: gradient + var = a*x+b
x=np.tile(np.linspace(0,0.6,3008,dtype=np.float32),(2008,1)); a,b=1e-3,4e-6
n=x+rng.normal(size=x.shape).astype(np.float32)*np.sqrt(a*x+b); print('synthetic noise true',(a,b),'found',frames.noise_of(n.astype(np.float32)))
k=np.array([1,-2,1],np.float32)/np.sqrt(6); r=cv2.sepFilter2D(rng.normal(size=(2008,3008)).astype(np.float32),cv2.CV_32F,k,k); v=cv2.resize(r*r,(376,251),interpolation=cv2.INTER_AREA).ravel(); print('q10/mean',np.quantile(v,.1)/v.mean())
for f in sys.argv[1:]:
    t=time.time(); p=frames.Photo(exif.read(f)).ready(); t1=time.time(); print(f,'load %.2f'%(t1-t),'size',p.size,'noise',p.noise,'hot',p.hot,'soft',p.soft)
    t=time.time(); g=p.rgb(); print('  rgb %.2f'%(time.time()-t),g.shape,'min',g.min(),'max',g.max()); t=time.time(); s=p.small(); print('  small %.2f'%(time.time()-t)); t=time.time(); l=p.luma(); print('  luma %.2f'%(time.time()-t))
