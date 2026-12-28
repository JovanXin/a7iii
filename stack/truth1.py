import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth
from stackphotos import color
W,H=6000,4000; n=20
q=synth.depth_scene(W//2,H//2,4); up=lambda a: None if a is None else cv2.resize(np.float32(a),(W,H),interpolation=cv2.INTER_CUBIC) if not np.isscalar(a) else a
fine=synth.scene(W,H,6); fine=np.clip(fine/np.maximum(cv2.GaussianBlur(fine,(0,0),6),1e-3),.6,1.6)
L=[(np.clip(up(p)*fine,0,1),None if c is None else np.clip(up(c),0,1),up(z)) for p,c,z in q]
T=synth.depth_view(L,.5,0.); r=cv2.imread('syn/full/focus/stacked/DSC00001_focus.jpg')
small=cv2.cvtColor(cv2.resize(r,(1500,1000),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY).astype(np.float32); best=None
t8=color.develop(np.float32(T),synth.CAM,'srgb',8)[...,::-1]; tg=cv2.cvtColor(cv2.resize(t8,(1500,1000),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY).astype(np.float32)
for i in range(n):
    M=cv2.getRotationMatrix2D((750,500),0,1+.03*i/(n-1)); v=cv2.warpAffine(tg,M,(1500,1000),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP); e=float(np.abs(v-small)[60:-60,60:-60].mean())
    if best is None or e<best[0]: best=(e,i,1+.03*i/(n-1))
print('reference is photo',best[1]+1,'mean difference %.2f'%best[0]); M=cv2.getRotationMatrix2D((3000,2000),0,best[2]); t8=cv2.warpAffine(t8,M,(W,H),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP); cv2.imwrite('syn/full/truth.jpg',t8,[1,95])
f=lambda x: x.astype(np.float32)/255; d=(f(t8)-f(r))[100:-100,100:-100]; print('against the truth %.1f dB (8-bit JPEG)'%(-10*np.log10(np.mean(d**2))))
P=[]
for x,y in ((2100,1000),(3700,1900),(4500,1000)): P.append(np.concatenate([r[y:y+440,x:x+640],t8[y:y+440,x:x+640]],0))
cv2.imwrite('syn/v2.png',np.concatenate(P,1))
