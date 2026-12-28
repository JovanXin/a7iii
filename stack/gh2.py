from gh1 import *
import itertools
class J:
    par=dict(a=.06,b=0.,th=1.45,sl=1.6,ga=.004,de=0.,ep=.006,cz=5.,cs=.12)
    def __init__(self,ref_small,noise,wb,soft):
        g=np.array(wb,np.float32); self.c=np.float32(soft); self.sd=np.sqrt(np.maximum(noise[0],1e-9)*g/4*np.array([1,.5,1])).astype(np.float32)
        self.ref=frames.root(ref_small,self.c)/self.sd; l=self.ref.mean(2); gx,gy=cv2.Sobel(l,cv2.CV_32F,1,0,ksize=3,scale=1/8),cv2.Sobel(l,cv2.CV_32F,0,1,ksize=3,scale=1/8)
        self.g2=cv2.GaussianBlur(cv2.dilate(gx*gx+gy*gy,np.ones((3,3),np.uint8)),(0,0),1.5); m=cv2.GaussianBlur(l,(0,0),2); self.V=np.maximum(cv2.GaussianBlur(l*l,(0,0),2)-m*m-1/3,0); self.level=np.maximum(l,0)
    def trust(self,small,**kw):
        P=dict(self.par,**kw); s=frames.root(small,self.c)/self.sd; gone=np.isnan(s[...,0]); d=np.where(gone[...,None],0,s-self.ref)
        q=(np.minimum(d*d,P.get('cap',1e9))).sum(2)/6; q=cv2.GaussianBlur(q,(0,0),1.5)-P['a']*self.g2-P['b']*self.V; w=np.exp(-np.square(np.maximum(q-P['th'],0)*P['sl']))
        parts=[w]
        for k in P.get('ks',(4,16)):
            h2,w2=d.shape[0]//k,d.shape[1]//k; R=lambda v: cv2.resize(v[:h2*k,:w2*k],(w2,h2),interpolation=cv2.INTER_AREA)
            m=cv2.GaussianBlur(R(d),(0,0),1.0); sd2=2.0/(k*k*4*np.pi)+P['ga']*R(self.g2)+P['de']*R(self.V)+np.square(P['ep']*R(self.level)); z=(m*m).sum(2)/3/sd2
            c=np.exp(-np.square(np.maximum(z-P['cz'],0)*P['cs'])); c=cv2.resize(cv2.erode(c,np.ones((3,3),np.uint8)),(w2*k,h2*k),interpolation=cv2.INTER_LINEAR)
            if c.shape!=w.shape: c=cv2.copyMakeBorder(c,0,w.shape[0]-c.shape[0],0,w.shape[1]-c.shape[1],cv2.BORDER_REPLICATE)
            parts.append(c); w=w*c
        w=cv2.GaussianBlur(cv2.erode(w,np.ones((3,3),np.uint8)),(0,0),1.0); w[gone]=0; self.parts=parts; return w
m,still=masks(0,1); still[:12]=still[-12:]=False; still[:,:12]=still[:,-12:]=False; C=[]
for (lens,full),(p,q) in S.items():
    mv=align.align(align.View(p),align.View(q),'free'); C.append((lens,full,J(p.small(),p.noise,p.wb,p.soft),merge._half(mv.warp(q.rgb()))))
def show(**kw):
    print('  ',kw)
    for lens,full,j,s in C:
        t=j.trust(s,**kw); print('     lens %.2f full %6d still %.3f %s moved:'%(lens,full,t[still].mean(),[round(float(v[still].mean()),2) for v in j.parts]),' '.join('%s %.2f'%(o[3],t[k].mean()) for o,k in zip(objs,m)))
if __name__=='__main__':
    for ks in ((4,),(4,8),(3,8),(3,6,12)): show(a=.06,b=.15,de=.01,ks=ks)
    show(a=.08,b=.2,de=.02,ga=.01,ks=(3,8)); show(a=.08,b=.25,de=.02,ga=.01,ks=(3,8),cz=4.)
