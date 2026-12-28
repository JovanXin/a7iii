import sys, importlib.util
SP="/Users/jovanxin/a7iii-lab"
sp=importlib.util.spec_from_file_location("reh",SP+"/tools/re.py"); a=sys.argv; sys.argv=["re.py"]
m=importlib.util.module_from_spec(sp)
try: sp.loader.exec_module(m)
except SystemExit: pass
sys.argv=a
L=m.Lib(SP+"/fw404/lib/libObj.so")
for x in a[1:]: print(x, hex(L.func(int(x,16))))
