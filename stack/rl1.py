import sys,os,glob,time; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev'))
import numpy as np, cv2
from stackphotos import exif, frames, gnd, color
from stackphotos.talk import Talk
for p in sorted(glob.glob('real/*.ARW')):
    s=exif.read(p); q=frames.Photo(s).ready(); a=q.small(); r=dict(series=q,image=a,base=1.0,turn=s.orientation)
    l=gnd.small_light(r); print(s.name,'turn',s.orientation,'1/%d ISO %d'%(round(1/s.shutter),s.iso),'clipped %.3f'%(a.max(2)>.98).mean(),'line: side %s at %.2f angle %.0f, %.1f stops, quality %.2f'%gnd.find_line(l))
