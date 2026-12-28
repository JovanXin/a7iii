# collects the curves of detail_gain and the true ones: hg2.py OUT.npz
import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, shutil
import test_highres as t, hgc
from stackphotos import highres, frames
from stackphotos.talk import Talk
W,H,O=t.W,t.H,t.O; d='syn/hgd_'+os.path.basename(sys.argv[1])[:-4]; rows=[]
old=highres._limit; seen=[]
def rec(c,level=.5): seen.append(c.copy()); return old(c,level)
highres._limit=rec
for lens in (.2,.5,.9):
    for full in (30000.,4000.):
        for seed in ((5,) if len(sys.argv)<3 else (int(sys.argv[2]),)):
            big=cv2.GaussianBlur(synth.scene(O*W,O*H,seed),(0,0),lens*O); shutil.rmtree(d,ignore_errors=True); shots,ways=t.series(d,big,20,full)
            for n in (8,12,20):
                seen.clear(); r=highres.highres(shots[:n],Talk(True),2.0,t.Out); tr=t.view(big,ways[r['ref']],2); one=frames.Photo(shots[r['ref']]).ready().rgb()
                x,y=np.meshgrid((np.arange(2*W)+.5)/2-.5,(np.arange(2*H)+.5)/2-.5); up=cv2.remap(one,x.astype(np.float32),y.astype(np.float32),cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
                rows.append(np.stack([seen[0],seen[1],hgc.curve(up,tr),hgc.curve(r['out'].a,tr)])); f=lambda c: ' '.join('%3d'%round(100*v) for v in c)
                print('lens %.2f full %5d seed %d n %2d says %.2f'%(lens,full,seed,n,r['gain'])); 
                for nm,c in zip(('one, found ','many, found','one, true  ','many, true '),rows[-1]): print('   ',nm,f(c if 'found' in nm else c*np.abs(c)),flush=True)
                np.savez(sys.argv[1],np.array(rows))
shutil.rmtree(d,ignore_errors=True)
