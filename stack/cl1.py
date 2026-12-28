import sys,time,os,resource; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
import numpy as np, cv2
from stackphotos import exif, frames, align, merge, talk, color
T=talk.Talk(); shots=[exif.read('real/'+f+'.ARW') for f in sys.argv[2:]]; t=time.time()
r=merge.average(shots,T,ghosts=True); print('time %.1f'%(time.time()-t),'ref',shots[r['ref']].name,'used',r['used'],r['lost'],'still',r['still'],'mean kept %.2f'%r['kept'].mean(), 'peak MB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6)
s=r['series']; out=sys.argv[1]
cv2.imwrite('out/%s.jpg'%out,color.develop(r['image'],s.cam,'srgb',8)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,95])
cv2.imwrite('out/%s_one.jpg'%out,color.develop(s.load(r['ref']).rgb(),s.cam,'srgb',8)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,95])
cv2.imwrite('out/%s_kept.jpg'%out,cv2.resize((r['kept']/len(shots)*255).astype(np.uint8),(1500,1000)))
