import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-mods/tools/stack/tests'))
import numpy as np, cv2, synth
from stackphotos import sets, trails, color
from stackphotos.talk import Talk
n=synth.Night(1200,800,24,focal=85); g=cv2.resize(1-n.ground[...,0],(600,400),interpolation=cv2.INTER_AREA)
for k,x in (('raw','dng'),('jpg','JPG')):
    s=sets.read_all(sets.gather(['syn/nightset1_%s/DSC00001.%s..DSC00025'%(k,x)])[0],Talk(True))
    for name,gr in (('average','average'),('photo',s[24])):
        r=trails.trails(s[:24],Talk(True),ground=gr); m=r['sky']
        if m is None: print(k,name,'no mask'); continue
        wrong=np.abs(m-g)>.5; print(k,name,'mask wrong at %.3f %% of the picture; land taken for sky %.3f %%, sky for land %.3f %%'%(100*wrong.mean(),100*(wrong&(g<.5)).mean(),100*(wrong&(g>=.5)).mean()))
        im=color.develop(np.clip(r['image'],0,1),r['series'].cam,'srgb',8) if r['series'].cam is not None else color.code_only(r['image'],r['series'].code,8)
        cv2.imwrite('out/sky1-%s-%s.jpg'%(k,name),im[...,::-1])
