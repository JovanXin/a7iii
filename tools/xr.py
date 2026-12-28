"""PC-relative + literal references to av-cam (or lib) data.  xr.py [-l LIB] LO[-HI] ..."""
import importlib.util, sys, os
SP="/Users/jovanxin/a7iii-lab"
sp=importlib.util.spec_from_file_location("reh",SP+"/tools/re.py"); 
argv=sys.argv; sys.argv=["re.py"]
reh=importlib.util.module_from_spec(sp)
try: sp.loader.exec_module(reh)
except SystemExit: pass
sys.argv=argv
a=sys.argv[1:]; lib="av-cam.bin"
if a[:1]==["-l"]: lib=a[1]; a=a[2:]
L=reh.Lib(SP+"/fw404/"+lib); S,T=L.xrefs()
names={}
if lib=="av-cam.bin" and os.path.exists(SP+"/fw404/vars.tsv"):
    for l in open(SP+"/fw404/vars.tsv"): x=l.split("\t"); names[int(x[0],16)]=x[2]
for r in a:
    lo,_,hi=r.partition("-"); lo=int(lo,16); hi=int(hi,16) if hi else lo
    m=(T>=lo)&(T<=hi); rows=sorted(zip(T[m].tolist(),S[m].tolist()))
    print("==",r,names.get(lo,""))
    for t,s in rows[:60]: print("  ",hex(t),names.get(t,""),"<-",hex(s),"f",hex(L.func(s) or 0))
