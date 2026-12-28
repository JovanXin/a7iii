"""av-cam.bin helpers (read only)."""
import struct, re, sys
import numpy as np
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_ARM
P='/Users/jovanxin/a7iii-lab/fw404/av-cam.bin'
B=open(P,'rb').read(); BASE=0x635C6000
W16=np.frombuffer(B[:len(B)&~1],dtype='<u2')
W32=np.frombuffer(B[:len(B)&~3],dtype='<u4')
def off(va): return va-BASE
def u32(va): return struct.unpack_from('<I',B,va-BASE)[0]
def cstr(va,n=80):
    o=va-BASE
    if not (0<=o<len(B)): return None
    e=B.find(b'\0',o,o+n); s=B[o:e if e>=0 else o+n]
    return s.decode('latin1') if s and all(32<=c<127 or c in(10,9,13) for c in s) else None
def find_str(s):
    b=s.encode(); r=[]; i=B.find(b)
    while i>=0: r.append(BASE+i); i=B.find(b,i+1)
    return r
_mw=None
def movpairs():
    """All Thumb-2 movw rd,#lo followed (within 8 halfwords) by movt rd,#hi -> list of (va_of_movw, rd, value)"""
    global _mw
    if _mw is not None: return _mw
    h=W16; n=len(h)
    a=h[:-1].astype(np.uint32); b=h[1:].astype(np.uint32)
    ismovw=((a&0xfbf0)==0xf240)&((b&0x8000)==0)
    ismovt=((a&0xfbf0)==0xf2c0)&((b&0x8000)==0)
    imm=((a&0xf)<<12)|(((a>>10)&1)<<11)|(((b>>12)&7)<<8)|(b&0xff)
    rd=(b>>8)&0xf
    wi=np.nonzero(ismovw)[0]
    out=[]
    for d in range(2,20):
        j=wi+d; ok=j<len(a); w=wi[ok]; j=j[ok]
        m=ismovt[j]&(rd[j]==rd[w])
        for x,y in zip(w[m],j[m]): out.append((BASE+int(x)*2,int(rd[x]),int((imm[y]<<16)|imm[x])))
    _mw=out
    return out
def refs(lo,hi=None):
    hi=hi or lo+1
    r=[]
    for o in np.nonzero((W32>=lo)&(W32<hi))[0]: r.append(('lit',BASE+int(o)*4,int(W32[o])))
    for va,rd,v in movpairs():
        if lo<=v<hi: r.append(('mov',va,v))
    return r
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB); md.skipdata=True
def dis(lo,hi,arm=False):
    m=Cs(CS_ARCH_ARM,CS_MODE_ARM) if arm else md
    lo&=~1
    for i in m.disasm(B[lo-BASE:hi-BASE],lo):
        ex=''
        if i.mnemonic.startswith('ldr') and '[pc' in i.op_str:
            try:
                im=int(i.op_str.split('#')[1].rstrip(']'),0) if '#' in i.op_str else 0
                a=((i.address+4)&~3)+im; v=u32(a); s=cstr(v)
                ex=f'   ; [{a:#x}]={v:#010x}'+(f' "{s[:60]}"' if s and len(s)>3 else '')
            except Exception: pass
        elif i.mnemonic in('adr','adr.w'):
            try:
                a=((i.address+4)&~3)+int(i.op_str.split('#')[1],0); s=cstr(a); ex=f'   ; {a:#x}'+(f' "{s[:60]}"' if s and len(s)>3 else '')
            except Exception: pass
        print(f'{i.address:08x}: {i.bytes.hex():<9} {i.mnemonic:<9} {i.op_str}{ex}')

def disp(lo,hi):
    """disassemble resolving 'ldr rX,[pc]; add rX,pc' (PIC) values"""
    lo&=~1; reg={}
    m=Cs(CS_ARCH_ARM,CS_MODE_THUMB); m.skipdata=True
    for i in m.disasm(B[lo-BASE:hi-BASE],lo):
        ex=''; mn=i.mnemonic; op=i.op_str
        try:
            if mn.startswith('ldr') and '[pc' in op and not mn.startswith(('ldrb','ldrh')):
                rd=op.split(',')[0]; im=int(op.split('#')[1].rstrip(']'),0) if '#' in op else 0
                a=((i.address+4)&~3)+im; v=u32(a); reg[rd]=v; ex=f'   ; [{a:#x}]={v:#010x}'
            elif mn in('add','add.w') and op.endswith(', pc'):
                rd=op.split(',')[0]
                if rd in reg:
                    t=(reg[rd]+i.address+4)&0xffffffff; reg[rd]=t; s=cstr(t); ex=f'   ; ={t:#010x}'+(f' "{s[:70]}"' if s and len(s)>2 else (f' ->{u32(t):#010x}' if BASE<=t<BASE+len(B)-4 else ''))
            elif mn in('bl','blx') and op.startswith('#'):
                ex=''
        except Exception as e: pass
        print(f'{i.address:08x}: {i.bytes.hex():<9} {mn:<9} {op}{ex}')
