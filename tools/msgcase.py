"""msgcase.py MSG... : follow the compare tree of the 'allowed now' check (libObj 0xb2a60c) for a message id; prints the case label it reaches."""
import sys,os
os.environ["FW_LIB"]="/Users/jovanxin/a7iii-lab/fw404/lib"
from capstone import *
from capstone.arm import *
from elftools.elf.elffile import ELFFile
import io
raw=open(os.environ["FW_LIB"]+"/libObj.so","rb").read(); e=ELFFile(io.BytesIO(raw)); t=e.get_section_by_name(".text"); a0,b=t["sh_addr"],t.data()
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB); md.detail=True
def run(msg):
    pc=0xb2a636; r={0:msg}; c=None
    for _ in range(400):
        i=next(md.disasm(b[pc-a0:pc-a0+4],pc)); o=i.operands; m=i.mnemonic
        nx=pc+i.size
        if m in("movw","mov.w","mov","movs"): 
            if o[1].type!=ARM_OP_IMM: return pc
            r[o[0].reg-ARM_REG_R0]=o[1].imm
        elif m in("adds","subs","add.w","sub.w") and len(o)==2: r[o[0].reg-ARM_REG_R0]+=o[1].imm*(1 if m[0]=="a" else -1)
        elif m in("adds","subs","add.w","sub.w") and len(o)==3 and o[2].type==ARM_OP_IMM and o[1].reg-ARM_REG_R0 in r: r[o[0].reg-ARM_REG_R0]=r[o[1].reg-ARM_REG_R0]+o[2].imm*(1 if m[0]=="a" else -1)
        elif m.startswith("cmp") and o[0].reg==ARM_REG_R0: c=(r[0], o[1].imm if o[1].type==ARM_OP_IMM else r[o[1].reg-ARM_REG_R0])
        elif m in("b","b.w"): nx=o[0].imm
        elif m[0]=="b" and m.split(".")[0] in("beq","bne","bhi","bls","blo","bhs","bgt","ble","blt","bge"):
            x,y=c; k=m.split(".")[0]
            if {"beq":x==y,"bne":x!=y,"bhi":x>y,"bls":x<=y,"blo":x<y,"bhs":x>=y,"bgt":x>y,"ble":x<=y,"blt":x<y,"bge":x>=y}[k]: nx=o[0].imm
        else: return pc
        pc=nx
    return None
if __name__=="__main__":
    for a in sys.argv[1:]:
        m=int(a,16); p=run(m); print(a,"->",hex(p) if p else p, "(not in the list: always allowed)" if p==0xb2dc42 else "")
