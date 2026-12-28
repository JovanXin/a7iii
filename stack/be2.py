import be1, numpy as np, cv2, sys
from stackphotos import best, motion, frames
from stackphotos.talk import Talk
seed=int(sys.argv[1]); shots,blur,all_,own=be1.burst('syn/be',14,seed,1,0,0)
ed=[None]*14
def look(i,p): ed[i]=best.Edges(p)
seen=motion.watch(shots,Talk(True),'auto',int(sys.argv[2]) if len(sys.argv)>2 else 2,look)
usual=float(np.median([np.quantile(e.power,.95) for e in ed]))*.3
M=[best._mask(m,None if seen.still else seen.moves[i],seen.series.size,ed[i]) if m.chosen else None for i,m in enumerate(seen.moments)]
for i in np.argsort(own):
    # the true mask of the figure
    f=be1.tm.figure(180+800*i/13,420-120*np.sin(np.pi*i/13),.5*np.sin(i),200,be1.synth.scene(be1.W,be1.H,60+seed))[0][...,0]
    t=cv2.resize(f,(ed[i].shape[1],ed[i].shape[0]),interpolation=cv2.INTER_AREA)
    s=ed[i].score(usual,M[i]) if M[i] is not None else np.nan; st=ed[i].score(usual,np.float32(t>.3))
    iou=np.minimum(M[i],t).sum()/np.maximum(M[i],t).sum() if M[i] is not None else 0
    print('photo %2d blur %.2f  score %.3f  with the true mask %.3f  mask overlap %.2f'%(i,own[i],s,st,iou))
