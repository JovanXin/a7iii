# a full-size bracket (or series) derived from a copy of a real photo; private data, stays in this folder
import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, synth, rawpy
from stackphotos import exif
src,out,evs,base=sys.argv[1],sys.argv[2],[float(v) for v in sys.argv[3].split(',')],float(sys.argv[4])
o=exif.read('real/'+src)
with rawpy.imread('real/'+src) as r:
    raw=r.raw_image_visible[12:4012,12:6012].astype(np.float32)-512; xyz=np.asarray(r.rgb_xyz_matrix)[:3]; wb=np.array(r.camera_whitebalance[:3]); wb/=wb[1]
synth.XYZ_TO_CAM=xyz; synth.WB=wb; rng=np.random.default_rng(1); os.makedirs(out,exist_ok=True)
for i,ev in enumerate(evs):
    e=np.maximum(raw,0)*2.0**ev*base; e=e+rng.normal(size=e.shape).astype(np.float32)*2
    synth.write_dng(out+'/DSC%05d.dng'%(700+i),np.clip(np.round(e+512),0,15660).astype(np.uint16),synth.later(i),1/60*2.0**ev,orientation=o.orientation,bias=ev)
