import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import test_focus as t, shutil, numpy as np, cv2, synth
from stackphotos import focus, frames, color
from stackphotos.talk import Talk
d='syn/fo7'; T=Talk(True)
for n,s,full in ((8,12.,60000.),(16,20.,4000.),(24,20.,1500.)):
    shutil.rmtree(d,ignore_errors=True); shots,ways,layers=t.series(d,n,s,full); S=frames.Series(shots); S.set_reference(n//2); moves,gain,ref,scale,bad=focus.chain(S,T); R=ways[ref]
    truth=np.clip(t.view(synth.depth_view(layers,0,0),R),0,1); f=lambda a: color.encode(np.clip(a,0,1)); db=lambda a: -10*np.log10((((f(a)-f(truth))**2).mean(2)[24:-24,24:-24]).mean()); lv=max(3,int(np.log2(min(S.size)))-5); out=[]
    for free in (40.,100.,300.,1500.):
        focus.FREE=free; idx,sure=focus.choose(S,moves,gain,T,lv); out.append('%g: %.2f'%(free,db(focus.build(S,moves,gain,idx,sure,T))))
    print(n,s,full,' | '.join(out),flush=True)
shutil.rmtree(d,ignore_errors=True)
