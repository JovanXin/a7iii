import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth
from stackphotos import sets
from test_auto import shake
W,H=1200,800
def looks(pics):
    L=[]; moved=[]
    for p in pics:
        g=np.sqrt(np.clip(p[...,1]*1.6,0,1)).astype(np.float32); g=g+np.random.default_rng(len(L)).normal(size=g.shape).astype(np.float32)*.008
        v=sets.Look(np.clip(g,0,1)); m=sets._alike(L[-1],v) if L else None
        if L: v.place=(m[1] if m else np.eye(3))@L[-1].place; moved.append(m and m[0])
        L.append(v)
    return L,moved
rng=np.random.default_rng(3)
for seed in (1,2,3):
    big=synth.scene(2*W,2*H,seed)
    for step in (15,40,80,150):
        for blur in (0,1):
            pics=[]
            for i in range(10):
                v=synth.moved(big,shake(rng,3)@np.float64([[1,0,step*(i-5)],[0,1,rng.normal()*10],[0,0,1]]),W,H)
                if blur: v=cv2.blur(v,(1+int(rng.integers(0,8)),1))
                pics.append(v)
            L,m=looks(pics); print('pan %3d px %s seed %d: travel %.2f (needs 1), lost %d; without following the scene %.2f'%(step,'shaken' if blur else 'sharp ',seed,sets._travel(L),sum(v is None for v in m),sets.travelling(np.stack([v.detail.ravel() for v in L]))),flush=True)
for seed in (1,2,3):
    layers=synth.depth_scene(W,H,seed)
    for n in (6,12,24):
        L,m=looks([synth.moved(cv2.resize(synth.depth_view(layers,i/(n-1),14.),(2*W,2*H),interpolation=cv2.INTER_CUBIC),shake(rng,8),W,H)*.6 for i in range(n)]); print('focus series hand-held n=%d seed %d: travel %.2f, lost %d'%(n,seed,sets._travel(L),sum(v is None for v in m)),flush=True)
