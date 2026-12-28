import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, synth, rawpy
from stackphotos import exif, frames
for W,H in ((1216,800),(6048,4024)):
    s=synth.scene(W,H,5); raw=synth.sensor(s,1.,30000.,3,np.random.default_rng(1))
    for c in (False,True):
        p='syn/test_%s_%d.ARW'%('cmp' if c else 'raw',W); synth.write_arw(p,raw,synth.later(0),1/100,c); want=synth.squeeze(raw)[1] if c else raw
        with rawpy.imread(p) as r:
            a=r.raw_image; v=r.raw_image_visible; z=r.sizes
            print(W,'compressed' if c else 'plain','file %.1f MB'%(os.path.getsize(p)/1e6),a.shape,v.shape,'crop',(z.crop_left_margin,z.crop_top_margin,z.crop_width,z.crop_height) if hasattr(z,'crop_width') else None,'black',r.black_level_per_channel,'white',r.white_level,r.camera_white_level_per_channel,'wb',r.camera_whitebalance,'max',a.max())
            d=a[:H,:W].astype(int)-want.astype(int); print('   decoded as written: %.4f %% differ, largest %d'%(100*np.mean(d!=0),np.abs(d).max()),'  squeezing itself: largest error',np.abs(want.astype(int)-raw).max())
        shot=exif.read(p); ph=frames.Photo(shot).ready(); print('   tool:',ph.rgb().shape,'black',ph._black,'white',ph._white,'wb',np.round(ph.wb/ph.wb[1],3))
