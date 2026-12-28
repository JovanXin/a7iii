import be1, numpy as np
from stackphotos import best
from stackphotos.talk import Talk
rk=lambda v: np.argsort(np.argsort(v)); ways={'hypot':lambda a,b:np.hypot(a,b),'max':np.maximum,'own':lambda a,b:b,'own2+.3a2':lambda a,b:np.sqrt(b*b+.3*a*a),'max+.2':lambda a,b:np.maximum(a,b)+.2*np.minimum(a,b)}
res={k:[] for k in ways}
for kw in (dict(mover=1,shake=1,jpg=0),dict(mover=1,shake=0,jpg=0),dict(mover=1,shake=1,jpg=1)):
    for seed in (1,2,3):
        shots,blur,_,_=be1.burst('syn/be',14,seed,**kw); keep={}
        def tog(a,b): keep['v']=(a,b); return np.hypot(a,b)
        best._together=tog; best.rank(shots,Talk(True)); a,b=keep['v']
        for k,f in ways.items():
            q=f(a,b); q=np.sqrt(np.maximum(q**2-q.min()**2,0)); t=int(np.argmin(q)); true=np.sqrt(np.maximum(blur**2-blur[t]**2,0)); res[k].append((np.corrcoef(rk(q),rk(blur))[0,1],np.abs(q-true).mean(),(q-true).mean(),blur[t]-blur.min()))
        print(kw,seed,{k:np.round(v[-1],2).tolist() for k,v in res.items()},flush=True)
for k,v in res.items(): print('%-10s order %.3f, error %.2f px, bias %+.2f, first photo %.2f above the least'%((k,)+tuple(np.mean(v,0))))
