"""Every Thumb ldr/ldrb/ldrh whose immediate offset equals one of the given values, in av-cam code. offs.py off [off..]"""
import sys, re, importlib.util, numpy as np
R="/Users/jovanxin/a7iii-lab/tools/re.py"
spec=importlib.util.spec_from_file_location("reh",R); reh=importlib.util.module_from_spec(spec); spec.loader.exec_module(reh)
L=reh.Lib("/Users/jovanxin/a7iii-lab/fw404/av-cam.bin")
h=L.hw.astype(np.uint32); end=(0x64000000-L.ta)//2
want={int(a,0) for a in sys.argv[1:]}
# T3 wide loads: ldrb.w f890, ldrh.w f8b0, ldr.w f8d0, ldrsb f990, ldrsh f9b0; stores f880/f8a0/f8c0
kinds={0xf890:"ldrb",0xf8b0:"ldrh",0xf8d0:"ldr",0xf990:"ldrsb",0xf9b0:"ldrsh",0xf880:"strb",0xf8a0:"strh",0xf8c0:"str"}
for w in sorted(want):
    out=[]
    for k,n in kinds.items():
        i=np.nonzero(((h[:end-1]&0xfff0)==k)&((h[1:end]&0xfff)==w))[0]
        for x in i:
            rn=int(h[x])&15; va=L.ta+int(x)*2
            if rn==15 or rn==13: continue
            out.append((va,n,rn))
    out.sort()
    print(f"+{w:#x}: {len(out)}")
    for va,n,rn in out[:60]: print(f"   {va:#x} f {L.func(va):#x} {n} [r{rn}]")
