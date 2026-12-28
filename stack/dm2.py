import sys,time,numpy as np,cv2
sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
from stackphotos import demosaic as D
pat=np.array([[0,1],[1,2]])
def mosaic(img):
    m=np.empty(img.shape[:2],np.float32)
    for y in (0,1):
        for x in (0,1): m[y::2,x::2]=img[y::2,x::2,pat[y,x]]
    return m
enc=lambda x: np.where(x<=.0031308,12.92*x,1.055*np.maximum(x,1e-9)**(1/2.4)-.055)
def psnr(a,b):
    d=(enc(np.clip(a,0,1))-enc(b))[16:-16,16:-16]; return -10*np.log10(np.mean(d**2)), [-10*np.log10(np.mean(d[...,c]**2)) for c in range(3)]
wb=np.array([2.72,1,1.24],np.float32)
for f in sys.argv[1:]:
    j=cv2.cvtColor(cv2.imread('real/'+f+'.JPG',cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION),cv2.COLOR_BGR2RGB)
    s=cv2.resize(j,(2000,1332),interpolation=cv2.INTER_AREA).astype(np.float32)/255
    t=np.where(s<=.04045,s/12.92,((s+.055)/1.055)**2.4).astype(np.float32)
    for noise in (0,1):
        m=mosaic(t); rng=np.random.default_rng(1)
        if noise:   # like ISO 6400: shot noise with ~ 1000 e- at white, read noise 2 e-, before white balance
            w=mosaic(np.ones_like(t)*wb); e=m/w*1000; m=(rng.poisson(np.maximum(e,0))+rng.normal(size=m.shape)*2).astype(np.float32)/1000*w
        r=[('linear',D.demosaic(m.astype(np.float32),pat))]
        for c in (0.0003,0.001,0.003,0.01,0.03):
            q=np.sign(m+c)*np.sqrt(np.abs(m+c)); o=D.demosaic(q.astype(np.float32),pat); r.append(('sqrt+%g'%c,o*np.abs(o)-c))
        print(f,'noise' if noise else 'clean',' '.join('%s %.2f (%.1f %.1f %.1f)'%((n,)+(psnr(o,t)[0],)+tuple(psnr(o,t)[1])) for n,o in r))
        if noise: print('     mean bias per channel (linear, %):',[(n,np.round((o.mean((0,1))/t.mean((0,1))-1)*100,2).tolist()) for n,o in r if n in('linear','sqrt+0.003','sqrt+0.01')])
