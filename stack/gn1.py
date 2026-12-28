import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, time
from stackphotos import gnd
# known horizons: does find_line get them?
rng=np.random.default_rng(1); bad=0; errs=[]
for k in range(60):
    h,w=(107,160) if k%3 else (160,107)
    side=rng.choice(['top','top','top','bottom','left','right']); line=rng.uniform(.25,.75); angle=rng.uniform(-14,14); diff=rng.uniform(1.2,4)
    d=gnd.distance((w,h),1,side,line,angle); yy,xx=np.mgrid[0:h,0:w]; t=d[0]*xx+d[1]*yy+d[2]
    s=synth.scene(w*4,h*4,100+k); l=np.log2(np.maximum(cv2.resize(s,(w,h),interpolation=cv2.INTER_AREA).mean(2),.02))
    ridge=0.02*np.sin(xx/9+k)+0.012*np.sin(xx/3.1)                              # a skyline is never straight
    sky=1/(1+np.exp(-(t+ridge)/0.004)); L=(0.35*l-3)*(1-sky)+(-3+diff+0.12*l+.5*t)*sky
    g=gnd.find_line(L.astype(np.float32)); ok=g[0]==side and abs(g[1]-line)<.05 and abs(g[2]-angle)<5; bad+=not ok; errs.append((abs(g[1]-line),abs(g[2]-angle)))
    if not ok: print(k,side,round(line,2),round(angle,1),round(diff,1),'->',g[0],round(g[1],2),round(g[2],1),round(g[3],1),round(g[4],2))
print('60 horizons, wrong: %d; median error: line %.3f, angle %.2f degrees'%(bad,np.median([e[0] for e in errs]),np.median([e[1] for e in errs])))
