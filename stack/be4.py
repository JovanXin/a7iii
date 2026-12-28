import be1, numpy as np, cv2, sys, itertools
from stackphotos import best, frames
from stackphotos.frames import root
rk=lambda v: np.argsort(np.argsort(v)); R={}
WAYS=best.WAYS
def maps(v,s,c): 
    g=cv2.GaussianBlur(v,(0,0),s) if s else v; h,w=v.shape[0]//c,v.shape[1]//c
    return np.stack([cv2.resize(np.square(best._along(g,d))[:h*c,:w*c],(w,h),interpolation=cv2.INTER_AREA) for d in WAYS])
def full(p): return p.luma(p.root_c)
for seed in (1,2,3,4,5):
  for soft in (0,) if seed<4 else (6,):
    shots,blur,all_,own=be1.burst('syn/be4',14,seed,1,0,0,soft_back=soft)
    ph=[frames.Photo(s).ready() for s in shots]
    for res in ('full',):
        V=[root(p.small(),np.float32(p.root_c))@np.array([.25,.5,.25],np.float32) if res=='half' else full(p) for p in ph]; c=2 if res=='half' else 4
        T=[]
        for i in range(14):
            f=be1.tm.figure(180+800*i/13,420-120*np.sin(np.pi*i/13),.5*np.sin(i),200,be1.synth.scene(be1.W,be1.H,60+seed))[0][...,0]; T.append(cv2.erode(np.float32(cv2.resize(f,(300,200),interpolation=cv2.INTER_AREA)>.9),np.ones((3,3))))
        for s,b in (((.5,2.5),(.7,2.5),(.7,4),(1,4),(1.5,4)) if res=='half' else ((0,2),(.5,2),(.5,2.5),(.8,2),(.8,2.5),(.8,3),(.8,4),(1.1,3))):
            A=[maps(v,s,c) for v in V]; B=[maps(v,b,c) for v in V]
            N=[np.array([np.median(a[k][T_<1][np.argsort(b_.mean(0)[T_<1])[:300]]) for k in range(4)]) for a,b_,T_ in zip(A,B,T)]
            q=np.stack([[0.5*np.log2(max((a[k]*t).sum()-n[k]*t.sum(),1e-9)/(b_[k]*t).sum()) for k in range(4)] for a,b_,t,n in zip(A,B,T,N)])   # photo, way
            for nm,v in (('mean',q.mean(1)),('min',q.min(1)),('mean+min',q.mean(1)+q.min(1))): R.setdefault((res,s,b,nm),[]).append(np.corrcoef(rk(-v),rk(own))[0,1])
            if (res,s,b)==('full',.8,3) and seed==1 and not soft:
                for i in np.argsort(own): print('%.2f'%own[i],np.round(q[i],2),'pixels',int(T[i].sum()))
for k,v in R.items(): print('%-34s'%(k,),np.round(v,2),'mean %.2f'%np.mean(v))
