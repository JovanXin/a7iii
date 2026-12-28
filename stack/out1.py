import sys,time,struct; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
import numpy as np, rawpy, cv2, os
from stackphotos import exif, color, output, demosaic
f=sys.argv[1]; s=exif.read('real/'+f+'.ARW')
r=rawpy.imread(s.path); v=r.raw_image_visible.astype(np.float32); wb=np.array(r.camera_whitebalance[:3]); wb=wb/wb[1]
m=(v-512)/(15360-512); m[0::2,0::2]*=wb[0]; m[1::2,1::2]*=wb[2]; m=np.minimum(m,1)
c=0.003; q=np.sign(m+c)*np.sqrt(np.abs(m+c)); o=demosaic.demosaic(q,np.array([[0,1],[1,2]])); rgb=(o*np.abs(o)-c)[12:4012,12:6012]
M=color.camera_matrix(r.rgb_xyz_matrix)
t=time.time(); a=color.develop(rgb,M,'p3',16); print('develop',time.time()-t); t=time.time(); b=color.develop(rgb,M,'srgb',8); print('develop',time.time()-t)
os.makedirs('out',exist_ok=True)
for e in('.tif','.jpg','_lin.tif'):
    if os.path.exists('out/t1'+e): os.unlink('out/t1'+e)
output.write_tiff('out/t1.tif',output.upright(a,s.orientation),color.profile('p3'),s,'test'); output.write_jpeg('out/t1.jpg',output.upright(b,s.orientation),color.profile('srgb'),s,'test')
lin=(rgb@M.T.astype(np.float32)); output.write_tiff('out/t1_lin.tif',output.upright(lin,s.orientation),color.profile('wide'),s,'test')
