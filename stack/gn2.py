import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, time
from stackphotos import exif, frames, color, gnd
from stackphotos.finish import Finish
from stackphotos.talk import Talk
w,h=1500,1000; evs=[float(v) for v in sys.argv[1].split(',')] if len(sys.argv)>1 else [0,-2,2]; S=float(sys.argv[2]) if len(sys.argv)>2 else 3; edge=sys.argv[3] if len(sys.argv)>3 else 'medium'
line,ang=.42,3.0
d=gnd.distance((w,h),1,'top',line,ang); yy,xx=np.mgrid[0:h,0:w].astype(np.float32); t=d[0]*xx+d[1]*yy+d[2]
ridge=.012*np.sin(xx/70)+.008*np.sin(xx/23); sky=np.clip((t+ridge)/.002+.5,0,1)[...,None]
land=synth.scene(w,h,31)*.55; clouds=cv2.GaussianBlur(synth.scene(w,h,77),(0,0),14)
air=(np.array([.55,.75,1.05],np.float32)*(.5+.5*np.clip(t,0,1)[...,None])+clouds*.6)*2.2
S0=(land*(1-sky)+air*sky).astype(np.float32)                                    # 1 = clipping at the normal exposure
shots=[]; os.makedirs('syn/gn',exist_ok=True)
for i,e in enumerate(evs):
    p='syn/gn/g%02d.dng'%i; synth.write_dng(p,synth.sensor(S0,2.0**e,9000,3,np.random.default_rng(270+i)),synth.later(i),0.01*2.0**e); shots.append(exif.read(p))
tm=time.time(); r=gnd.merge(shots,Talk(True)); g=gnd.settle(r,S if S>0 else None); print('found',g,gnd.words(*g[:3]),'| truth top %.2f angle %.1f'%(line,ang),'%.1f s'%(time.time()-tm))
class Keep:
    def __init__(s): s.a=np.empty((h,w,3),np.float32)
    def put(s,y,rows,**k): s.a[y:y+len(rows)]=rows
out=Keep(); gnd.finish(r,out,'top',line,ang,g[3],edge); got=np.minimum(out.a,1)
T=np.clip(t/gnd.EDGE[edge]+.5,0,1); T=T*T*(3-2*T); base=np.sort(2.0**np.array(evs))[len(evs)//2]; truth=np.minimum(S0*base*2.0**(-g[3]*T[...,None]),1)
look=lambda a: color.encode(color.tone(np.clip(a,0,1)))
ph=[frames.Photo(s).ready().rgb() for s in shots]; o=int(np.argsort(evs)[len(evs)//2]); dk=int(np.argmin(evs))
one=look(np.minimum(ph[o]*2.0**(-g[3]*T[...,None]),1)); two=look(ph[o])*(1-T[...,None])+look(ph[dk])*T[...,None]*1.0
E=lambda a: 10*np.log10(1/np.mean((a-look(truth))**2))
print('one photo darkened %.2f dB | two finished pictures blended %.2f | this %.2f dB'%(E(one),E(two),E(look(got))))
# the change along the line: how far is the gain from the filter's own curve, in stops, in each band across it
ok=(S0.max(2)<1.8*2**0)&(S0.min(2)>.02); lum=lambda a: a.mean(2)
bands=np.linspace(-.3,.3,13); 
dev=[np.median(np.log2(np.maximum(lum(got),1e-6)/np.maximum(lum(truth),1e-6))[ok&(t>a)&(t<=b)]) for a,b in zip(bands[:-1],bands[1:])]
print('deviation from the ideal filter, in stops, across the line:',' '.join('%+.3f'%v for v in dev))
P=lambda a: color.develop(np.clip(a,0,1).astype(np.float32),synth.CAM,'srgb',8)
cv2.imwrite('out/gn2.jpg',np.concatenate([np.concatenate([P(ph[o]),(np.clip(two,0,1)*255).astype(np.uint8)],1),np.concatenate([P(got),P(truth)],1)],0)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,92])
