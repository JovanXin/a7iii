# how far does the result leave the true local range beside strong edges? ring1.py
import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, shutil
import test_highres as t
from stackphotos import highres, frames, refine
from stackphotos.talk import Talk
W,H,O=t.W,t.H,t.O; d='syn/ring_series'
def psnr(a,b): f=lambda v: np.sqrt(np.clip(v,0,1)+.003); g=np.s_[40:-40,40:-40]; return -10*np.log10(np.mean((f(a[g])-f(b[g]))**2))
def leave(a,tr,k):
    ker=np.ones((k,k),np.uint8); lo,hi=cv2.erode(tr,ker),cv2.dilate(tr,ker); R=hi-lo; m=R>.2; m[:40]=m[-40:]=False; m[:,:40]=m[:,-40:]=False
    v=(np.maximum(lo-a,0)/np.maximum(R,1e-6))[m]; u=(np.maximum(a-hi,0)/np.maximum(R,1e-6))[m]; return ['%4.1f'%(100*np.percentile(x,q)) for x in (v,u) for q in (90,99)]
for lens in (.2,.4,.55,.7):
    big=cv2.GaussianBlur(synth.scene(O*W,O*H,5),(0,0),lens*O); shutil.rmtree(d,ignore_errors=True); shots,ways=t.series(d,big,12,30000.)
    r=highres.highres(shots,Talk(True),2.0,t.Out); tr=t.view(big,ways[r['ref']],2); one=frames.Photo(shots[r['ref']]).ready().rgb()
    x,y=np.meshgrid((np.arange(2*W)+.5)/2-.5,(np.arange(2*H)+.5)/2-.5); up=cv2.remap(one,x.astype(np.float32),y.astype(np.float32),cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT_101)
    for n,a in (('one photo',up),('result',r['out'].a)): print('lens %.2f %-10s %.2f dB; below the true range (90, 99 %% of the edge pixels) %s %s %% of the step, above %s %s %%'%(lens,n,psnr(a,tr),*leave(a,tr,5)),flush=True)
shutil.rmtree('syn/ring_series',ignore_errors=True)
