"""padd.py LIB PARAMID : places where a UI ParamList gets (add) or is asked for (get) this parameter id: movw rX,#id shortly before a bl/blx"""
import sys; SP="/Users/jovanxin/a7iii-lab"
import importlib.util
sp=importlib.util.spec_from_file_location("reh",SP+"/tools/re.py"); lib,pid=sys.argv[1],int(sys.argv[2],16); sys.argv=["re.py"]
reh=importlib.util.module_from_spec(sp)
try: sp.loader.exec_module(reh)
except SystemExit: pass
import numpy as np
from capstone import *
L=reh.Lib(SP+"/fw404/"+lib); md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
hw=L.hw; hits=[]
i4,imm3,imm8,ii=pid>>12&15,pid>>8&7,pid&255,pid>>11&1
w0=0xf240|ii<<10|i4
idx=np.nonzero(hw[:-1]==w0)[0]
for i in idx:
    w1=int(hw[i+1])
    if (w1>>12&7)==imm3 and (w1&255)==imm8 and not w1&0x8000: hits.append((L.ta+2*int(i),w1>>8&15))
names=dict(L.plt)
for a,rd in hits:
    if rd not in (1,): continue
    o=L.off(a); c=list(md.disasm(L.raw[o:o+40],a)); call=""
    for x in c:
        if x.mnemonic in ("bl","blx") and x.op_str.startswith("#"):
            t=int(x.op_str[1:],16); call=names.get(t) or L.names.get(t) or hex(t); break
    print(hex(a),"f",hex(L.func(a) or 0),"->",call)
