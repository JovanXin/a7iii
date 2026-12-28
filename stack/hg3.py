import numpy as np, glob, sys
def limit(c,level,smooth=True,down=False):
    if smooth: c=np.convolve(np.pad(c,1,mode='edge'),[.25,.5,.25],'valid')
    if down: c=np.minimum.accumulate(c)
    for i in range(2,len(c)):
        if c[i]<level: t=(c[i-1]-level)/max(c[i-1]-c[i],1e-9); return (i-.5+np.clip(t,0,1))/len(c)
    return 1.
R=np.concatenate([np.load(f)['arr_0'] for f in sorted(glob.glob('syn/hg[0-9].npz'))]); print(len(R),'cases')
lab=[(l,f,n) for l in (.2,.5,.9) for f in (30000,4000) for n in (8,12,20)]*3
ways={'now (.25)':lambda o,m: limit(m,.25)*1000/min(limit(o,.5)*1000,500),'.5 down':lambda o,m: limit(m,.5,False,True)*1000/min(limit(o,.5,False,True)*1000,500),'.5 down smooth':lambda o,m: limit(m,.5,True,True)*1000/min(limit(o,.5,True,True)*1000,500),'.4 down':lambda o,m: limit(m,.4,False,True)*1000/min(limit(o,.5,False,True)*1000,500),'.6 down':lambda o,m: limit(m,.6,False,True)*1000/min(limit(o,.5,False,True)*1000,500)}
T=[]; C={k:[] for k in ways}
for r,k in zip(R,lab):
    o,m,ot,mt=r; ot,mt=ot*np.abs(ot),mt*np.abs(mt); true=limit(mt,.5)*1000/min(limit(ot,.5)*1000,500); T.append(true)
    for w,f in ways.items(): C[w].append(max(f(o,m),1))
    print(k,'true %.2f'%true,' '.join('%s %.2f'%(w,C[w][-1]) for w in ways))
T=np.array(T)
for w in ways: q=np.array(C[w])/T; print('%-15s claim/true: mean %.2f, lowest %.2f, highest %.2f; claims more than 5 %% too much in %d of %d'%(w,q.mean(),q.min(),q.max(),(q>1.05).sum(),len(q)))
