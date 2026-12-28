"""Disassemble a range into memory and grep with context. xdis.py LO HI REGEX [ctx]"""
import importlib.util, sys, re as R, io, contextlib
SP="/Users/jovanxin/a7iii-lab"
sp=importlib.util.spec_from_file_location("reh",SP+"/tools/re.py"); argv=sys.argv; sys.argv=["re.py"]
m=importlib.util.module_from_spec(sp)
try: sp.loader.exec_module(m)
except SystemExit: pass
sys.argv=argv
import os
lib=os.environ.get("LIB","av-cam.bin")
L=m.Lib(SP+"/fw404/"+lib)
lo,hi=int(sys.argv[1],16),int(sys.argv[2],16); ctx=int(sys.argv[4]) if len(sys.argv)>4 else 6
buf=io.StringIO()
with contextlib.redirect_stdout(buf):
    r=L.dis(lo,hi)
t=buf.getvalue()
lines=t.splitlines() if t else (r if isinstance(r,list) else str(r).splitlines())
hits=[i for i,l in enumerate(lines) if R.search(sys.argv[3],str(l))]
last=-1
for i in hits:
    a=max(i-ctx,last+1); 
    if a>last+1: print("   ...")
    for j in range(a,min(i+ctx+1,len(lines))):
        if j>last: print((">" if j in hits else " ")+str(lines[j])[:150])
    last=max(last,min(i+ctx,len(lines)-1))
print(len(hits),"hits of",len(lines))
