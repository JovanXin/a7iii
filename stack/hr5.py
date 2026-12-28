import sys,time,os,resource; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
import numpy as np, cv2
from stackphotos import exif, frames, align, merge, talk, color, refine
T=talk.Talk(); shots=[exif.read('real/'+f+'.ARW') for f in ('DSC09375','DSC09376','DSC09377')]; st=refine.Store(); t=time.time()
r=merge.average(shots,T,ghosts=True,store=st); print('average %.1f s'%(time.time()-t))
for scale,rounds in ((1,2),(2,1)):
    t=time.time(); H,W=int(4000*scale),int(6000*scale); out=np.empty((H,W,3),np.uint16)
    def sink(y,p): out[y:y+len(p)]=color.develop(p,r['series'].cam,'srgb',16)
    refine.refine(r['image'],st,scale,rounds,T,sink); print('scale',scale,'rounds',rounds,'%.1f s'%(time.time()-t),'peak MB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6)
    cv2.imwrite('out/r%d.jpg'%scale,(out>>8).astype(np.uint8)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,95])
st.close()
