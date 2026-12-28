"""Which code reads fields of a fixed-address structure: structuse.py BASE SIZE [field...]"""
import sys, re, importlib.util
R="/Users/jovanxin/a7iii-lab/tools/re.py"
spec=importlib.util.spec_from_file_location("reh",R); reh=importlib.util.module_from_spec(spec); spec.loader.exec_module(reh)
from capstone import *
BASE=int(sys.argv[1],0); SIZE=int(sys.argv[2],0); F={int(x,0) for x in sys.argv[3:]}
L=reh.Lib("/Users/jovanxin/a7iii-lab/fw404/av-cam.bin")
s,t=L.xrefs(); md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
names=["r0","r1","r2","r3","r4","r5","r6","r7","r8","sb","sl","fp","ip","sp","lr","pc"]
acc={}
for site,tgt in sorted((int(a),int(b)) for a,b in zip(s,t) if BASE<=b<BASE+SIZE):
    hw=int(L.hw[(site-L.ta)//2]); live={names[(hw&7)|((hw>>4)&8)]:tgt-BASE}
    for n,ins in enumerate(md.disasm(L.raw[L.off(site+2):L.off(site+2)+240],site+2)):
        op=ins.op_str; m=re.match(r"(\w+)(?:, (\w+))?, \[(\w+)(?:, #(-?0x[0-9a-f]+|-?\d+))?\]",op)
        if ins.mnemonic[:3] in("ldr","str") and m and m[3] in live:
            acc.setdefault(live[m[3]]+(int(m[4],0) if m[4] else 0),[]).append((ins.mnemonic,ins.address))
            if ins.mnemonic.startswith("ldr") and m[1] in live: del live[m[1]]
        elif ins.mnemonic in("bl","blx"):
            for r in("r0","r1","r2","r3"):
                if r in live: acc.setdefault("passed",[]).append((f"{r}=+{live[r]:#x} -> {op}",ins.address)); del live[r]
        elif not ins.mnemonic.startswith(("cm","ts","st","cb","push","b")) and op.split(",")[0] in live: del live[op.split(",")[0]]
        if not live or n>70 or ins.mnemonic=="bx" or (ins.mnemonic.startswith("pop") and "pc" in op): break
for k in sorted(acc,key=lambda x:(isinstance(x,str),x)):
    if F and k not in F: continue
    lab=k if isinstance(k,str) else f"+{k:#x}"
    print(lab,[f"{m} {a:#x}(f {L.func(a):#x})" for m,a in acc[k]][:10])
