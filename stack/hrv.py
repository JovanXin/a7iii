import sys; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
import numpy as np, cv2
from stackphotos import color
sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests'); import synth
a=[np.load('out/hr_%s.npy'%n).astype(np.float32) for n in ('one','out','t2')]
a=[color.develop(v,synth.CAM,'srgb',8)[...,::-1] for v in a]
rows=[]
for p in sys.argv[1].split('/'):
    x,y,s,z=[int(v) for v in p.split(',')]; r=[]
    for v in a: r+=[cv2.resize(v[y:y+s*3//4,x:x+s],None,fx=z,fy=z,interpolation=cv2.INTER_NEAREST),np.full((s*3//4*z,6,3),255,np.uint8)]
    rows+=[np.concatenate(r[:-1],1)]
w=min(r.shape[1] for r in rows); cv2.imwrite('out/v3.jpg',np.concatenate([r[:,:w] for r in rows],0),[cv2.IMWRITE_JPEG_QUALITY,95])
