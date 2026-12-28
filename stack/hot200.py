import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth
s=synth.Night(1536,1024,200,focal=35.,stars=300); h=s.hot; print('hot pixels',len(h),'values',np.round(np.sort(s.hot_v)[[0,len(h)//2,-1]],3))
for name in ('DSC00001_trails.tif','DSC00001_trails_2.tif'):
    a=cv2.imread('syn/nights/stacked/'+name,-1).astype(np.float32); g=a.max(2); m=cv2.medianBlur(g,5); d=g-m
    inside=(h[:,0]>3)&(h[:,1]>3)&(h[:,0]<1020)&(h[:,1]<1532); y,x=h[inside,0],h[inside,1]; v=np.array([d[j-1:j+2,i-1:i+2].max() for j,i in zip(y,x)])
    rng=np.random.default_rng(1); yy,xx=rng.integers(4,1020,4000),rng.integers(4,1532,4000); c=np.array([d[j-1:j+2,i-1:i+2].max() for j,i in zip(yy,xx)])
    print(name,'step above surroundings at hot pixels: median %.0f, 90%% %.0f, max %.0f of 65535; anywhere else: median %.0f, 90%% %.0f, 99%% %.0f'%(*np.percentile(v,[50,90,100]),*np.percentile(c,[50,90,99])),'; clearly visible (> 6000):',int((v>6000).sum()),'of',len(v))
    for k in np.argsort(-v)[:6]: print('   at x %d y %d: %.0f, hot value %.2f'%(x[k],y[k],v[k],s.hot_v[inside][k]))
a=cv2.imread('syn/nights/stacked/DSC00001_trails_2.jpg'); P=[(767+1421-768-20,324+354-20),(1333-20,324+388-20),(223,324+18),(360-20,208-20),(597-20,659-20),(943-20,324+620-20)]
cv2.imwrite('syn/v1.png',np.concatenate([cv2.resize(a[max(y,0):max(y,0)+48,max(x,0):max(x,0)+48],(384,384),interpolation=cv2.INTER_NEAREST) for x,y in P],1))
