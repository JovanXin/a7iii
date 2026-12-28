"""Functions in av-cam that compare with / load given 16-bit constants: immuse.py V [V..]"""
import sys, importlib.util, numpy as np
R="/Users/jovanxin/a7iii-lab/tools/re.py"
spec=importlib.util.spec_from_file_location("reh",R); reh=importlib.util.module_from_spec(spec); spec.loader.exec_module(reh)
L=reh.Lib("/Users/jovanxin/a7iii-lab/fw404/av-cam.bin")
h=L.hw.astype(np.uint32); a=h[:-1]; b=h[1:]; end=(0x64000000-L.ta)//2
val=((a&15)<<12)|(((a>>10)&1)<<11)|(((b>>12)&7)<<8)|(b&0xff)
mv=((a&0xFBF0)==0xF240)&((b&0x8000)==0)
by={}
for v in sys.argv[1:]:
    V=int(v,0)
    for x in np.nonzero(mv&(val==V))[0]:
        if x<end: by.setdefault(L.func(L.ta+int(x)*2),{}).setdefault(V,[]).append(L.ta+int(x)*2)
for f in sorted(by): print(hex(f),{hex(k):[hex(x) for x in y][:3] for k,y in sorted(by[f].items())})
