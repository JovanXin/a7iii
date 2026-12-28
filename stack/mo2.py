import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, glob
from stackphotos import exif, motion, color
from stackphotos.talk import Talk
d=sys.argv[1]; k=int(sys.argv[2]); shots=[exif.read(p) for p in sorted(glob.glob(d+'/M*.*'))]
keep={}
A=motion._agree
def spy(stack,tol,out,votes):
    A(stack,tol,out,votes); keep['stack']=stack.copy(); keep['empty']=out.copy(); keep['votes']=votes.copy(); keep['tol']=tol
motion._agree=spy
M=motion.Moment
class Spy(M):
    def __init__(s,*a): super().__init__(*a); keep.setdefault('m',[]).append(s)
motion.Moment=Spy
r=motion.motion(shots,Talk(True))
f=lambda c: np.uint8(np.clip(((c.astype(np.float32)-4000)/motion.Q1)**.9,0,1)*255)[...,::-1]
m=keep['m'][k]; print('tol',keep['tol'],'things',[(round(t['hold']),round(t['size']),t['at'].round(),t in m.chosen) for t in m.things[:6]],'share',m.share)
v=lambda a: np.repeat(np.uint8(np.clip(a,0,1)*255)[...,None],3,2)
pic=np.vstack([np.hstack([f(keep['stack'][k]),f(keep['empty'])]),np.hstack([v(keep['votes']),v(m.sure*.5+.5*(m.region()>0))])])
cv2.imwrite('syn/mo_dbg.png',pic); print(pic.shape)
for i,m in enumerate(keep['m']): print(i,'share %.3f'%m.share,[(round(t['hold']),round(t['size']),tuple(int(v) for v in t['at']),'S' if t['shadow'] else '','*' if t in m.chosen else '') for t in m.things[:5]])
print([shots.index(v) for v in r['shown']])
