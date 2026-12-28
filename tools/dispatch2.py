import sys; sys.path.insert(0,"/Users/jovanxin/a7iii-lab/tools")
import dispatch as d
from unicorn import *; from unicorn.arm_const import *
def walk(mid,start,cat=0x3100):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB); size=(len(d.raw)+0xfff)&~0xfff
    uc.mem_map(0,size); uc.mem_write(0,d.raw); uc.mem_map(0x70000000,0x100000); uc.reg_write(UC_ARM_REG_SP,0x70080000)
    uc.reg_write(UC_ARM_REG_R6,mid); uc.reg_write(UC_ARM_REG_R8,cat)
    st={"stop":None,"n":0}
    def hk(u,a,s,_):
        st["n"]+=1
        ins=next(d.md.disasm(bytes(u.mem_read(a,4)),a,1),None)
        if ins is None or ins.mnemonic not in d.OK or st["n"]>300: st["stop"]=a; u.emu_stop()
    uc.hook_add(UC_HOOK_CODE,hk)
    try: uc.emu_start(start|1,0xffffffff)
    except UcError as e: st["err"]=str(e)
    return st["stop"]
if __name__=="__main__":
    start=int(sys.argv[1],0)
    for x in sys.argv[2:]:
        m=int(x,0); s=walk(m,start); print(f"{m:#x} -> {s and hex(s)}")
