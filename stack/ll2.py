import sys; sys.argv=['ll1.py','none']; exec(open('ll1.py').read()); sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests')); import synth
W,H=3000,2000; s=synth.scene(W,H,5)@np.float32([.25,.6,.15]); yy,xx=np.mgrid[0:H,0:W].astype(np.float32)/H
soft=lambda q: np.clip((xx-.9)*q,0,1)*np.clip((1.4-xx)*q,0,1)*np.clip((.7-yy)*q,0,1)
def laplace2(light,stops,sigma,levels): 
    global laplace; import inspect; src=inspect.getsource(laplace) if 'SRC' not in globals() else SRC; 
    return eval_l(light,stops,sigma,levels)
SRC=[l for l in open('ll1.py').read().split('def laplace(')[1].split('def picture')[0:1]][0]; SRC='def eval_l(light,stops,sigma=1.0,levels=7,step=1.0,strength=1.0):'+SRC.split('strength=1.0):',1)[1].replace('levels=max(3,int(np.log2(min(h,w)))-3)','pass'); exec(SRC)
st=(-4.,4.); e0=int(.9*H)
for name,q in (('light fades over 250 px',8),('hard edge',400)):
    A=np.maximum(s*(0.12+5*soft(q)),1e-6); B=np.maximum(s*.12,1e-6); print(name+': darker by (stops) at 10, 30, 60, 100, 200, 400 px from the window; brightness of the middle of the window')
    for m,f in (('fusion (now)',lambda L: hdr.local_exposure(L,st)),*[('laplace sigma %.1f levels %d'%(a,b),(lambda a,b: lambda L: eval_l(L,st,a,b))(a,b)) for a,b in ((1.,5),(1.,7),(1.,9),(.5,7),(1.5,8))]):
        a,b=f(A),f(B); d=np.log2(b/a); r=np.median(d[300:1100],0); print('   %-26s'%m,' '.join('%5.2f'%r[e0-k-8:e0-k+8].mean() for k in (10,30,60,100,200,400)),'   %.2f'%np.median(np.log2(a*A)[300:1100,2200:2500]))
