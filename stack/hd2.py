# bracket made from a real raw: values scaled, noise added, clipped, written as DNG; private data, stays in this folder
import sys,time,os; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests')
import numpy as np, cv2, synth, rawpy
from stackphotos import exif, frames, color, talk, hdr, finish
src=sys.argv[1]; evs=[0,-2,2]
with rawpy.imread('real/'+src) as r:
    raw=r.raw_image_visible[12:4012,12:6012].astype(np.float32)-512; xyz=np.asarray(r.rgb_xyz_matrix)[:3]; wb=np.array(r.camera_whitebalance[:3]); wb/=wb[1]
base=float(sys.argv[2]) if len(sys.argv)>2 else 1.0
synth.XYZ_TO_CAM=xyz; synth.WB=wb; rng=np.random.default_rng(1)
for i,ev in enumerate(evs):
    k=2.0**ev*base; e=np.maximum(raw,0)*k; e=e+rng.normal(size=e.shape).astype(np.float32)*np.sqrt(np.maximum(e,0)*0.16*0+4)   # the photo's own noise scales along; add read noise
    synth.write_dng('out/priv_b%d.dng'%i,np.clip(np.round(e+512),0,15360+300).astype(np.uint16),synth.later(i),1/60*2.0**ev,bias=ev)
shots=[exif.read('out/priv_b%d.dng'%i) for i in range(3)]; t=time.time(); r=hdr.merge(shots,talk.Talk(True)); print('merge %.1fs'%(time.time()-t),'ref',r['ref'],np.round(r['ev'],3),'still',r['still']); t=time.time()
F=finish.Finish(r['series'].size,r['series'],deep=False); hdr.finish(r,F); print('finish %.1fs'%(time.time()-t)); cam=r['series'].cam
one=[frames.Photo(s).ready().rgb() for s in shots]
S=lambda a: cv2.resize(color.develop(a,cam,'srgb',8),(1500,1000),interpolation=cv2.INTER_AREA)
cv2.imwrite('out/hd2.jpg',np.concatenate([np.concatenate([S(one[1]),S(one[0])],1),np.concatenate([S(one[2]),cv2.resize(F.p8,(1500,1000),interpolation=cv2.INTER_AREA)],1)],0)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,92])
cv2.imwrite('out/hd2_full.jpg',np.ascontiguousarray(F.p8)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,95])
import resource; print('peak MB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6)
