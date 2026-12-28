import sys,time,os,glob; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests')
import numpy as np, cv2, synth
from stackphotos import exif, frames, color, talk, trails
n=int(sys.argv[1]); full=float(sys.argv[2]); gap=float(sys.argv[3]); comet=None if len(sys.argv)<5 or sys.argv[4]=='-' else int(sys.argv[4])
w,h=1500,1000; S=synth.Night(w,h,n,30.0,30.0+gap,pole=eval(os.environ.get('POLE','(.35,-.15)')))
KEY=repr((n,full,gap,os.environ.get('POLE'))); same=os.path.exists('syn/n.key') and open('syn/n.key').read()==KEY and len(glob.glob('syn/n*.dng'))==n
if not same:
  for f in glob.glob('syn/n*.dng'): os.unlink(f)
  for i in range(n): synth.write_dng('syn/n%03d.dng'%i,S.raw(i,full),synth.later(i*S.interval),30.0,iso=int(6e6/full),focal=85)
open('syn/n.key','w').write(KEY)
shots=[exif.read('syn/n%03d.dng'%i) for i in range(n)]
for k,v in [a.split('=') for a in sys.argv[5:]]: setattr(trails,k,eval(v))
t=time.time(); r=trails.trails(shots,talk.Talk(True),comet=comet); dt=time.time()-t; img=r['image']
d=r['drift']; print('time %.1fs'%dt,'speed',d and round(d['speed'],2),'error',d and round(d['error'],3),'stars',d and d['stars'],'gap',r['gap'],'filled',r['filled'],'hot',r['hot'],'broad %.3f'%r['broad'],'interval',r['interval'])
plain=np.max([frames.Photo(s).ready(hot=False).rgb() for s in shots],0)
fr=[S.frame(i) for i in range(n)]; ideal=np.max(fr,0); truth=np.load('syn/n_truth.npy') if same and os.path.exists('syn/n_truth.npy') else S.truth(8); np.save('syn/n_truth.npy',truth)
P=synth.psnr
sky=(S.ground[...,0]==0); lit=(truth-S.sky*(1+S.drift/2)).max(2)>.002; dark=sky&~cv2.dilate(lit.astype(np.uint8),np.ones((5,5))).astype(bool)
ex=np.abs(ideal-np.max([S.frame(i,False) for i in range(n)],0)).max(2)>1e-4; ok=~cv2.dilate(ex.astype(np.uint8),np.ones((9,9))).astype(bool)   # leave out car and plane: truth has none
e=lambda a: -10*np.log10(np.mean((color.encode(np.clip(a,0,1))-color.encode(np.clip(truth,0,1)))[ok]**2))
print('against the perfect picture: plain lighten %.2f dB | this tool %.2f dB | lighten of noise-free photos %.2f dB'%(e(plain),e(img),e(ideal)))
for nm,a in (('plain',plain),('tool',img)): print('  %-6s empty sky: level %+.1f %% noise %.5f | ground noise %.5f'%(nm,100*(a[dark].mean()/truth[dark].mean()-1),(a-truth)[dark].std(),(a-truth)[(S.ground[...,0]==1)&ok].std()))
# evenness along the trails of the brighter stars
def even(a):
    out=[]
    for j in np.argsort(-S.flux)[:120]:
        ts=np.linspace(S.shutter,(n-1)*S.interval,400); p=np.array([S.at(t)[j] for t in ts]); k=(p[:,0]>5)&(p[:,0]<w-5)&(p[:,1]>5)&(p[:,1]<h-5)
        if k.sum()<200: continue
        q=p[k]; g=cv2.remap((a-truth*0-(S.sky*(1+S.drift/2)).astype(np.float32)).astype(np.float32)[...,1],q[None,:,0].astype(np.float32),q[None,:,1].astype(np.float32),cv2.INTER_LINEAR)[0]
        l=cv2.remap(S.ground[...,0],q[None,:,0].astype(np.float32),q[None,:,1].astype(np.float32),cv2.INTER_LINEAR)[0]
        if l.max()>0 or np.median(g)<.01: continue
        out.append(np.quantile(g,.05)/np.median(g))
    return np.median(out),len(out)
for nm,a in (('plain',plain),('noise-free',ideal),('tool',img),('perfect',truth)): print('  darkest places along the trails (%s): %.2f of the usual brightness (%d trails)'%((nm,)+even(a)))
C=lambda a: color.develop(np.clip(a*2.5,0,1).astype(np.float32),synth.CAM,'srgb',8)[...,::-1]
cv2.imwrite('out/tr_plain.png',C(plain)); cv2.imwrite('out/tr_tool.png',C(img)); cv2.imwrite('out/tr_truth.png',C(truth))
z=lambda a,x,y,s=220,k=3: cv2.resize(C(a)[y:y+s*2//3,x:x+s],None,fx=k,fy=k,interpolation=cv2.INTER_NEAREST)
cv2.imwrite('out/v8.jpg',np.concatenate([np.concatenate([z(a,x,y) for a in (truth,plain,img)],1) for x,y in ((250,150),(900,400),(150,860))],0),[cv2.IMWRITE_JPEG_QUALITY,93])
