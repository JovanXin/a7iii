import sys,os,tempfile,shutil; sys.path.insert(0,os.path.expanduser('~/a7iii-mods/tools/stack/tests'))
import numpy as np, cv2, synth, test_average as T
from stackphotos import merge, color
from stackphotos.merge import average
d='syn/ev1'; os.makedirs(d,exist_ok=True)
orig=merge.brightness; got=[]
def spy(*a):
    q=orig(*a); got.append(q); return q
merge.brightness=spy
for name,ev in (('even',(0,)),('drift',(0,.33,-.33,.15,0,-.2,.33,.1)),('drift-mean0',(-.1,.33,-.33,.15,0,-.2,.33,-.2))):
    got.clear(); shots,truth=T.photos(d,8,1500,ev,True); r=average(shots,T.QUIET,ghosts=True); ref=r['ref']; e=2.0**ev[ref%len(ev)]
    order=[i for i in range(8) if i!=ref]; t=truth[ref]*e
    print(name,'ref',ref,'ev ref',ev[ref%len(ev)],'q error %:',np.round([(q/(2.0**(ev[i%len(ev)]-ev[ref%len(ev)]))-1)*100 for q,i in zip(got,order)],2))
    f=lambda x: color.encode(np.clip(x,0,1)); D=(f(r['image'])-f(t))[16:-16,16:-16]; one=(f(T.light(shots[ref]))-f(t))[16:-16,16:-16]
    L=t[16:-16,16:-16].mean(2)
    for lo,hi in ((0,.03),(.03,.1),(.1,.3),(.3,.6),(.6,2)):
        m=(L>=lo)&(L<hi)
        if m.sum()>50: print('   light %.2f-%.2f share %.2f  rms one %.4f result %.4f bias %+.4f used %.2f'%(lo,hi,m.mean(),np.sqrt((one[m]**2).mean()),np.sqrt((D[m]**2).mean()),D[m].mean(),cv2.resize(r['kept'],(T.W,T.H))[16:-16,16:-16][m].mean()))
