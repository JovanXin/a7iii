import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests')); import numpy as np, cv2, shutil
import test_hdr as t; from stackphotos import hdr; got={}
old=hdr._fill
def spy(total,hole): got.update(before=total.copy(),hole=hole.copy()); old(total,hole); got['after']=total.copy()
hdr._fill=spy; om=hdr.merge
def m(*a,**k): r=om(*a,**k); got['r']=r; return r
t.hdr.merge=m; shutil.rmtree('syn/edge',ignore_errors=True); tr={}
mv=t.synth.moved
def moved(b,H,w,h,over=2):
    v=mv(b,H,w,h,over); tr.setdefault('truth',v); return v
t.synth.moved=moved; print(t.border('syn/edge')); T=tr['truth']; r=got['r']; print('ref',r['ref'],'ev',np.round(r['ev'],2),'shift',[np.round(q.H[:2,2],1).tolist() for q in r['moves']])
rows=[0,4,8,12,16,20,24,28,32,40,60]; f=lambda a:[round(float(np.median(a[y,:,1])),2) for y in rows]
print('rows  ',rows); print('truth ',f(T)); print('before',f(got['before'])); print('after ',f(got['after'])); print('hole  ',[round(float(got['hole'][y//2].mean()),2) for y in rows])
for k in ('before','after'): e=np.log2(np.maximum(cv2.blur(got[k],(25,9)),1e-3)/np.maximum(cv2.blur(T,(25,9)),1e-3)); print(k,[round(float(np.abs(e[y]).mean()),2) for y in rows])
h=got['hole']; tt=cv2.resize(T,(h.shape[1],h.shape[0]),interpolation=cv2.INTER_AREA); up=np.s_[40:280]
print('below the strip: hole where the truth is', [(lo,hi,round(float(h[up][(tt[up].max(2)>=lo)&(tt[up].max(2)<hi)].mean()),3)) for lo,hi in ((0,.9),(.9,1.1),(1.1,2),(2,3),(3,3.9),(3.9,99))])
b=got['before']; bb=cv2.resize(b,(h.shape[1],h.shape[0]),interpolation=cv2.INTER_AREA); print('merged / truth there', [(lo,hi,round(float(np.median((bb[up]/tt[up])[(tt[up].max(2)>=lo)&(tt[up].max(2)<hi)])),2)) for lo,hi in ((.9,1.1),(1.1,2),(2,3),(3,3.9),(3.9,99))])
v=np.concatenate([np.clip(cv2.resize(x,(900,600)),0,4)/4 for x in (T,b,got['after'])],1)**.45*255; hh=cv2.cvtColor(cv2.resize(h,(900,600))*255,cv2.COLOR_GRAY2BGR); cv2.imwrite('syn/v1.png',np.concatenate([v[...,::-1],np.concatenate([hh,hh*0,hh*0],1)],0)[:1000])
