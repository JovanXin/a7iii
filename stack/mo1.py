# motion: made-up series with a known right answer.  $PY mo1.py N still|hand jpg|raw fast|slow [seed]
import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, time
from stackphotos import exif, color, motion, frames
from stackphotos.talk import Talk
n=int(sys.argv[1]); hand=sys.argv[2]=='hand'; jpg=sys.argv[3]=='jpg'; slow=sys.argv[4]=='slow'; seed=int(sys.argv[5]) if len(sys.argv)>5 else 1
W,H=1500,1000; rng=np.random.default_rng(seed)
scene=synth.scene(W,H,30+seed)*.8
tex=synth.scene(W,H,60+seed)
def figure(cx,cy,a,sz):
    """cover and picture of a figure: body, legs, head, with texture; and its soft shadow"""
    m=np.zeros((H,W),np.uint8); q=lambda pts: np.int32(np.array(pts)*16)
    c,s=np.cos(a),np.sin(a); R=lambda x,y:(cx+(x*c-y*s)*sz,cy+(x*s+y*c)*sz)
    cv2.fillPoly(m,[q([R(-.22,-.5),R(.22,-.5),R(.16,.1),R(-.16,.1)])],255,cv2.LINE_AA,4)
    for x in (-.1,.1): cv2.line(m,*[tuple(int(v*16) for v in R(*p)) for p in ((x,.1),(x*2.6,.8))],255,max(2,int(.09*sz)),cv2.LINE_AA,4)
    cv2.line(m,*[tuple(int(v*16) for v in R(*p)) for p in ((-.2,-.42),(-.62,-.2))],255,max(2,int(.07*sz)),cv2.LINE_AA,4)
    cv2.line(m,*[tuple(int(v*16) for v in R(*p)) for p in ((.2,-.42),(.6,-.62))],255,max(2,int(.07*sz)),cv2.LINE_AA,4)
    cv2.circle(m,tuple(int(v*16) for v in R(0,-.72)),int(.17*sz*16),255,-1,cv2.LINE_AA,4)
    pic=np.roll(tex,(int(cy)-500,int(cx)-700),(0,1))*np.array([1.5,.7,.5],np.float32)
    pic[int(max(cy-.9*sz,0)):int(max(cy-.55*sz,0))]=(.45,.33,.25)
    sh=np.zeros((H,W),np.float32); cv2.ellipse(sh,(int(cx+.2*sz),int(cy+.86*sz)),(int(.6*sz),int(.12*sz)),0,0,360,.55,-1,cv2.LINE_AA); sh=cv2.GaussianBlur(sh,(0,0),.05*sz)
    return m.astype(np.float32)[...,None]/255,np.clip(pic,.004,.9),1-sh[...,None]
def put(img,f): m,p,sh=f; return img*sh*(1-m)+p*m
sz=150; step=(1100 if not slow else 420)/(n-1)
pos=[(200+step*i, 520+ -260*np.sin(np.pi*i/(n-1)), .5*np.sin(i)) for i in range(n)]
figs=[figure(x,y,a,sz) for x,y,a in pos]
d='syn/mo_%d%s%s%s%d'%(n,sys.argv[2],sys.argv[3],sys.argv[4],seed); os.makedirs(d,exist_ok=True); shots=[]; clean=[]; Hs=[]
big=None
for i in range(n):
    v=put(scene,figs[i])
    car=int(-200+2600*i/n); cv2.rectangle(v,(car,90),(car+130,150),(.3,.3,.5),-1)          # something else that moves, fast
    lx,ly=1300,800; v[ly-40:ly+40,lx-40:lx+40]=np.roll(scene[ly-40:ly+40,lx-40:lx+40],rng.integers(-3,4,2),(0,1))   # leaves that tremble
    clean.append(v)
    if hand:
        t=rng.normal(size=2)*4; r=rng.normal()*.002; M=np.array([[np.cos(r),-np.sin(r),t[0]],[np.sin(r),np.cos(r),t[1]],[0,0,1]]); 
        if i==n//2: M=np.eye(3)
        v=cv2.warpPerspective(v,M,(W,H),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REFLECT)
    k=1+.04*rng.normal()                                                     # the light wavers
    p='%s/M%03d.%s'%(d,i,'JPG' if jpg else 'dng')
    if jpg: synth.write_jpg(p,color.develop((v*k).astype(np.float32),synth.CAM,'srgb',8),synth.later(i/5),1/500)
    else: synth.write_dng(p,synth.sensor(v,k,9000,3,np.random.default_rng(i)),synth.later(i/5),1/500,iso=800)
    shots.append(exif.read(p))
t=time.time(); r=motion.motion(shots,Talk(True),count=None); dt=time.time()-t
ids=[shots.index(v) for v in r['shown']]; print('shown',ids,'base',shots.index(r['base']),'overlap',r['overlap'],'%.1f s'%dt)
truth=clean[n//2].copy()
for i in ids: 
    if i!=n//2: truth=put(truth,figs[i])
if n//2 in ids: truth=put(truth,figs[n//2]) if False else truth
img=r['image']
if jpg: ref=color.untone(color.decode(color.develop(truth.astype(np.float32),synth.CAM,'srgb',8)/255.).astype(np.float32)); 
else: ref=truth
one=frames.Photo(shots[n//2]).ready(None,True,1.0,True).rgb()
g=float(np.median(one[...,1])/np.median(ref[...,1])); ref=ref*g
near=np.zeros((H,W),bool)
for i in ids: near|=(cv2.dilate((figs[i][0][...,0]>.02).astype(np.uint8),np.ones((41,41)))>0)|(figs[i][2][...,0]<.97)
f=lambda x: color.encode(np.clip(x,0,1)); P=lambda a,m: float(-10*np.log10(np.mean((f(a)-f(ref))[m]**2)))
light=None; mean=None
for s_ in shots:
    v=frames.Photo(s_).ready(None,True,1.0,True).rgb(); dark=v if light is None else np.minimum(dark,v); light=v if light is None else np.maximum(light,v)
inner=np.zeros((H,W),bool); inner[20:-20,20:-20]=True
print('near the figures: %.1f dB; rest of the picture %.1f dB (noise of one photo: %.1f); lighten blend %.1f, darken blend %.1f'%(P(img,near&inner),P(img,~near&inner),P(one,inner&~near),P(light,near&inner),P(dark,near&inner)))
o=np.hstack([img,ref]); cv2.imwrite('syn/mo.png',np.uint8(f(o)*255)[...,::-1]); e=np.abs(f(img)-f(ref)).max(2); cv2.imwrite('syn/mo_err.png',np.uint8(np.clip(e*4,0,1)*255))
