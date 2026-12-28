"""callers1.py TARGET.. : Thumb bl / b.w callers of a libObj function"""
import sys, struct, numpy as np
raw=open("/Users/jovanxin/a7iii-lab/fw404/lib/libObj.so","rb").read()
lo,hi=0x107a10,0xd40000
h=np.frombuffer(raw[lo:hi],dtype="<u2").astype(np.int64); a=h[:-1]; b=h[1:]
i=np.nonzero(((a&0xf800)==0xf000)&((b&0xd000)==0xd000))[0]
s=(a[i]>>10)&1; j1=(b[i]>>13)&1; j2=(b[i]>>11)&1
i1=1-(j1^s); i2=1-(j2^s)
off=(s<<24)|(i1<<23)|(i2<<22)|((a[i]&0x3ff)<<12)|((b[i]&0x7ff)<<1)
off=np.where(s==1,off-(1<<25),off); src=lo+i*2; dst=src+4+off
for t in sys.argv[1:]:
    t=int(t,16); print(hex(t),[hex(int(x)) for x in src[dst==t]][:40])
