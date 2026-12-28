import be1, numpy as np, cv2, sys
from stackphotos import best, motion
from stackphotos.talk import Talk
seed,jpg=int(sys.argv[1]),int(sys.argv[2]); shots,blur,all_,own=be1.burst('syn/be7',14,seed,1,0,jpg); ed=[None]*14
def look(i,p,s): ed[i]=best.Edges(p,s.code)
seen=motion.watch(shots,Talk(True),'auto',2,look); usual=float(np.median([np.quantile(e.power,.95) for e in ed]))*.3+1e-9
print('usual %.2e'%usual)
for i in np.argsort(own):
    m=best._inside(seen.moments[i],None,seen.series.size,ed[i]); f=be1.tm.figure(180+800*i/13,420-120*np.sin(np.pi*i/13),.5*np.sin(i),200,be1.synth.scene(be1.W,be1.H,60+seed))[0][...,0]; t=cv2.erode(np.float32(cv2.resize(f,ed[i].shape[::-1],interpolation=cv2.INTER_AREA)>.9),np.ones((3,3)))
    e=ed[i]; k=1/(e.power+usual)
    print('photo %2d blur %.2f score %.3f true mask %.3f | cells %d of %d, outside the figure %d | fine %.2e coarse %.2e flat noise'%(i,own[i],e.score(usual,m),e.score(usual,t),m.sum(),t.sum(),(m*(t==0)).sum(),(e.fine.mean(0)*t).sum()/t.sum(),(e.power*t).sum()/t.sum()))
i=int(sys.argv[3]) if len(sys.argv)>3 else 5; m=seen.moments[i]; v=lambda a: np.uint8(np.clip(a,0,1)*255); r=motion._numbers(seen.stack[i]); up=lambda a: cv2.resize(a,(600,400),interpolation=cv2.INTER_NEAREST)
P=[up(v(r))[...,::-1]]+[np.repeat(up(v(q))[...,None],3,2) for q in (m.sure.astype(float),m.core.astype(float),m.shade.astype(float),best._inside(m,None,seen.series.size,ed[i]),m.region(1).astype(float))]
cv2.imwrite('syn/be7.png',np.vstack([np.hstack(P[:3]),np.hstack(P[3:])]))
