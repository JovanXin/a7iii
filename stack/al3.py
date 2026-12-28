exec(open('al2.py').read().split("yy,xx=np.mgrid[20:h-20:20")[0])
yy,xx=np.mgrid[20:h-20:20,20:w-20:20]; G=np.stack([xx.ravel(),yy.ravel()],-1).astype(float)
for full in (60000,1000):
    ref=photo(np.eye(3),full,1,'r'); va=align.View(ref)
    for k in range(6):
        H=shake(5,.1,1e-7); b=photo(H,full,10+k,'b'); vb=align.View(b); m=align.align(va,vb,'free'); d=np.sqrt(((align.apply(m.H,G)-align.apply(np.linalg.inv(H),G))**2).sum(1))
        print(full,'err %.3f'%d.mean(),m.ok,'share %.2f count %d before %.3f after %.3f err %.3f'%(m.share,m.count,m.before,m.score,m.error))
