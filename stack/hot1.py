# how visible are hot pixels in finished star trails?   hot1.py N
import sys,os,time; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, glob
from stackphotos import color, exif, trails; from stackphotos.talk import Talk
n=int(sys.argv[1]); s=synth.Night(1536,1024,n if n==200 else 200,focal=35.,stars=300)
files=sorted(glob.glob('syn/nights/DSC*.ARW'))[:n]; shots=[exif.read(p) for p in files]
t='syn/nights/truth%d.npy'%n
if not os.path.exists(t):
    q=synth.Night(1536,1024,200,focal=35.,stars=300); q.n=n; tr=q.truth(4)
    if n!=200:                                            # sky brightens over the whole series
        pass
    np.save(t,tr.astype(np.float32))
truth=np.load(t); f=lambda a: color.encode(np.clip(a,0,1))
r=trails.trails(shots,Talk(True)); d=np.abs(f(r['image'])-f(truth)).max(2); d[int(.60*1024):]=0
plane=np.zeros(d.shape,bool)
line=(f(truth).max(2)-cv2.medianBlur(f(truth).max(2).astype(np.float32),5))>.06          # thin bright lines in the truth
h=s.hot; ok=(h[:,0]>4)&(h[:,0]<.60*1024); h=h[ok]; v=s.hot_v[ok]
near=lambda y,x: d[y-1:y+2,x-1:x+2].max()
on=np.array([line[y-1:y+2,x-1:x+2].any() for y,x in h]); a=np.array([near(y,x) for y,x in h])
ys,xs=np.nonzero(line); k=np.random.default_rng(1).choice(len(ys),3000); sel=(ys[k]>4)&(ys[k]<600)&(xs[k]>4)&(xs[k]<1530); c=np.array([near(y,x) for y,x in zip(ys[k][sel],xs[k][sel])])
P=lambda q: 'median %.3f, 90%% %.3f, worst %.3f'%tuple(np.percentile(q,[50,90,100])) if len(q) else '-'
print(n,'photos; hot pixels in the sky:',len(h),'of them on a trail:',int(on.sum())); print('  on a trail :',P(a[on]),' over 0.15:',int((a[on]>.15).sum())); print('  beside     :',P(a[~on])); print('  trails without hot pixels:',P(c),' over 0.15: %.1f %%'%(100*(c>.15).mean()))
