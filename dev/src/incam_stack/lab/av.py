import sys,struct,importlib.util
SP="/Users/jovanxin/a7iii-lab"
argv=sys.argv; sys.argv=["re.py"]
sp=importlib.util.spec_from_file_location("reh",SP+"/tools/re.py"); reh=importlib.util.module_from_spec(sp)
try: sp.loader.exec_module(reh)
except SystemExit: pass
sys.argv=argv
L=reh.Lib(SP+"/fw404/av-cam.bin"); B=0x635C6000
def u8(a): return L.raw[a-B]
def u16(a): return struct.unpack_from("<H",L.raw,a-B)[0]
def u32(a): return struct.unpack_from("<I",L.raw,a-B)[0] if B<=a<B+len(L.raw)-3 else None
def cs(a):
    if a is None or not (B<=a<B+len(L.raw)): return None
    e=L.raw.find(b"\0",a-B,a-B+200); return L.raw[a-B:e].decode("latin1")
def tbh(tab,n): return [tab+2*u16(tab+2*i) for i in range(n)]
def tbb(tab,n): return [tab+2*u8(tab+i) for i in range(n)]
