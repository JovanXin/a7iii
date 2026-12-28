exec(open('tr2.py').read().split("def split(img)")[0])
plain=np.max([frames.Photo(s).ready(hot=False).rgb() for s in shots],0); hotp=np.max([frames.Photo(s).ready(hot=True).rgb() for s in shots],0)
j=np.argsort(-S.flux); c=0
for q in j[:200]:
    p=S.at(S.interval*12+15)[q]; x,y=np.round(p).astype(int)
    if 20<x<w-20 and 20<y<h-20 and g[y,x]==0 and truth[y,x].max()<.8:
        for nm,a in (('truth',truth),('ideal',np.max(fr,0)),('plain',plain),('plain+hot fix',hotp),('tool',img)): print('%-14s'%nm,np.round(a[y-3:y+4,x,1],3),np.round(a[y,x-1:x+2,1],3))
        print(); c+=1
        if c==4: break
