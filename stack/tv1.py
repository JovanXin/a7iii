import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, synth
from stackphotos import exif, sets
from stackphotos.talk import Talk
W,H=1200,800; os.makedirs('syn/tv',exist_ok=True)
from test_auto import shake
def shoot(views,name,evs=(0,-2,2),gap=1,skip=()):
    out=[];k=0
    for i,v in enumerate(views):
        for ev in evs:
            k+=1
            if k in skip: continue
            p='syn/tv/%s%03d.dng'%(name,k); synth.write_dng(p,synth.sensor(v,2.0**ev,15000,3,np.random.default_rng(k)),synth.later(k*2),.02*2.0**ev); out.append(exif.read(p))
    return out
rng=np.random.default_rng(4)
for seed in (4,9):
    layers=synth.depth_scene(W,H,seed); big=synth.scene(2*W,2*H,seed)
    for n in (3,4,7):
        mid=(n-1)//2
        for name,idx in (('far',range(n)),('both',[mid]+list(range(mid))+list(range(mid+1,n)))):
            sh=shoot([synth.depth_view(layers,i/(n-1),10.)*.5 for i in idx],name); L=[sets.Look(sets.preview(s)) for s in sh[::3]]; r=sets.sort_out(sh,Talk(True))
            print(seed,n,name,'travel %.2f'%sets._travel(L),[ (s.kind,len(s.shots),s.mode,s.words) for s in r][:2])
        sh=shoot([synth.moved(big*.5,shake(rng),W,H) for _ in range(n)],'hand'); L=[sets.Look(sets.preview(s)) for s in sh[::3]]; r=sets.sort_out(sh,Talk(True)); print(seed,n,'same focus, hand-held: travel %.2f'%sets._travel(L),[(s.kind,len(s.shots)) for s in r][:3])
    n=6; sh=shoot([synth.depth_view(layers,i/(n-1),10.)*.5 for i in range(n)],'miss',skip=(8,)); r=sets.sort_out(sh,Talk(True)); print('one missing:',[(s.kind,len(s.shots),s.mode,s.words) for s in r])
    sh=shoot([synth.moved(big*.5,shake(rng),W,H) for _ in range(3)],'gap',skip=(5,)); r=sets.sort_out(sh,Talk(True)); print('three brackets, one missing:',[(s.kind,len(s.shots),s.mode,s.words) for s in r])
    sh=shoot([synth.moved(big*.3,shake(rng),W,H)],'five',evs=(0,-1,1,-2,2),skip=(2,)); r=sets.sort_out(sh,Talk(True)); print('one bracket of 5, one missing:',[(s.kind,len(s.shots),s.mode,s.words) for s in r])
