import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, synth, time
from stackphotos import exif, focus, sets
from stackphotos.talk import Talk
W,H=1200,800; os.makedirs('syn/bw',exist_ok=True); layers=synth.depth_scene(W,H,4)
def series(order,n,blur,seed,full=20000.):
    out=[]
    for j,i in enumerate(order):
        p='syn/bw/b%d_%02d.dng'%(seed,j); synth.write_dng(p,synth.sensor(synth.depth_view(layers,i/(n-1),blur),1,full,3,np.random.default_rng(seed*100+j)),synth.later(3*j),1/10); out.append(exif.read(p))
    return out
for n in (5,7,9,12,20,31):
    mid=(n-1)//2; both=[mid]+list(range(mid))+list(range(mid+1,n))
    for blur in (6.,14.):
        for full in (20000.,1500.):
            a=focus.in_line(series(both,n,blur,1,full)); b=focus.in_line(series(list(range(n)),n,blur,2,full)); c=focus.in_line(series(list(range(n))[::-1],n,blur,3,full))
            right=[both[i] for i in a]==list(range(n)); 
            print(n,blur,int(full),'both ways:', 'right' if right else ('WRONG',[both[i] for i in a]),'| near to far:', 'ok' if b==list(range(n)) else ('WRONG',b), '| far to near:', 'ok' if c==list(range(n)) else ('WRONG',c))
