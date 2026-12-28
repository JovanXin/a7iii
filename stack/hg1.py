# is the "times finer" number honest?  true limits against the scene, for one photo and for the merged picture
import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, shutil, time
import test_highres as t
from stackphotos import highres, frames
from stackphotos.talk import Talk
W,H,O=t.W,t.H,t.O; d='syn/hg1'
def curve(a,tr,n=256):
    S=np.zeros((3,24)); f=lambda v: np.sqrt(np.maximum(v,0)+.003)
    for y in range(40,tr.shape[0]-n-40,n):
        for x in range(40,tr.shape[1]-n-40,n): S+=np.stack(highres._rings(f(a[y:y+n,x:x+n,1]),f(tr[y:y+n,x:x+n,1])))
    return S[0]/np.sqrt(S[1]*S[2])
for lens in (.35,.7):
    for full in (15000.,2500.):
        for seed in (5,6):
            big=cv2.GaussianBlur(synth.scene(O*W,O*H,seed),(0,0),lens*O)
            shutil.rmtree(d,ignore_errors=True); shots,ways=t.series(d,big,20,full)
            for n in (8,14,20):
                keep={}; o=highres.detail_gain
                r=highres.highres(shots[:n],Talk(True),2.0,t.Out); tr=t.view(big,ways[r['ref']],2); one=frames.Photo(shots[r['ref']]).ready().rgb()
                x,y=np.meshgrid((np.arange(2*W)+.5)/2-.5,(np.arange(2*H)+.5)/2-.5); up=cv2.remap(one,x.astype(np.float32),y.astype(np.float32),cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
                a,b=curve(up,tr),curve(r['out'].a,tr); la,lb=[highres._limit(c*np.abs(c),.5)*1000 for c in (a,b)]
                print('lens %.2f full %5d seed %d n %2d: says %.2f (one %3d, many %3d) | true: one %3d, many %3d -> %.2f | dB %.1f -> %.1f'%(lens,full,seed,n,r['gain'],r['one'],r['many'],min(la,500),lb,lb/min(la,500),synth.psnr(up,tr,40),synth.psnr(r['out'].a,tr,40)),flush=True)
shutil.rmtree(d,ignore_errors=True)
