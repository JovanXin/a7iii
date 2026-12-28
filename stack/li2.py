import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, time
from stackphotos import exif, frames, color, light, trails
from stackphotos.talk import Talk
# the everyday case: a dark place that stays the same, thin lamps in some photos, one torch spot
w,h=1500,1000; n=int(sys.argv[1]) if len(sys.argv)>1 else 12; full=float(sys.argv[2]) if len(sys.argv)>2 else 3000
base=synth.scene(w,h,21)*0.04; ph=[]; yy,xx=np.mgrid[0:h,0:w].astype(np.float32); rng=np.random.default_rng(3)
for i in range(n):
    v=base.copy()
    if i==4: v=v+synth.scene(w,h,21)*(.5*np.exp(-((xx-1100)**2+(yy-300)**2)/(2*90**2)))[...,None]
    if i%2:
        line=np.zeros((h,w),np.uint8); t=np.linspace(0,1,150); a=rng.uniform(0,6); r=rng.uniform(80,260); cx,cy=rng.uniform(.25,.75)*w,rng.uniform(.3,.7)*h
        p=np.stack([cx+r*np.cos(a+4*t),cy+r*np.sin(a+4*t)*.7],1); cv2.polylines(line,[np.int32(p*16)],False,255,2+i%3,cv2.LINE_AA,4)
        l=cv2.GaussianBlur(line.astype(np.float32)/255,(0,0),.8)[...,None]; c=np.array([(.9,.4,.1),(.15,.5,.95),(.3,.9,.3)][i//2%3],np.float32)
        glow=cv2.GaussianBlur(l,(0,0),12)[...,None]*.15
        v=v+l*c*(1.0 if i%4==1 else .12)+glow*c*(1.0 if i%4==1 else .12)
    ph.append(np.minimum(v,1).astype(np.float32))
truth=np.max(ph,0); shots=[]; os.makedirs('syn/li',exist_ok=True)
for i,v in enumerate(ph):
    p='syn/li/m%02d.dng'%i; synth.write_dng(p,synth.sensor(v,1,full,3,np.random.default_rng(170+i)),synth.later(20*i),10,iso=1600); shots.append(exif.read(p))
t=time.time(); r=light.light(shots,Talk(True)); dt=time.time()-t
plain=np.max([frames.Photo(s).ready().rgb() for s in shots],0); old=trails.trails(shots,Talk(True),fill=False,lift=(1.06,1.25))['image']
P=lambda a: synth.psnr(a,truth); f=lambda x: color.encode(np.clip(x,0,1)); same=(np.max(ph,0)-np.min(ph,0)).max(2)<1e-5; lit=~same
rms=lambda a,m: np.sqrt(((f(a)-f(truth))[m]**2).mean()); bias=lambda a,m: (a[m].mean()/truth[m].mean()-1)*100
for name,a in (('lighten',plain),('trails way',old),('new',r['image'])): print('%-11s %.2f dB | never lit: level %+.1f %%, noise %.4f | lit: level %+.1f %%, error %.4f'%(name,P(a),bias(a,same),rms(a,same),bias(a,lit),rms(a,lit)))
print('lit %.2f time %.1f'%(r['lit'],dt))
S=lambda a: color.develop(np.clip(a*2,0,1).astype(np.float32),synth.CAM,'srgb',8)
cv2.imwrite('out/li2.jpg',np.concatenate([np.concatenate([S(plain),S(old)],1),np.concatenate([S(r['image']),S(truth)],1)],0)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,93])
y0,x0=[int(v) for v in np.argwhere((np.max(ph,0).max(2)>.5))[len(np.argwhere((np.max(ph,0).max(2)>.5)))//2]]; y0=min(max(y0-130,0),h-260); x0=min(max(x0-195,0),w-390)
z=lambda a: cv2.resize(S(a)[y0:y0+260,x0:x0+390],None,fx=2.5,fy=2.5,interpolation=cv2.INTER_NEAREST)
cv2.imwrite('out/li2z.jpg',np.concatenate([np.concatenate([z(plain),z(old)],1),np.concatenate([z(r['image']),z(truth)],1)],0)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,93])
