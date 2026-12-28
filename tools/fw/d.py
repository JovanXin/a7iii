"""d.py LIB LO HI : Thumb disassembly with import names, file offsets"""
import sys, importlib.util, io, contextlib
SP="/Users/jovanxin/a7iii-lab"
sp=importlib.util.spec_from_file_location("reh",SP+"/tools/re.py"); a=sys.argv; sys.argv=["re.py"]
m=importlib.util.module_from_spec(sp)
try: sp.loader.exec_module(m)
except SystemExit: pass
sys.argv=a
L=m.Lib(SP+"/fw404/"+a[1])
print("ta",hex(getattr(L,"ta",0)))
r=L.dis(int(a[2],16),int(a[3],16))
if r is not None:
    for l in (r if isinstance(r,list) else str(r).splitlines()): print(str(l)[:150])
