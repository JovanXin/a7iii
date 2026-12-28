import sys,time,os; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
import numpy as np, cv2
from stackphotos import exif, frames, merge, talk, color, refine
names=sys.argv[2:]; shots=[exif.read('real/'+f+'.ARW') for f in names]; st=refine.Store(); T=talk.Talk(True)
r=merge.average(shots,T,ghosts=True,store=st); cam=r['series'].cam; ref=r['ref']; tag=sys.argv[1]
W=lambda n,a: cv2.imwrite('out/%s_%s.jpg'%(tag,n),color.develop(a,cam,'srgb',8)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,95])
W('avg',r['image']); W('one',r['series'].load(ref).rgb()); out=np.empty_like(r['image']); refine.refine(r['image'],st,1,2,T,lambda y,p: out.__setitem__(slice(y,y+len(p)),p)); W('fin',out); st.close()
cv2.imwrite('out/%s_kept.png'%tag,np.uint8(255*np.clip(r['kept']/len(shots),0,1)))
# find the busiest tiles
g=cv2.cvtColor(cv2.imread('out/%s_one.jpg'%tag),cv2.COLOR_BGR2GRAY).astype(np.float32); e=cv2.resize(cv2.absdiff(g,cv2.GaussianBlur(g,(0,0),2)),(15,10),interpolation=cv2.INTER_AREA); idx=np.argsort(-e.ravel())[:12]; print('busy tiles (x,y):',[(int(i%15*400),int(i//15*400)) for i in idx]); print('share fully kept %.2f'%(r['kept']/len(shots)).mean())
