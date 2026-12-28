from fo2 import *
one=sharesw(0.01,0.01); lv=4
idx,sure=focus.choose(S,moves,gain,T,lv)
o=focus._shares; focus._shares=one; img=focus.build(S,moves,gain,idx,sure,T); focus._shares=o
al=np.stack([frames.unroot(focus._warped(S.load(i),moves[i],gain[i])[0].copy(),np.float32(S.soft),np.float32(1.0)) for i in range(n)])
sel=idx[0]; single=np.take_along_axis(al,sel[None,...,None].astype(int),0)[0]
y=650; xs=range(20,60)
f=lambda x: color.encode(np.clip(x,0,1))
print('x    ',' '.join('%4d'%x for x in xs)); 
for nm,a in (('truth',truth),('single',single),('tool',img)): print('%-6s'%nm,' '.join('%4d'%round(255*float(f(a[y,x,1]))) for x in xs))
for k in range(lv): print('L%d idx'%k,' '.join('%4d'%idx[k][y>>k,x>>k] for x in xs)); 
for k in range(lv): print('L%d sure'%k,' '.join('%4.1f'%sure[k][y>>k,x>>k] for x in xs))
print('lo   ',' '.join('%4d'%((lo[y,x]-2000.)/30) for x in xs)); print('hi   ',' '.join('%4d'%((hi[y,x]-2000.)/30) for x in xs))
for k in range(3,12): print('photo',k,' '.join('%4d'%round(255*float(f(al[k][y,x,1]))) for x in xs))
