"""bt_in.py FN_LO FN_HI SITE... : branches from inside the function that land inside a 12-byte site; prints the 12 stock bytes"""
import sys, importlib.util, re
SP="/Users/jovanxin/a7iii-lab"
sp=importlib.util.spec_from_file_location("reh",SP+"/tools/re.py"); a=sys.argv; sys.argv=["re.py"]
m=importlib.util.module_from_spec(sp)
try: sp.loader.exec_module(m)
except SystemExit: pass
sys.argv=a
import io, contextlib
L=m.Lib(SP+"/fw404/lib/libObj.so"); buf=io.StringIO()
lo,hi=int(a[1],16),int(a[2],16)
with contextlib.redirect_stdout(buf): r=L.dis(lo,hi)
t=buf.getvalue() or (r if isinstance(r,str) else "\n".join(map(str,r or [])))
sites=[int(x,16) for x in a[3:]]; raw=open(SP+"/fw404/lib/libObj.so","rb").read()
br=[]
for l in t.splitlines():
    g=re.match(r"\s*(0x[0-9a-f]+):?\s+(b\S*|cbn?z|bl|blx)\s+(.*?)#(0x[0-9a-f]+)",l)
    if g: br.append((int(g[1],16),g[2],int(g[4],16)))
print(len(t.splitlines()),"lines",len(br),"branches")
for s in sites:
    print(hex(s),"mod 4 =",s%4,"stock",raw[s:s+12].hex()," inbound:",[(hex(x),k,hex(d)) for x,k,d in br if s<d<s+12])
