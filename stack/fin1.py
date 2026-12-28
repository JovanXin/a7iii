import sys,time,os,resource; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
import numpy as np
from stackphotos import exif, frames, merge, talk, color, refine, finish
shots=[exif.read('real/'+f) for f in sys.argv[2:]]; st=refine.Store(); t=time.time(); T=talk.Talk(True)
r=merge.average(shots,T,ghosts=True,store=st); w,h=r['series'].size; f=finish.Finish((w,h),r['series'],deep=True)
refine.refine(r['image'],st,1,2,T,f.put); st.close(); print(r['used'],'photos',r['lost'],'still' if r['still'] else 'moving','%.1f s'%(time.time()-t))
print(f.save('out/fin',sys.argv[1],shots[0],'test'),'%.1f s'%(time.time()-t),'peak MB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6)
