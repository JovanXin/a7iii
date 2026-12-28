import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-mods/tools/stack/tests'))
import synth, numpy as np
from test_auto import Card
# a longer night, 24 photos, raw and JPEG, plus one photo of the land taken at dusk
for k in ('raw','jpg'):
    c=Card('syn/nightset1_'+k,1); n=synth.Night(1200,800,24,focal=85)
    for i in range(24):
        c.shoot('n',n.frame(i)*4 if k=='jpg' else None,shutter=30,pause=2,raw=None if k=='jpg' else n.raw(i,3000),jpg=k=='jpg')
    dusk=n.land*12*n.ground+np.array([.25,.3,.45],np.float32)*(1-n.ground)
    c.shoot('dusk',dusk,shutter=1/4,jpg=k=='jpg')
