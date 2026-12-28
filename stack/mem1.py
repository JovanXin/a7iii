import sys,time,resource,threading,os,ctypes
sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
import numpy as np
from stackphotos import exif, frames, align, merge, talk, color, refine
import subprocess
def peak(): return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6
class T(talk.Talk):
    def step(self,what,i,n): print('   %-32s %3d/%d  peak %.0f MB  %.1f s'%(what,i,n,peak(),time.time()-t0),flush=True)
t0=time.time(); print('base',peak())
shots=[exif.read('real/'+f+'.ARW') for f in ('DSC09375','DSC09376','DSC09377')]; st=refine.Store()
r=merge.average(shots,T(),ghosts=True,store=st); print('average done',peak(),'%.1f s'%(time.time()-t0))
out=np.empty((4000,6000,3),np.uint16)
def sink(y,p): out[y:y+len(p)]=color.develop(p,r['series'].cam,'srgb',16)
refine.refine(r['image'],st,1,2,None,sink); print('refined',peak(),'%.1f s'%(time.time()-t0)); st.close()
