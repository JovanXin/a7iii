import sys,os,shutil; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, synth
from stackphotos import color
from test_auto import Card, shake, W, H
d=os.path.expanduser("~/a7iii-lab/stack/syn/Fotos März ü & Co's"); shutil.rmtree(d,ignore_errors=True); c=Card(d,1); rng=np.random.default_rng(1)
big=[synth.scene(2*W,2*H,k) for k in range(3)]
def pair(group,v,ev=0,**kw):
    t=c.t; c.shoot(group,v,ev,**kw); c.n-=1; c.t=t; c.shoot(group,v,ev,jpg=True,**kw)
for i in range(8): pair('hand',synth.moved(big[0],shake(rng),W,H),pause=.3)
c.t+=100
for i in range(3): pair('bracket',synth.moved(big[1]*.5,shake(rng),W,H),(0,-2,2)[i],pause=.3)
c.t+=100
v=synth.moved(big[2],np.eye(3),W,H)
for i in range(30):
    if i==11: c.n+=1; c.t+=5; continue
    c.shoot('lapse',v*(1+.05*rng.normal()),jpg=True,pause=5-1/60)
c.t+=100
L=synth.depth_scene(W,H,4)
for i in range(9):
    if i==4: c.n+=1; c.t+=3; continue
    c.shoot('focus',synth.depth_view(L,i/8,14.0),pause=3,shutter=.1)
os.unlink(d+'/DSC00004.dng'); os.unlink(d+'/DSC00006.JPG'); print(len(os.listdir(d)),'files')
