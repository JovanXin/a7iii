import sys,time,os; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests')
import numpy as np, cv2, synth
from stackphotos import exif, frames, color, output
t=time.time(); im=synth.scene(1500,1000,3); print('scene %.2f'%(time.time()-t), im.min(),im.max(),im.mean((0,1)))
raw=synth.sensor(im,1.0,60000,3,np.random.default_rng(0)); os.makedirs('syn',exist_ok=True); synth.write_dng('syn/a.dng',raw,synth.T0,1/250,iso=100)
s=exif.read('syn/a.dng'); print({k:v for k,v in s.__dict__.items() if k!='tags'})
p=frames.Photo(s); print(p.size,p.wb,p.noise,'hot',p.hot); print('mosaic err',np.abs(p.mosaic-synth.mosaic(im)).mean()); g=p.rgb(); print('psnr',synth.psnr(g,im)); print(np.abs(p.cam-synth.CAM).max())
b=color.develop(im,synth.CAM,'srgb',8); cv2.imwrite('out/syn.jpg',b[...,::-1])
synth.write_jpg('syn/a.jpg',b,synth.T0,1/250); q=frames.Photo(exif.read('syn/a.jpg')).ready(); print('jpg',q.size,q.noise)
