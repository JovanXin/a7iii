"""Who reads / writes offsets of the av-cam settings cache (0x645ff774)? cache_rw.py off [off..]"""
import sys, re; sys.path.insert(0, "/Users/jovanxin/a7iii-lab/tools")
sys.argv0=sys.argv; import importlib.util
spec=importlib.util.spec_from_file_location("reh","/Users/jovanxin/a7iii-lab/tools/re.py")
# avoid shadowing stdlib re
sys.path.pop(0); reh=importlib.util.module_from_spec(spec); spec.loader.exec_module(reh)
from capstone import *; import pickle, os
BASE=0x645ff774; L=reh.Lib("/Users/jovanxin/a7iii-lab/fw404/av-cam.bin")
pk="/Users/jovanxin/a7iii-lab/fw404/cache_rw.pkl"
if os.path.exists(pk): acc=pickle.load(open(pk,"rb"))
else:
    s,t=L.xrefs(); md=Cs(CS_ARCH_ARM,CS_MODE_THUMB); acc={}
    sel=[(int(a),int(b)) for a,b in zip(s,t) if BASE<=b<BASE+0xc00]
    print("base refs",len(sel),file=sys.stderr)
    for site,tgt in sel:
        hw=int(L.hw[(site-L.ta)//2]); reg=(hw&7)|((hw>>4)&8); regs={md.reg_name(0) or None}
        name=["r0","r1","r2","r3","r4","r5","r6","r7","r8","sb","sl","fp","ip","sp","lr","pc"][reg]; live={name:tgt-BASE}; n=0
        for ins in md.disasm(L.raw[L.off(site+2):L.off(site+2)+400],site+2):
            n+=1; op=ins.op_str; m=re.match(r"(\w+)(?:, (\w+))?, \[(\w+)(?:, #(-?0x[0-9a-f]+|-?\d+))?\](!)?",op)
            if ins.mnemonic[:3] in("ldr","str") and m and m[3] in live:
                off=live[m[3]]+(int(m[4],0) if m[4] else 0)
                acc.setdefault(off,[]).append((ins.mnemonic,ins.address))
                if ins.mnemonic.startswith("ldr") and m[1] in live: del live[m[1]]; 
            else:
                a=re.match(r"(\w+), (\w+), #(0x[0-9a-f]+|\d+)$",op); b=re.match(r"(\w+), (\w+)$",op); d=op.split(",")[0]
                if ins.mnemonic in("add.w","adds","add","addw") and a and a[2] in live: live[a[1]]=live[a[2]]+int(a[3],0)
                elif ins.mnemonic=="mov" and b and b[2] in live: live[b[1]]=live[b[2]]
                elif ins.mnemonic[:2] not in("cm","ts","st","b.","cb") and d in live and not ins.mnemonic.startswith("push"): del live[d]
            if ins.mnemonic in("pop","pop.w","bx","b","b.w") and (ins.mnemonic!="b"and ins.mnemonic!="b.w") and "pc" in op or not live or n>150: break
    pickle.dump(acc,open(pk,"wb"))
for a in sys.argv[1:]:
    lo,_,hi=a.partition("-"); lo=int(lo,0); hi=int(hi,0) if hi else lo
    for o in range(lo,hi+1):
        if o in acc:
            r=[f"{x[1]:#x}(f {L.func(x[1]):#x})" for x in acc[o] if x[0].startswith("ld")]; w=[f"{x[1]:#x}(f {L.func(x[1]):#x})" for x in acc[o] if x[0].startswith("st")]
            print(f"+{o:#x}: READ {len(r)} {r[:8]}\n        WRITE {len(w)} {w[:6]}")
