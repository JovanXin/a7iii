# star series of many small photos, to see whether the memory grows with their number:  nights.py N
import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, synth
n=int(sys.argv[1]); d='syn/nights'; os.makedirs(d,exist_ok=True); s=synth.Night(1536,1024,n,focal=35.,stars=300)
for i in range(n):
    a=synth.sensor(s.frame(i),1.0,4000,3,np.random.default_rng(i)).astype(int); a[s.hot[:,0],s.hot[:,1]]+=(s.hot_v*(synth.WHITE-synth.BLACK)).astype(int)
    synth.write_arw('%s/DSC%05d.ARW'%(d,i+1),np.clip(a,0,15660).astype(np.uint16),synth.later(i*s.interval),30.,iso=1600,focal=35.)
print(n,'photos',sum(os.path.getsize(d+'/'+f) for f in os.listdir(d))//10**6,'MB')
