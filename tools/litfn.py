"""litfn.py LIB VALUE.. : for each literal-pool hit of VALUE find the code that loads it and print the calls around it"""
import importlib.util, sys, io, contextlib, struct
SP="/Users/jovanxin/a7iii-lab"
sp=importlib.util.spec_from_file_location("reh",SP+"/tools/re.py"); argv=sys.argv; sys.argv=["re.py"]
m=importlib.util.module_from_spec(sp)
try: sp.loader.exec_module(m)
except SystemExit: pass
sys.argv=argv
L=m.Lib(SP+"/fw404/lib/"+argv[1]); b=open(SP+"/fw404/lib/"+argv[1],"rb").read()
ctx=int(argv[-1]) if argv[-1].startswith("+") else 14
for v in argv[2:]:
    if v.startswith("+"): continue
    val=int(v,16); k=struct.pack("<I",val); p=-1
    while True:
        p=b.find(k,p+1)
        if p<0: break
        if p%4: continue
        # thumb ldr literal: 0x48-0x4f imm8, or ldr.w f8df
        for q in range(max(0,p-4096)&~1,p,2):
            h=struct.unpack_from("<H",b,q)[0]
            hit=False
            if (h&0xF800)==0x4800: hit=((q+4)&~3)+(h&0xff)*4==p
            elif h==0xF8DF: hit=((q+4)&~3)+(struct.unpack_from("<H",b,q+2)[0]&0xfff)==p
            if hit:
                buf=io.StringIO()
                with contextlib.redirect_stdout(buf): r=L.dis(q-ctx*2,q+ctx*2+4)
                if not buf.getvalue(): buf.write("\n".join(map(str,r)) if isinstance(r,(list,tuple)) or hasattr(r,"__iter__") and not isinstance(r,str) else str(r))
                print(f"== {val:#x} pool {p:#x} used at {q:#x}"); print("\n".join(("> " if l.startswith(hex(q)) else "  ")+l[:128] for l in buf.getvalue().splitlines()))
