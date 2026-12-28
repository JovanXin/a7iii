import be1, numpy as np, cv2, sys
from stackphotos import best, motion
from stackphotos.talk import Talk
rk=lambda v: np.argsort(np.argsort(v)); R={}
for seed in (1,2,3):
  for soft in (0,6):
    shots,blur,all_,own=be1.burst('syn/be3',14,seed,1,0,0,soft_back=soft); ed=[None]*14
    def look(i,p): ed[i]=best.Edges(p)
    seen=motion.watch(shots,Talk(True),'auto',2,look); usual=float(np.median([np.quantile(e.power,.95) for e in ed]))*.3
    M=[best._mask(m,None,seen.series.size,ed[i]) if m.chosen else np.zeros(ed[i].shape,np.float32) for i,m in enumerate(seen.moments)]
    T=[]
    for i in range(14):
        f=be1.tm.figure(180+800*i/13,420-120*np.sin(np.pi*i/13),.5*np.sin(i),200,be1.synth.scene(be1.W,be1.H,60+seed))[0][...,0]; T.append(cv2.resize(f,ed[i].shape[::-1],interpolation=cv2.INTER_AREA))
    inn=lambda t,r: cv2.erode(np.float32(t>.9),np.ones((r,r)))
    for name,masks in (('found',M),('true',[np.float32(t>.3) for t in T]),('true inside',[inn(t,3) for t in T]),('found inside',[inn(m,3) for m in M])):
        u2=float(np.median([(e.power*m).sum()/max(m.sum(),1) for e,m in zip(ed,masks)]))
        for un,u in (('usual',usual),('own',.3*u2),('own*2',2*u2)):
            q=np.array([e.score(u,m) if m.sum()>3 else -9 for e,m in zip(ed,masks)]); R.setdefault((name,un),[]).append(np.corrcoef(rk(-q),rk(own))[0,1])
for k,v in R.items(): print('%-14s %-7s'%k,np.round(v,2),'mean %.2f'%np.mean(v))
