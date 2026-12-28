import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, time
from stackphotos import exif, frames, color, light, trails
from stackphotos.talk import Talk
w,h=1500,1000; n=int(sys.argv[1]) if len(sys.argv)>1 else 8; full=float(sys.argv[2]) if len(sys.argv)>2 else 3000
ph=synth.painted(w,h,n); truth=np.max(ph,0); shots=[]
os.makedirs('syn/li',exist_ok=True)
for i,v in enumerate(ph):
    p='syn/li/l%02d.dng'%i; synth.write_dng(p,synth.sensor(v,1,full,3,np.random.default_rng(70+i)),synth.later(20*i),10,iso=1600); shots.append(exif.read(p))
t=time.time(); r=light.light(shots,Talk(True)); dt=time.time()-t
plain=np.max([frames.Photo(s).ready().rgb() for s in shots],0); old=trails.trails(shots,Talk(True),fill=False,lift=(1.06,1.25))['image']
P=lambda a: synth.psnr(a,truth); dark=(truth.mean(2)<np.quantile(truth.mean(2),.25))
f=lambda x: color.encode(np.clip(x,0,1)); bias=lambda a: (a[dark].mean()/truth[dark].mean()-1)*100; rms=lambda a: np.sqrt(((f(a)-f(truth))[dark]**2).mean())
print('lighten %.2f | trails way %.2f | new %.2f dB; dark quarter: level %+.1f %% / %+.1f %% / %+.1f %%, noise %.4f / %.4f / %.4f; lit %.2f moved %.2f time %.1f'%(P(plain),P(old),P(r['image']),bias(plain),bias(old),bias(r['image']),rms(plain),rms(old),rms(r['image']),r['lit'],r['moved'],dt))
S=lambda a: color.develop(np.clip(a,0,1).astype(np.float32),synth.CAM,'srgb',8)
cv2.imwrite('out/li1.jpg',np.concatenate([np.concatenate([S(ph[0]*4),S(plain)],1),np.concatenate([S(r['image']),S(truth)],1)],0)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,93])
z=lambda a: cv2.resize(S(a)[380:640,500:890],None,fx=2.5,fy=2.5,interpolation=cv2.INTER_NEAREST)
cv2.imwrite('out/li1z.jpg',np.concatenate([np.concatenate([z(plain),z(old)],1),np.concatenate([z(r['image']),z(truth)],1)],0)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,93])
