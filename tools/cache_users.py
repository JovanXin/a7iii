"""Functions that take the address of the av-cam settings block and pass it on (copies / getters)."""
import sys, re, importlib.util
R="/Users/jovanxin/a7iii-lab/tools/re.py"
spec=importlib.util.spec_from_file_location("reh",R); reh=importlib.util.module_from_spec(spec); spec.loader.exec_module(reh)
from capstone import *
BASE=int(sys.argv[1],0); SIZE=int(sys.argv[2],0)
L=reh.Lib("/Users/jovanxin/a7iii-lab/fw404/av-cam.bin")
s,t=L.xrefs(); md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
names=["r0","r1","r2","r3","r4","r5","r6","r7","r8","sb","sl","fp","ip","sp","lr","pc"]
seen=set()
for site,tgt in sorted((int(a),int(b)) for a,b in zip(s,t) if BASE<=b<BASE+SIZE):
    hw=int(L.hw[(site-L.ta)//2]); reg=names[(hw&7)|((hw>>4)&8)]
    used=[]; passed=None
    for n,ins in enumerate(md.disasm(L.raw[L.off(site+2):L.off(site+2)+120],site+2)):
        op=ins.op_str
        if re.search(r"\["+reg+r"\b",op): used.append(ins.mnemonic); break
        if ins.mnemonic in("bl","blx") and reg in("r0","r1","r2","r3"): passed=(ins.address,op,reg); break
        if op.split(",")[0]==reg and not ins.mnemonic.startswith(("st","cm","ts","cb")): 
            passed=(ins.address,"redefined by "+ins.mnemonic+" "+op,reg); break
        if n>30: break
    if not used and passed: print(f"{site:#x} f {L.func(site):#x} +{tgt-BASE:#x} {passed}")
