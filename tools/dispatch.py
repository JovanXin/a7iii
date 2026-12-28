"""Walk ObjCamera's message switch (libObj 0xafee9c) for given message ids with Unicorn and
report the case block each id reaches, plus the first calls made there."""
import sys, struct, json, importlib.util
from unicorn import *; from unicorn.arm_const import *
from capstone import *
R="/Users/jovanxin/a7iii-lab/tools/re.py"
spec=importlib.util.spec_from_file_location("reh",R); reh=importlib.util.module_from_spec(spec); spec.loader.exec_module(reh)
FW="/Users/jovanxin/a7iii-lab/fw404/"
raw=open(FW+"lib/libObj.so","rb").read()
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB)
OK={"movw","movs","mov","mov.w","adds","subs","add.w","sub.w","subw","addw","cmp","cmp.w","b","b.w","beq","beq.w","bne","bne.w","bhi","bhi.w","bls","bls.w","bgt","bgt.w","ble","ble.w","blt","blt.w","bge","bge.w","blo","blo.w","bhs","bhs.w","tbb","tbh","it","ite","nop"}
def walk(mid,start=0xafee9c,reg=UC_ARM_REG_R8):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB); size=(len(raw)+0xfff)&~0xfff
    uc.mem_map(0,size); uc.mem_write(0,raw); uc.mem_map(0x70000000,0x100000); uc.reg_write(UC_ARM_REG_SP,0x70080000)
    uc.reg_write(reg,mid); st={"stop":None,"n":0}
    def hk(u,a,s,_):
        st["n"]+=1
        ins=next(md.disasm(bytes(u.mem_read(a,4)),a,1),None)
        if ins is None or ins.mnemonic not in OK or st["n"]>200:
            st["stop"]=a; u.emu_stop()
    uc.hook_add(UC_HOOK_CODE,hk)
    try: uc.emu_start(start|1,0xffffffff)
    except UcError as e: st["err"]=str(e)
    return st["stop"]
plt=json.load(open(FW+"libObj_plt.json"))
def name(t):
    for k in (hex(t),str(t)):
        if k in plt: return plt[k]
    return ""
if __name__=="__main__":
    for x in sys.argv[1:]:
        m=int(x,0); s=walk(m); print(f"message {m:#x} -> case block {s and hex(s)}")
