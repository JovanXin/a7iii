import sys,time,os,glob,resource; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack/tests')
import numpy as np, cv2, synth
from stackphotos import exif, frames, color, talk, focus
n=int(sys.argv[1]); full=float(sys.argv[2]); strength=float(sys.argv[3]); move=float(sys.argv[4]) if len(sys.argv)>4 else 1.0
w,h=1200,800; key='%d_%g_%g_%g'%(n,full,strength,move); rng=np.random.default_rng(3)
L=synth.depth_scene(w+60,h+40,5); zs=np.linspace(0,1,n); c=np.array([[1,0,-(w+59)/2],[0,1,-(h+39)/2],[0,0,1.]])
def H(i): s=1+0.04*move*(i/(n-1)); T=np.eye(3); T[:2,2]=rng.normal(size=2)*0.8*move; return np.linalg.inv(c)@np.diag([s,s,1.])@T@c     # output px -> scene px
Hs=[]; tr=synth.depth_view(L,0,0)
off=np.array([[1,0,30],[0,1,20],[0,0,1.]])
for f in glob.glob('syn/f*.dng'): os.unlink(f)
view=lambda a,M: cv2.warpPerspective(a,M,(w,h),flags=cv2.INTER_LANCZOS4|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REFLECT_101)
for i,z in enumerate(zs):
    M=H(i)@off; Hs.append(M); v=np.clip(view(synth.depth_view(L,z,strength),M),0,1); synth.write_dng('syn/f%03d.dng'%i,synth.sensor(v,1,full,3,np.random.default_rng(i)),synth.later(i),1/60)
shots=[exif.read('syn/f%03d.dng'%i) for i in range(n)]
from stackphotos import align
S=frames.Series(shots); S.set_reference(n//2); moves,gain,ref,scale,bad=focus.chain(S,talk.Talk(True)); truth=np.clip(view(tr,Hs[ref]),0,1)
edge=view(synth.near_edges(L,14).astype(np.float32),Hs[ref])>.5
def P(a):
    f=lambda x: color.encode(np.clip(x,0,1)); d=((f(a)-f(truth))**2).mean(2)[24:-24,24:-24]; e=edge[24:-24,24:-24]; q=lambda m: -10*np.log10(d[m].mean()); return '%.2f (edges %.2f, elsewhere %.2f)'%(q(d>=0),q(e),q(~e))
T=talk.Talk(True)
def run(levels=None,shares=None,energy=None,name=''):
    lv=levels or max(3,int(np.log2(min(S.size)))-5); o1,o2=focus._shares,focus._energies
    if shares: focus._shares=shares
    if energy: focus._energies=energy
    try: idx,sure=focus.choose(S,moves,gain,T,lv); img=focus.build(S,moves,gain,idx,sure,T)
    finally: focus._shares,focus._energies=o1,o2
    print(name.ljust(34),P(img),flush=True); return img
def sharesw(w0,w1):
    def f(n,classes=5):
        t=np.zeros((classes,n,n),np.float32); d=np.abs(np.arange(n)[:,None]-np.arange(n)[None])
        for c in range(classes):
            width=w0+(1-c/(classes-1))*w1; v=np.exp(-.5*(d/max(width,1e-3))**2); v[d>2.5*width]=0; v[d==0]=1; t[c]=v/v.sum(1,keepdims=True)
        return t
    return f
def energyb(b): 
    o=focus._energies
    return lambda l,levels: o(l,levels,b)
if __name__=='__main__':
    print('levels default',max(3,int(np.log2(min(S.size)))-5))
    run(name='as is'); run(shares=sharesw(0.01,0.01),name='one photo only'); run(shares=sharesw(0.4,0.01),name='.4'); run(shares=sharesw(0.01,1.6),name='one, wide if unclear')
    for lv in (2,3,4,5,6,7): run(levels=lv,shares=sharesw(0.01,0.01),name='levels %d one only'%lv)
    for b in (0.8,1.0,2.0,3.0): run(energy=energyb(b),shares=sharesw(0.01,0.01),name='energy blur %.1f one only'%b)
