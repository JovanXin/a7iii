"""SteadyRange.mod: ON/OFF, options, refusals; and Sony's own second limit routine (0x638cf23c..0x638cf296) with each number."""
import json, os, struct, sys
from pathlib import Path
from unicorn import *
from unicorn.arm_const import *
H=Path(__file__).resolve().parent; raw=(H/'build/SteadyRange.mod').read_bytes(); sy=json.loads((H/'build/symbols.json').read_text())['symbols']
csz=struct.unpack_from('<I',raw,44)[0]; code=raw[68:68+csz]; B=0x50000000; END=B+0x1f000
BLK=bytes.fromhex('2521ff1e000000320830006 4c064f0000000c000000001000000f4013c050000000000000000320f'.replace(' ',''))   # as read from the running virtual camera
assert len(BLK)==0x28
sys.path.insert(0,str(H.parent/'mod_common')); from core_sim import CoreSim
hdr=struct.unpack_from('<III32sIIIIII',raw,0); assert hdr[3].split(b'\0')[0]==b'Steady Range' and hdr[9]==0
BSS,ON,OFF=hdr[6],hdr[7],hdr[8]; P1,P2=0x60000000,0x60010000; PA={0x35c6:P1,0x4614:P2}
class Cam:
    """The mod in place under the real loader; two pages of camera core memory behind /dev/mem mmap."""
    def __init__(s,blk=BLK,magic=b'ORIL',nomem=False,lose=False):
        u=s.u=Uc(UC_ARCH_ARM,UC_MODE_THUMB); u.mem_map(B,0x20000); u.mem_write(B,code); u.mem_map(P1,0x1000); u.mem_map(P2,0x1000)
        u.mem_write(P1+4,magic); s.init=bytes(range(256))*16; u.mem_write(P2,s.init); u.mem_write(P2+0xa9e,blk); s.first=s.page(); s.maps=0; s.w=[]
        def svc(u,i,_):
            if s.core.owns(u.reg_read(UC_ARM_REG_PC)): return s.core.svc(u)
            r=[u.reg_read(x) for x in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R4,UC_ARM_REG_R5)]; n=u.reg_read(UC_ARM_REG_R7); ret=0
            if n==5:
                ret=9
                if bytes(u.mem_read(r[0],8))==b'/dev/mem': assert r[1]&0x101000==0; ret=0xfffffff3 if nomem else 9
            elif n==192: assert r[1]==0x1000 and r[3]==1 and r[4]==9; ret=PA[r[5]]; s.maps+=1
            elif n==91: assert r[0] in PA.values(); s.maps-=1
            elif n==4: ret=r[2]
            elif n==144: ret=0 if s.core.mapped(r[0],r[1]) else 0xfffffff4
            elif n!=6: raise AssertionError(n)
            u.reg_write(UC_ARM_REG_R0,ret)
        u.hook_add(UC_HOOK_INTR,svc)
        def wr(u,t,a,n,v,_): s.w.append((a-P2,n,v))
        u.hook_add(UC_HOOK_MEM_WRITE,wr,begin=P1,end=P2+0xfff)
        if lose: u.hook_add(UC_HOOK_MEM_READ,lambda u,t,a,n,v,_:u.mem_write(P2+0xaba,struct.pack('<H',1340)),begin=P2+0xaba,end=P2+0xabb)
        s.core=CoreSim(u,END,B+0x1e000,'Steady Range',B,csz,BSS,ON,OFF,hdr[2])
    def page(s): return bytes(s.u.mem_read(P2,0x1000))
    def k(s): return struct.unpack_from('<H',s.page(),0xaba)[0]
    def opt(s,v): s.u.mem_write(B+(sy['__smod_bss']&~1),bytes([v]))
    def cfg(s): s.core.call_mod(sy['sr_cfg']&~1,2)
c=Cam(); c.opt(1); print('page says',c.core.press()); assert c.k()==2680
c.opt(2); c.cfg(); assert c.k()==8040
c.opt(7); c.cfg(); assert c.k()==2010
c.opt(2); c.cfg(); c.opt(0); c.cfg(); assert c.k()==2010
assert c.page()[:0xaba]+c.page()[0xabc:]==c.first[:0xaba]+c.first[0xabc:]
print('page says',c.core.press()); assert c.page()==c.first and c.maps==0 and all(a==0xaba and n==2 for a,n,_ in c.w); assert c.core.press()!='ERR'; print('ON, option, OFF, ON: ok')
for nm,kw in (('other firmware',dict(magic=b'XXXX')),('500 um changed',dict(blk=BLK[:0x1a]+b'\xf5'+BLK[0x1b:])),('unknown number',dict(blk=BLK[:0x1c]+b'\x3d'+BLK[0x1d:])),('no /dev/mem',dict(nomem=True)),('write lost',dict(lose=True))):
    c=Cam(**kw); c.opt(1); t=c.core.press(); assert t=='ERR',(nm,t); assert c.maps==0 and c.page()==c.first; assert nm=='write lost' or not c.w; print('refused, page ERR:',nm)
c=Cam(); c.opt(1); c.core.press(); c.u.mem_write(P2+0xa9e+0x26,b'\x33'); t=c.core.press(); assert t=='ERR' and c.k()==2680; print('OFF refused, list says:',c.core.name())
c.u.mem_write(P2+0xa9e+0x26,b'\x32'); t=c.core.press(); assert t!='ERR' and c.k()==1340 and c.core.name()=='Steady Range'; print('next press takes it out: ok')
av=Path(os.environ['AVCAM']).read_bytes()
def sony(f,k,photo,lens=65535):
    u=Uc(UC_ARCH_ARM,UC_MODE_THUMB);u.mem_map(0x638cf000,0x1000);u.mem_write(0x638cf000,av[0x638cf000-0x635c6000:][:0x1000])
    for p in (0x64613000,0x64614000,0x64753000,0x6475b000,0x64683000,0x64757000):u.mem_map(p,0x1000)
    g=0x647538b4;u.mem_write(g+0x7c88,struct.pack('<I',0x64614a9e));u.mem_write(g+0x4500,struct.pack('<I',0x64683a84))
    u.mem_write(0x64614a9e,BLK[:0x1c]+struct.pack('<H',k)+BLK[0x1e:]);u.mem_write(0x64613fbe,struct.pack('<H',f*16))
    for r,v in ((UC_ARM_REG_R3,lens),(UC_ARM_REG_R5,g),(UC_ARM_REG_R6,0x64613fbe),(UC_ARM_REG_R4,photo),(UC_ARM_REG_R9,lens),(UC_ARM_REG_R8,f*16),(UC_ARM_REG_R7,k)):u.reg_write(r,v)
    u.emu_start(0x638cf23c|1,0x638cf296,count=200);return u.reg_read(UC_ARM_REG_R2)
KS=(1340,2010,2680,8040)
print('mm   video um 1x/1.5x/2x/Max     photo um 1x/1.5x/2x/Max (second routine)')
for f in (12,16,20,24,28,35,50,70,85,135,200,400,600,1000,2000):
    v=[sony(f,k,0) for k in KS];p=[sony(f,k,1) for k in KS]
    assert max(v)<=500 and v==sorted(v) and p==sorted(p);assert all(p[i]==f*16*k>>12 for i,k in enumerate(KS));assert sony(f,8040,0,100)==min(100,v[3]);assert f<16 or v[3]==500;print(f,v,p)
assert sony(2086,8040,1)>65000 and sony(2100,8040,1)<1000;print('wraps round only above 2086 mm')
