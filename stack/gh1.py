import sys,time,os,glob; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests')
import numpy as np, cv2, synth
from stackphotos import exif, frames, color, align, merge, talk, refine
# reference + one other frame, realistic lens; measure trust on static ground and on moving objects of several contrasts
O=4; w,h=1200,800; rng=np.random.default_rng(7); base=synth.scene(O*w,O*h,5)
exec(open('hr1.py').read().split("for f in glob.glob('syn/h*.dng')")[0].split("def shake")[1].join(["def shake",""]))
objs=[(200,200,50,'solid'),(500,300,60,1.10),(800,200,60,1.2),(300,600,60,1.4),(700,600,60,'texture'),(1000,500,40,0.8)]
other=np.roll(base,(377*O//4*2,211*O//4*2),(0,1))
def scene(i):
    b=base.copy(); 
    for k,(x,y,r,kind) in enumerate(objs):
        cx,cy=(x+i*(18+9*k))*O,(y+i*(11 if k%2 else -13))*O; m=np.zeros(b.shape[:2],np.uint8); cv2.circle(m,(cx,cy),r*O,255,-1,cv2.LINE_AA); m=m[...,None].astype(np.float32)/255
        b=b*(1-m)+m*(np.array((.4,.25,.1),np.float32) if kind=='solid' else other if kind=='texture' else b*kind)
    return b
def masks(i0,i1):
    yy,xx=np.mgrid[0:h//2,0:w//2]*2+.5; out=[]; allm=np.zeros((h//2,w//2),bool)
    for k,(x,y,r,kind) in enumerate(objs):
        d=[((xx-x-i*(18+9*k))**2+(yy-y-i*(11 if k%2 else -13))**2) for i in (i0,i1)]; core=(d[0]<(r-6)**2)|(d[1]<(r-6)**2); 
        if not isinstance(kind,str): core=(d[0]<(r-6)**2)^(d[1]<(r-6)**2); core&=(np.minimum(d[0],d[1])<(r-6)**2)&(np.maximum(d[0],d[1])>(r+6)**2)
        out.append(core); allm|=(np.minimum(d[0],d[1])<(r+16)**2)
    return out,~allm
S={}
for lens in (0.0,0.45):
    A,B=[cv2.GaussianBlur(scene(i),(0,0),lens*O) if lens else scene(i) for i in (0,1)]
    H=shake(8,.2,1e-6)
    for full in (60000,6000,1200):
        for n,(b,HH) in enumerate(((A,np.eye(3)),(B,H))): synth.write_dng('syn/g%d.dng'%n,synth.sensor(view(b,HH,1),1,full,3,np.random.default_rng(n)),synth.later(n),1/60,iso=int(6e6/full))
        S[lens,full]=[frames.Photo(exif.read('syn/g%d.dng'%n)).ready() for n in (0,1)]
def run(name,Judge):
    print('==',name); m,still=masks(0,1); still[:12]=still[-12:]=False; still[:,:12]=still[:,-12:]=False
    for (lens,full),(p,q) in S.items():
        mv=align.align(align.View(p),align.View(q),'free'); img=mv.warp(q.rgb()); t=Judge(p.small(),p.noise,p.wb,p.soft).trust(merge._half(img))
        print('  lens %.2f full %6d still kept %.3f | trust on moved parts:'%(lens,full,t[still].mean()),' '.join('%s %.2f'%(o[3],t[k].mean()) for o,k in zip(objs,m)))
if __name__=='__main__': run('current',merge.Ghosts)
