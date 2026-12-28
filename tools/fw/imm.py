"""imm.py VALUE.. : where libObj code loads a 16-bit constant with movw (any register)"""
import sys, numpy as np, importlib.util
raw=open("/Users/jovanxin/a7iii-lab/fw404/lib/libObj.so","rb").read(); lo,hi=0x107a10,0xd40000
h=np.frombuffer(raw[lo:hi],dtype="<u2").astype(np.int64); a=h[:-1]; b=h[1:]
SP="/Users/jovanxin/a7iii-lab"; sp=importlib.util.spec_from_file_location("reh",SP+"/tools/re.py"); av=sys.argv; sys.argv=["re.py"]
m=importlib.util.module_from_spec(sp)
try: sp.loader.exec_module(m)
except SystemExit: pass
L=m.Lib(SP+"/fw404/lib/libObj.so")
for v in av[1:]:
    v=int(v,16); w=((v>>12)&15)|(((v>>11)&1)<<10); i3=(v>>8)&7; i8=v&255
    ok=((a&0xfbf0)==0xf240)&(((a&0xf)|(a&0x400))==w)&(((b>>12)&7)==i3)&((b&0xff)==i8)&((b&0x8000)==0)
    # also mov.w immediates such as 0x320, 0x5b8 (rotated): T2 encoding i:imm3:a:bcdefgh
    out=[lo+int(i)*2 for i in np.nonzero(ok)[0]]
    print(hex(v),[(hex(x),"f",hex(L.func(x))) for x in out][:24])
