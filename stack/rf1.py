exec(open('cl2.py').read().split("one=frames.Photo(shots[ref])")[0].replace("r=merge.average(shots,talk.Talk(True),ghosts=True)","st=refine.Store(); r=merge.average(shots,talk.Talk(True),ghosts=True,store=st)").replace("from stackphotos import","from stackphotos import refine,"))
P=synth.psnr; one=frames.Photo(shots[ref]).ready().rgb()
print('N',N,'full',full,'single %.2f'%P(one,truth),'clean %.2f'%P(r['image'],truth))
static=np.ones((h,w),bool); yy,xx=np.mgrid[0:h,0:w]
for k,(x,y,a,c,col,g) in enumerate(objs):
    for i in range(N):
        cx,cy=x+(i-N//2)*(25 if k%2==0 else -31),y+(i-N//2)*(9 if k<2 else -14); static&=((xx-cx)**2+(yy-cy)**2)>(max(a,c)/2+25)**2
static[:20]=static[-20:]=False; static[:,:20]=static[:,-20:]=False
E_=lambda a: -10*np.log10(np.mean((color.encode(np.clip(a,0,1))-color.encode(truth))[static]**2)); print('static areas only: single %.2f clean %.2f'%(E_(one),E_(r['image'])))
for rounds in (1,2,3,4,6):
    for reach in (1.1,1.4):
        out=np.empty_like(r['image']); t=time.time(); refine.refine(r['image'],st,1,rounds,None,lambda y,p: out.__setitem__(slice(y,y+len(p)),p),reach=reach); print('rounds',rounds,'reach',reach,'%.2f dB, static %.2f'%(P(out,truth),E_(out)),'%.2fs'%(time.time()-t))
