import sys,time,numpy as np,cv2,rawpy
sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
from stackphotos import demosaic as D
S2X=np.array([[0.4124564,0.3575761,0.1804375],[0.2126729,0.7151522,0.0721750],[0.0193339,0.1191920,0.9503041]])
P32X=np.array([[0.4865709,0.2656677,0.1982173],[0.2289746,0.6917385,0.0792869],[0.0,0.0451134,1.0439444]])
R20202X=np.array([[0.6369580,0.1446169,0.1688810],[0.2627002,0.6779981,0.0593017],[0.0,0.0280727,1.0609851]])
PP50=np.array([[0.7976749,0.1351917,0.0313534],[0.2880402,0.7118741,0.0000857],[0,0,0.8252100]])
BR=np.array([[1.0478112,0.0228866,-0.0501270],[0.0295424,0.9904844,-0.0170491],[-0.0092345,0.0150436,0.7521316]]) # D65->D50
PP=np.linalg.inv(BR)@PP50
def load(f):
    r=rawpy.imread('real/'+f+'.ARW'); v=r.raw_image_visible.astype(np.float32); wb=np.array(r.camera_whitebalance[:3]); wb=wb/wb[1]
    m=(v-512)/(15360-512); m[0::2,0::2]*=wb[0]; m[1::2,1::2]*=wb[2]
    c=0.003; q=np.sign(m+c)*np.sqrt(np.abs(m+c)); o=D.demosaic(q,np.array([[0,1],[1,2]])); rgb=(o*np.abs(o)-c)[12:4012,12:6012]
    x2c=r.rgb_xyz_matrix[:3]; c2=x2c@S2X; c2=c2/c2.sum(1,keepdims=True); return rgb, np.linalg.inv(c2)
enc=lambda x: np.where(x<=.0031308,12.92*x,1.055*np.maximum(x,1e-9)**(1/2.4)-.055)
dec=lambda s: np.where(s<=.04045,s/12.92,((s+.055)/1.055)**2.4)
def lab(srgb_lin):
    X=srgb_lin@S2X.T/np.array([.95047,1,1.08883]); f=np.where(X>.008856,np.cbrt(np.maximum(X,1e-9)),7.787*X+16/116); return np.stack([116*f[...,1]-16,500*(f[...,0]-f[...,1]),200*(f[...,1]-f[...,2])],-1)
data=[]
for f in sys.argv[1:]:
    rgb,M=load(f); a=cv2.resize(rgb,(750,500),interpolation=cv2.INTER_AREA); 
    j=cv2.cvtColor(cv2.imread('real/'+f+'.JPG',cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION),cv2.COLOR_BGR2RGB).astype(np.float32)/255
    b=cv2.resize(dec(j).astype(np.float32),(750,500),interpolation=cv2.INTER_AREA); data.append((f,np.minimum(a,1),b,M))
Yw=S2X[1]
xs=np.array([-14,-10,-9,-8,-7,-6,-5,-4,-3,-2,-1,0.0])
def fitcurve(getY,name):
    # median jpeg luma for each input level, pooled over pictures
    X=np.concatenate([getY(d).ravel() for d in data]); T=np.concatenate([enc(d[2]@Yw).ravel() for d in data])
    e=np.log2(np.maximum(X,2**-14)); return np.array([np.median(T[(e>x-.25)&(e<x+.25)]) if ((e>x-.25)&(e<x+.25)).sum()>20 else np.nan for x in xs])
def report(name,render):
    out=[]
    for d in data:
        L=lab(render(d)); J=lab(d[2]); dE=np.sqrt(((L-J)**2).sum(-1)); C=np.hypot(L[...,1],L[...,2]); CJ=np.hypot(J[...,1],J[...,2]); m=(J[...,0]>8)
        out.append((d[0][-3:],round(float(np.median(dE[m])),1),'dL %.1f'%np.median((L-J)[...,0][m]),'C ratio %.2f'%(C[m].mean()/CJ[m].mean()),'da %.1f db %.1f'%(np.median((L-J)[...,1][m]),np.median((L-J)[...,2][m]))))
    print(name); [print('    ',*o) for o in out]
c=fitcurve(lambda d:np.maximum(d[1]@d[3].T@Yw,0),'luma'); print('curve (EV -> sRGB value):',dict(zip(xs.tolist(),np.round(c,3).tolist())))
c[0]=0; c[-1]=1; ok=~np.isnan(c); 
def tone(x): return dec(np.interp(np.log2(np.maximum(x,2**-14)),xs[ok],c[ok]))
def perch(A):   # per channel in space A (to XYZ)
    M1=np.linalg.inv(A)@S2X; M2=np.linalg.inv(S2X)@A
    def r(d): x=np.clip(d[1]@(M1@d[3]).T,0,1); return np.clip(tone(x)@M2.T,0,1)
    return r
def lumr(d):
    x=d[1]@d[3].T; Y=np.maximum(x@Yw,1e-6); return np.clip(x*(tone(Y)/Y)[...,None],0,1)
def maxr(d):
    x=np.maximum(d[1]@d[3].T,0); Y=np.maximum(x.max(-1),1e-6); return np.clip(x*(tone(Y)/Y)[...,None],0,1)
report('per channel, sRGB',perch(S2X)); report('per channel, P3',perch(P32X)); report('per channel, Rec2020',perch(R20202X)); report('per channel, ProPhoto',perch(PP)); report('luminance ratio',lumr)
def mix(k,A):
    p=perch(A)
    def r(d): return k*p(d)+(1-k)*lumr(d)
    return r
report('mix .5 lum/.5 P3',mix(.5,P32X))
