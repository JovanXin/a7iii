# local Laplacian instead of exposure fusion: same brightness for large areas, no halos?  ll1.py prepare | show
import sys,os,time; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev'))
import numpy as np, cv2, glob
from stackphotos import hdr,exif,color
from stackphotos.talk import Talk
if sys.argv[1]=='prepare':
    r=hdr.merge([exif.read(p) for p in sorted(glob.glob('syn/full/bracket/*.dng'))],Talk(True)); s=r['series']; img=cv2.resize(r['image'],(3000,2000),interpolation=cv2.INTER_AREA)
    k=np.float32(color.WIDE_Y@np.asarray(s.cam,np.float32)*r['middle']); L=np.maximum(img@k,1e-7); ev=np.log2(2.0**r['ev']/r['middle']); np.savez('syn/ll.npz',img=img,light=L,ev=ev,mid=r['middle'],cam=s.cam); print(ev); sys.exit()
def rule(stops,strength=1.0,lo=-16.,hi=6.,n=2201):
    """what exposure fusion does with an even area of brightness 2^i: the brightness it gets (log2)"""
    look=color.table(lambda x: color.encode(color.tone(x))); i=np.linspace(lo,hi,n); L=2.0**i; ks=np.arange(np.floor(stops[0]),np.ceil(stops[1])+.5)
    f=lambda v: np.interp(np.sqrt(np.minimum(v,1))*(look.size-1),np.arange(look.size),look)
    y=np.stack([f(L*2.0**k) for k in ks]); w=np.stack([np.exp(-.5*(k/(2.2*strength))**2)*np.exp(-.5*((v-.5)/.22)**2)+1e-6 for k,v in zip(ks,y)]); m=(w*y).sum(0)/w.sum(0)
    inv=np.interp(m,look+np.arange(look.size)*1e-9,(np.arange(look.size)/(look.size-1))**2); g=np.clip(inv/L,2.0**(stops[0]-.7),2.0**(stops[1]+.7)); return i,np.maximum.accumulate(np.log2(L*g))
def laplace(light,stops,sigma=1.0,step=1.0,strength=1.0):
    I=np.log2(light).astype(np.float32); xi,T=rule(stops,strength); t=lambda v: np.interp(v,xi,T).astype(np.float32); h,w=I.shape; levels=max(3,int(np.log2(min(h,w)))-3)
    lo,hi=np.percentile(I[::4,::4],[.02,99.98]); refs=np.arange(np.floor(lo),np.ceil(hi)+step,step); refs[-1]=max(refs[-1],hi)
    G=[I]; 
    for _ in range(levels): G.append(cv2.pyrDown(G[-1]))
    out=[np.zeros_like(a) for a in G[:-1]]+[t(G[-1])]
    Ti=t(I)
    for j,g in enumerate(refs):
        d=I-np.float32(g); a,b,c=float(t(g)),float(t(g+sigma)),float(t(g-sigma))
        r=np.where(d>sigma,a+sigma+Ti-b,np.where(d<-sigma,a-sigma+Ti-c,a+d)).astype(np.float32)
        for l in range(levels):
            small=cv2.pyrDown(r); lap=r-cv2.pyrUp(small,dstsize=(r.shape[1],r.shape[0])); v=G[l]
            wt=np.clip(1-np.abs(v-np.float32(g))/np.float32(step),0,1)
            if j==0: wt[v<g]=1
            if j==len(refs)-1: wt[v>g]=1
            out[l]+=lap*wt; r=small
    o=out[-1]
    for l in range(levels-1,-1,-1): o=cv2.pyrUp(o,dstsize=(out[l].shape[1],out[l].shape[0]))+out[l]
    return np.clip(2.0**(o-I),2.0**(stops[0]-.7),2.0**(stops[1]+.7)).astype(np.float32)
def picture(img,gain,cam): return color.develop(np.float32(img*gain[...,None]),cam,'srgb',8)[...,::-1]
if sys.argv[1]=='show':
    z=np.load('syn/ll.npz'); img,L,ev,mid,cam=[z[k] for k in ('img','light','ev','mid','cam')]; st=(ev.min(),ev.max()); img=img*np.float32(mid); xi,T=rule(st); print('rule: brightness (stops below clipping) -> gain',[(int(v),round(float(np.interp(v,xi,T)-v),2)) for v in range(-12,5,2)])
    out=[]; 
    for name,f in (('fusion',lambda: hdr.local_exposure(L,st)),('laplace 1.0',lambda: laplace(L,st,1.0,1.0)),('laplace 2.0',lambda: laplace(L,st,2.0,1.0))):
        t0=time.time(); g=f(); s=time.time()-t0; q=np.log2(cv2.resize(g,(300,200),interpolation=cv2.INTER_AREA)); row=np.median(q[20:110],0); print('%-12s %.1f s, gain by column:'%(name,s),' '.join('%d:%.2f'%(x*20,np.median(row[x:x+5])) for x in list(range(0,150,30))+list(range(150,215,5)))); out.append(cv2.resize(picture(img,g,cam),(1200,800),interpolation=cv2.INTER_AREA))
    cv2.imwrite('syn/v2.png',np.concatenate(out[:2],1)); cv2.imwrite('syn/v3.png',np.concatenate(out[1:],1))
