# best: bursts with known blur.  $PY be1.py [seeds]
import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, time, shutil
import test_motion as tm
from stackphotos import exif, color, best
from stackphotos.talk import Talk
W,H=tm.W,tm.H
def line(l,a):
    n=int(np.ceil(l))|1; n=max(n,3); k=np.zeros((n*8+1,n*8+1),np.float32); c=n*4; cv2.line(k,(int(c-np.cos(a)*l*4),int(c-np.sin(a)*l*4)),(int(c+np.cos(a)*l*4),int(c+np.sin(a)*l*4)),1,8); k=cv2.resize(cv2.copyMakeBorder(k,0,7,0,7,cv2.BORDER_CONSTANT)[:n*8,:n*8],(n,n),interpolation=cv2.INTER_AREA); return k/k.sum()
def burst(d,n,seed,mover,shake,jpg,iso=800,soft_back=0):
    rng=np.random.default_rng(seed); shutil.rmtree(d,ignore_errors=True); os.makedirs(d)
    scene=synth.scene(W,H,30+seed)*.8; tex=(np.array([.45,.3,.2])*np.exp(.45*synth._bands(np.random.default_rng(seed+99),H,W,14,1.3,.3))[...,None]).astype(np.float32); scene=cv2.GaussianBlur(scene,(0,0),soft_back) if soft_back else scene
    all_=rng.uniform(0.1,3.0,n) if shake else np.full(n,.3); own=rng.uniform(0.1,6.0,n) if mover else np.zeros(n); shots=[]; A=rng.uniform(0,3,n)
    for i in range(n):
        v=scene
        if mover:
            f=tm.figure(180+800*i/(n-1),420-120*np.sin(np.pi*i/(n-1)),.5*np.sin(i),200,tex); k=line(own[i],A[i]); c=cv2.filter2D(f[0],-1,k)[...,None]; v=scene*f[2]*(1-c)+cv2.filter2D(f[1]*f[0],-1,k)
        v=cv2.filter2D(np.float32(v),-1,line(all_[i],A[i]+1)); t=rng.normal(size=2)*(3 if shake else 0)
        v=cv2.warpAffine(v,np.float32([[1,0,t[0]],[0,1,t[1]]]),(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
        p='%s/B%03d.%s'%(d,i,'JPG' if jpg else 'dng')
        if jpg: synth.write_jpg(p,color.develop(np.float32(v),synth.CAM,'srgb',8),synth.later(i/5),1/500)
        else: synth.write_dng(p,synth.sensor(v,1,60000*100/iso,3,np.random.default_rng(i)),synth.later(i/5),1/500,iso=iso)
        shots.append(exif.read(p))
    return shots, np.sqrt(all_**2+own**2) if mover else all_, all_, own
if __name__=='__main__':
    rk=lambda v: np.argsort(np.argsort(v))
    for name,kw in (('shake, raw',dict(mover=0,shake=1,jpg=0)),('shake, jpeg',dict(mover=0,shake=1,jpg=1)),('shake, ISO 6400',dict(mover=0,shake=1,jpg=0,iso=6400)),('mover, tripod, raw',dict(mover=1,shake=0,jpg=0)),('mover, tripod, jpeg',dict(mover=1,shake=0,jpg=1)),('mover, hand-held',dict(mover=1,shake=1,jpg=0)),('mover, soft background',dict(mover=1,shake=0,jpg=0,soft_back=6))):
        if len(sys.argv)>2 and not any(a in name for a in sys.argv[2:]): continue
        err=[]; out=[]; hit=[]; loss=[]; T=0
        for seed in range(int(sys.argv[1]) if len(sys.argv)>1 else 2):
            shots,blur,_,_=burst('syn/be',14,seed+1,**kw); t=time.time(); q,mv=best.rank(shots,Talk(True)); T+=time.time()-t
            out.append(np.corrcoef(rk(q),rk(blur))[0,1]); top=np.argsort(q,kind='stable')[:3]; err.append(np.abs(q-np.sqrt(np.maximum(blur**2-blur[top[0]]**2,0))).mean()); hit.append(len(set(top)&set(np.argsort(blur)[:3]))); loss.append(blur[top[0]]-blur.min())
        print('%-24s agreement of the order %.2f (lowest %.2f), of the 3 sharpest found %.1f, blur of the first %.2f px above the least; blur found to %.2f px; moving %s, %.1f s'%(name,np.mean(out),min(out),np.mean(hit),np.mean(loss),np.mean(err),mv,T),flush=True)
