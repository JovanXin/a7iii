import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import test_focus as t, shutil, numpy as np, cv2, synth
from stackphotos import focus, frames, color
from stackphotos.talk import Talk
d='syn/fo7'; n,s,full=8,12.,60000.
shutil.rmtree(d,ignore_errors=True); shots,ways,layers=t.series(d,n,s,full); T=Talk(True)
S=frames.Series(shots); S.set_reference(n//2); moves,gain,ref,scale,bad=focus.chain(S,T); R=ways[ref]
truth=np.clip(t.view(synth.depth_view(layers,0,0),R),0,1); f=lambda a: color.encode(np.clip(a,0,1)); db=lambda a: -10*np.log10((((f(a)-f(truth))**2).mean(2)[24:-24,24:-24]).mean())
for i in range(n):
    M=np.linalg.inv(ways[i])@R; p=np.array([[x,y,1.] for x in (0,600,1200) for y in (0,400,800)]).T; a=M@p; b=moves[i].H@p; e=np.hypot(*(a[:2]/a[2]-b[:2]/b[2])); print('photo %d alignment error mean %.3f max %.3f px, bend %s'%(i,e.mean(),e.max(),None if moves[i].bend is None else round(float(np.abs(moves[i].bend).max()),3)))
true=[t.view_back(frames.Photo(q).ready().rgb(),w,R) for q,w in zip(shots,ways)]
mine=[frames.unroot(focus._warped(S.load(i),moves[i],gain[i])[0].copy(),np.float32(S.soft),np.float32(1.0)) for i in range(n)]
print('simple, true alignment %.2f; simple, my alignment %.2f'%(db(t.simple(true)),db(t.simple(mine))))
lv=max(3,int(np.log2(min(S.size)))-5); idx,sure=focus.choose(S,moves,gain,T,lv); a=focus.build(S,moves,gain,idx,sure,T); print('tool %.2f'%db(a))
o=focus._shares
def one(n,classes=5): return np.repeat(np.eye(n,dtype=np.float32)[None],classes,0)
focus._shares=one; print('tool, always one photo %.2f'%db(focus.build(S,moves,gain,idx,sure,T))); focus._shares=o
al=np.stack(mine); e=np.stack([cv2.GaussianBlur(((f(v)-f(truth))**2).mean(2),(0,0),2) for v in al]); print('best possible choice %.2f'%db(np.take_along_axis(al,e.argmin(0)[None,...,None],0)[0]))
