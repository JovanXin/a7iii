# full-size made-up series: full.py burst|focus|stack|night|bracket N   -> syn/full/NAME/DSC*.dng (6000 x 4000, 48 MB each)
import sys,os,time; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth
W,H=6000,4000; kind,n=sys.argv[1],int(sys.argv[2]); d='syn/full/'+kind; os.makedirs(d,exist_ok=True); rng=np.random.default_rng(1); t0=time.time()
def noisy(img,ev,full,i):   # like synth.sensor, in strips (memory)
    out=np.empty((H,W),np.uint16)
    for y in range(0,H,500): out[y:y+500]=synth.sensor(img[y:y+500],2.0**ev,full,3,np.random.default_rng(1000*i+y))
    return out
def save(i,img,t,shutter,ev=0,full=30000,**kw):
    synth.write_dng('%s/DSC%05d.dng'%(d,i+1),noisy(img,ev,full,i),synth.later(int(t)),shutter*2.0**ev,bias=ev,**kw); print(kind,i+1,'%.0f s'%(time.time()-t0),flush=True)
def warp(a,dx,dy,rot=0.,s=1.):
    M=cv2.getRotationMatrix2D((W/2,H/2),rot,s); M[:,2]+=(dx,dy); return cv2.warpAffine(a,M,(W,H),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REFLECT_101)
if kind=='burst':                                      # hand-held, something crosses the picture
    s=synth.scene(W,H,3)*.8; tex=synth.scene(900,1400,9)*np.float32([1.5,.7,.4])
    for i in range(n):
        v=warp(s,*(rng.normal(size=2)*(12 if i else 0)),rng.normal()*.08*(i>0)); x=int(300+(W-1500)*i/(n-1)); y=int(1300-500*np.sin(np.pi*i/(n-1)))
        m=np.zeros((1400,900),np.uint8); cv2.ellipse(m,(450,700),(300,620),20*np.sin(i),0,360,255,-1,cv2.LINE_AA); m=m[...,None].astype(np.float32)/255
        v[y:y+1400,x:x+900]=v[y:y+1400,x:x+900]*(1-m)+tex*m; save(i,v,i*.2,1/500,iso=400)
if kind=='bracket':
    s=synth.scene(W,H,5); yy,xx=np.mgrid[0:H,0:W].astype(np.float32)/H; s=s*(0.12+5*np.clip((xx-.9)*8,0,1)*np.clip((1.4-xx)*8,0,1)*np.clip((.7-yy)*8,0,1))[...,None]
    for i in range(n):
        ev=(0,-2,2,-4,4,-1,1,-3,3)[i]; save(i,warp(s,*(rng.normal(size=2)*(12 if i else 0)),rng.normal()*.08*(i>0)),i,1/60,ev)
if kind in ('focus','stack'):
    q=synth.depth_scene(W//2,H//2,4); up=lambda a: None if a is None else cv2.resize(np.float32(a),(W,H),interpolation=cv2.INTER_CUBIC) if not np.isscalar(a) else a
    fine=synth.scene(W,H,6); fine=np.clip(fine/np.maximum(cv2.GaussianBlur(fine,(0,0),6),1e-3),.6,1.6)      # real detail at full size
    L=[(np.clip(up(p)*fine,0,1),None if c is None else np.clip(up(c),0,1),up(z)) for p,c,z in q]; m=n if kind=='focus' else n//3; order=range(m) if kind=='focus' else [(m-1)//2]+[i for i in range(m) if i!=(m-1)//2]
    k=0
    for i in order:
        v=warp(synth.depth_view(L,i/(m-1),20.),0,0,0,1+.03*i/(m-1))*(1 if kind=='focus' else .5)
        for ev in ((0,) if kind=='focus' else (0,-2,2)): save(k,v,3*k,1/20,ev); k+=1
if kind=='night':
    s=synth.Night(W,H,n,focal=35.,stars=900)
    for i in range(n):
        a=noisy(s.frame(i),0,4000,i).astype(int); a[s.hot[:,0],s.hot[:,1]]+=(s.hot_v*(synth.WHITE-synth.BLACK)).astype(int); synth.write_dng('%s/DSC%05d.dng'%(d,i+1),np.clip(a,0,15660).astype(np.uint16),synth.later(i*s.interval),30.,iso=1600,focal=35.); print(kind,i+1,'%.0f s'%(time.time()-t0),flush=True)
