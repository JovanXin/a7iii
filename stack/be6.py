import be1, numpy as np, cv2
from stackphotos import motion
from stackphotos.talk import Talk
for name,kw in (('FALSE jpeg',dict(mover=0,shake=1,jpg=1)),('FALSE raw',dict(mover=0,shake=1,jpg=0)),('TRUE raw',dict(mover=1,shake=0,jpg=0)),('TRUE hand',dict(mover=1,shake=1,jpg=0)),('TRUE soft jpg',dict(mover=1,shake=1,jpg=1,soft_back=6))):
    for seed in (1,2):
        shots,*_=be1.burst('syn/be6',14,seed,**kw); s=motion.watch(shots,Talk(True),'auto',2); L=[m for m in s.live if m.chosen]
        if not L: print(name,seed,'nothing found'); continue
        op=[]; 
        for m in L:
            a=m.region(1)&m.core; o=cv2.morphologyEx(a,cv2.MORPH_OPEN,np.ones((5,5),np.uint8)); op.append(o.sum()/max(a.sum(),1))
        at=np.array([m.chosen[0]['at'] for m in L]); st=np.hypot(*np.diff(at,axis=0).T); ex=np.hypot(*np.ptp(at,0)); sz=[m.chosen[0]['size'] for m in L]; cl=[m.chosen[0]['hold']/m.chosen[0]['size'] for m in L]
        print('%-14s %d found in %2d, open share %.2f, step/extent %.2f, size median %.0f spread %.2f, clearness %.2f, second/first %.2f, restless %.3f'%(name,seed,len(L),np.median(op),np.median(st)/ex,np.median(sz),np.ptp(np.quantile(np.log(sz),[.1,.9])),np.median(cl),np.median([m.things[1]['hold']/m.things[0]['hold'] if len(m.things)>1 else 0 for m in L]),s.restless),flush=True)
