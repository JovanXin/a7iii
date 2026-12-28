"""fstart.py ADDR.. : nearest push at or before ADDR in libObj, and all bl callers of it"""
import sys; sys.argv=[sys.argv[0]]+sys.argv[1:]
sys.path.insert(0,"/private/tmp/claude-501/s/658422414494/scratchpad/incam")
import callers_near as C, struct
allbl=None
for a in sys.argv[1:]:
    a=int(a,16); o=a-C.a0
    for k in range(o,o-0x4000,-2):
        h,=struct.unpack_from("<H",C.b,k); h2,=struct.unpack_from("<H",C.b,k+2)
        if (h&0xFF00)==0xB500 or (h==0xE92D and h2&0x4000): break
    s=C.a0+k
    if allbl is None: allbl=list(C.bls())
    print(hex(a),"in",hex(s),"called from",[hex(x) for x,d in allbl if d==s])
