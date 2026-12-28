# random series through every mode, looking only for program errors:  fuzz1.py FIRST_SEED COUNT
import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, shutil, traceback, time, collections
from stackphotos import Problem, cli, color
from stackphotos.talk import Talk
from stackphotos.jobs import MODES
first,count=int(sys.argv[1]),int(sys.argv[2]); said=collections.Counter(); bad=0; runs=0; t0=time.time()
class Quiet(Talk):
    def __init__(s): super().__init__(True); s.lines=[]
def series(rng,d):
    kind=rng.choice(['dng','dng','arw','arwc','jpg']); W,H=int(rng.integers(9,42))*32,int(rng.integers(130,460))*2
    if rng.random()<.3: W,H=(H//32+1)*32,W
    n=int(rng.choice([2,3,3,4,5,6,8,9,10,12,15])); look=rng.choice(['scene']*5+['night']*3+['black','white','flat','same','sky'])
    focal=float(rng.choice([8,12,16,24,35,50,85,135,200,400,600])); every=float(rng.choice([0,0.1,.5,1,2,5,10.5,15,32,33.3,61])); shutter=float(rng.choice([1/4000,1/250,1/60,1/8,.5,2,10,30]))
    evs=rng.choice(['same','same','3','5','2','walk']); evs={'same':[0]*n,'3':[0,-2,2]*n,'5':[0,-1,1,-2,2]*n,'2':[0,-3]*n,'walk':list(np.cumsum(rng.normal(size=n))*.4)}[evs][:n]
    move=rng.choice(['still','still','hand','far','pan','zoom']); full=float(rng.choice([800,3000,30000])); turn=int(rng.choice([1,1,1,3,6,8]))
    big=synth.scene(W*2,H*2,int(rng.integers(1,99)))*float(rng.choice([.02,.3,1,3])); night=synth.Night(W,H,n,shutter=max(shutter,1),interval=max(every,shutter,1)+.5,focal=focal,stars=int(rng.choice([5,60,400]))) if look=='night' else None
    files=[]
    for i,ev in enumerate(evs):
        if night is not None: v=night.frame(i)
        else:
            s={'still':0,'hand':.004,'far':.08,'pan':.002,'zoom':.001}[move]*W; x,y=rng.normal(size=2)*s+(i*W*.03*(move=='pan'),0); a=rng.normal()*.004*(move in('hand','far')); z=1+.01*i*(move=='zoom')
            c,q=np.cos(a)*z,np.sin(a)*z; v=synth.moved(big,np.array([[c,-q,x],[q,c,y],[0,0,1.]]),W,H)
            if look=='black': v=v*0
            if look=='white': v=v*0+9
            if look=='flat': v=v*0+.2
            if look=='sky': v=v*np.where(np.arange(H)<H*.4,6.,.1)[:,None,None]
            if rng.random()<.5 and look=='scene': cv2.circle(v,(int(W*(i+.5)/n),H//2),H//8,(.8,.1,.1),-1)
        v=np.float32(v); r=np.random.default_rng(0 if look=='same' else i); when=synth.later(i*every); sh=float(np.clip(shutter*2.0**ev,1/8000,60)); kw=dict(iso=int(rng.choice([100,6400])) if look=='same' else 400,bias=ev,focal=focal)
        p='%s/DSC%05d.%s'%(d,i+int(rng.integers(1,2)),{'jpg':'JPG','dng':'dng'}.get(kind,'ARW'))
        if kind=='jpg': synth.write_jpg(p,color.develop(np.float32(v*2.0**ev+r.normal(size=v.shape)*.01),synth.CAM,'srgb',8),when,sh,**kw)
        elif kind=='dng': synth.write_dng(p,synth.sensor(v,2.0**ev,full,3,r),when,sh,orientation=turn,**kw)
        else: synth.write_arw(p,synth.sensor(v,2.0**ev,full,3,r),when,sh,kind=='arwc',**kw)
        files.append(p)
    return files,'%s %dx%d n=%d %s focal %g every %g shutter %.4g ev %s %s turn %d full %g'%(kind,W,H,n,look,focal,every,shutter,evs[:5],move,turn,full)
def options(rng,mode,files):
    o=[]; r=lambda p=.4: rng.random()<p
    if mode in('hdr','hdrstack') and r(): o+=['--strength',str(round(rng.uniform(0,1.5),2))]
    if mode in('hdr','gnd','hdrstack') and r(.2): o+=['--keep-moving']
    if mode=='nd' and r(): o+=['--stops',str(int(rng.integers(1,8)))]
    if mode=='trails': o+=(['--comet'] if r(.2) else ['--comet',str(int(rng.integers(2,12)))] if r(.3) else [])+(['--no-gaps'] if r(.2) else [])+(['--ground','average'] if r() else ['--ground',files[-1]] if r(.2) else [])
    if mode=='highres' and r(): o+=['--scale',str(round(rng.uniform(1,2),2))]
    if mode=='gnd': o+=(['--line',str(int(rng.integers(5,95)))] if r() else [])+(['--angle',str(int(rng.integers(-30,30)))] if r(.3) else [])+(['--stops',str(int(rng.integers(1,5)))] if r() else [])+(['--edge',str(rng.choice(['soft','medium','hard']))] if r() else [])+(['--dark',str(rng.choice(['top','bottom','left','right']))] if r(.3) else [])
    if mode=='double': o+=['--blend',str(rng.choice(['lighten','darken','add','average','screen']))]
    if mode in('motion','best') and r(): o+=['--count',str(int(rng.integers(1 if mode=='best' else 2,8)))]
    if mode=='motion' and r(.3): o+=['--everything']
    if mode=='timelapse': o+=(['--wide'] if r() else [])+(['--size',str(rng.choice(['hd','4k','full']))] if r() else [])+(['--no-deflicker'] if r(.2) else [])+(['--fps',str(int(rng.choice([24,25,60])))] if r() else [])
    return o
for seed in range(first,first+count):
    rng=np.random.default_rng(seed); d='syn/fuzz_%d'%first; shutil.rmtree(d,ignore_errors=True); os.makedirs(d); files,what=series(rng,d)
    for mode in ['auto']+[str(m) for m in rng.choice(list(MODES),4,replace=False)]:
        a=([mode]+options(rng,mode,files)+files) if mode!='auto' else [d,'--yes']; runs+=1
        try: cli.work(a,Quiet())
        except Problem as e: said[(mode,str(e)[:90].replace(d,''))]+=1
        except (Exception,SystemExit) as e:
            bad+=1; tb=traceback.extract_tb(e.__traceback__)[-1]; print('ERROR seed %d %s: %s: %s\n   %s\n   %s'%(seed,' '.join(x for x in a if not x.startswith(d)),type(e).__name__,str(e)[:160],what,' <- '.join('%s:%d %s'%(os.path.basename(f.filename),f.lineno,f.name) for f in traceback.extract_tb(e.__traceback__)[::-1][:4])),flush=True)
    shutil.rmtree(d,ignore_errors=True)
print('%d runs of %d series in %.0f s, %d program errors'%(runs,count,time.time()-t0,bad)); print('\n'.join('%3d  %s: %s'%(n,*k) for k,n in said.most_common(45)))
