"""Small Thumb-2 reverse-engineering helper for the 4.04 libraries.
re.py lib str  REGEX          -> strings matching, with code references
re.py lib dis  ADDR [N|END]   -> disassemble (call targets named via PLT/dynsym, literals and strings resolved)
re.py lib call NAME_REGEX     -> functions/PLT names matching + callers
re.py lib func ADDR           -> start of the function holding ADDR
re.py lib imm  VALUE          -> code loading a 32-bit constant (movw/movt or literal) or 16-bit movw"""
import sys, struct, re, json, subprocess, os
import numpy as np
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
class Lib:
    def __init__(s, path):
        s.path=path; s.raw=open(path,"rb").read(); s._bl=None; s._xr=None; s._ab=None
        if path.endswith(".bin"):
            s.segs=[(0x635C6000,0,len(s.raw))]; s.ta,s.to,s.tn=0x635C6000,0,len(s.raw)
            s.hw=np.frombuffer(s.raw[:len(s.raw)&~1],dtype='<u2'); s.names={}; s.plt={}; return
        f=open(path,"rb"); s.e=ELFFile(f)
        s.segs=[(p['p_vaddr'],p['p_offset'],p['p_filesz']) for p in s.e.iter_segments() if p['p_type']=='PT_LOAD']
        t=s.e.get_section_by_name(".text"); s.ta,s.to,s.tn=t['sh_addr'],t['sh_offset'],t['sh_size']
        s.hw=np.frombuffer(s.raw[s.to:s.to+(s.tn&~1)],dtype='<u2')
        s.names={}
        for x in s.e.get_section_by_name(".dynsym").iter_symbols():
            if x['st_shndx']!='SHN_UNDEF' and x['st_value']: s.names[x['st_value']&~1]=x.name
        pj=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(path))),os.path.basename(path)[:-3]+"_plt.json")
        s.plt={int(k,16):v for k,v in json.load(open(pj)).items()} if os.path.exists(pj) else {}
        s._bl=None; s._xr=None
    def off(s,va):
        for a,o,n in s.segs:
            if a<=va<a+n: return va-a+o
        return None
    def u32(s,va):
        o=s.off(va); return struct.unpack_from("<I",s.raw,o)[0] if o is not None and o+4<=len(s.raw) else None
    def cstr(s,va,mx=110):
        o=s.off(va)
        if o is None: return None
        e=s.raw.find(b"\0",o,o+mx+1); b=s.raw[o:e if e>=0 else o+mx]
        return b.decode("latin1") if len(b)>=3 and all(9<=c<127 or c>=0xa0 for c in b) else None
    def bls(s):
        """all BL/BLX targets: arrays (site, target)"""
        if s._bl is None:
            h=s.hw; i=np.nonzero((h[:-1]&0xF800)==0xF000)[0]; h1=h[i].astype(np.int64); h2=h[i+1].astype(np.int64)
            ok=((h2&0xD000)==0xD000)|((h2&0xD001)==0xC000); i,h1,h2=i[ok],h1[ok],h2[ok]
            S=(h1>>10)&1; J1=(h2>>13)&1; J2=(h2>>11)&1; I1=1-(J1^S); I2=1-(J2^S)
            imm=(S<<24)|(I1<<23)|(I2<<22)|((h1&0x3ff)<<12)|((h2&0x7ff)<<1); imm=np.where(S==1,imm-(1<<25),imm)
            pc=s.ta+i*2+4; x=(h2&0x1000)==0; tgt=np.where(x,(pc&~3)+(imm&~3),pc+imm); s._bl=(s.ta+i*2,tgt)
        return s._bl
    def xrefs(s):
        """PC-relative data references: ldr Rt,[pc,#] ; add Rt,pc -> arrays (add_site,target)"""
        if s._xr is None:
            h=s.hw; N=len(h); sites=[];tg=[]
            i1=np.nonzero((h&0xF800)==0x4800)[0]; rt1=(h[i1]>>8)&7; lit1=((s.ta+i1*2+4)&~3)+(h[i1]&0xff).astype(np.int64)*4
            i2=np.nonzero(h[:-1]==0xF8DF)[0]; rt2=(h[i2+1]>>12)&15; lit2=((s.ta+i2*2+4)&~3)+(h[i2+1]&0xfff).astype(np.int64)
            for idx,rt,lit,ln in ((i1,rt1,lit1,1),(i2,rt2,lit2,2)):
                lo=((lit-s.ta)//2).astype(np.int64); ok=(lo>=0)&(lo+1<N); idx,rt,lo=idx[ok],rt[ok].astype(np.int64),lo[ok]
                val=h[lo].astype(np.int64)|(h[lo+1].astype(np.int64)<<16)
                add=0x4478|(rt&7)|((rt&8)<<4); done=np.zeros(len(idx),bool)
                for d in range(ln,ln+24):
                    j=idx+d; m=(~done)&(j<N); m[m]=h[j[m]]==add[m]
                    if m.any():
                        a=s.ta+j[m]*2; sites.append(a); tg.append((a+4+val[m])&0xffffffff); done|=m
            s._xr=(np.concatenate(sites),np.concatenate(tg))
        return s._xr
    def absrefs(s,lo,hi):
        """absolute references to [lo,hi): literal words and movw/movt pairs"""
        h=s.hw; w=h[:-1].astype(np.uint32)|(h[1:].astype(np.uint32)<<16); i=np.nonzero((w>=lo)&(w<hi))[0]
        out=[(s.ta+int(x)*2,int(w[x]),"lit") for x in i if x%2==0]
        m=np.nonzero(((h[:-3]&0xFBF0)==0xF240)&((h[2:-1]&0xFBF0)==0xF2C0)&((h[1:-2]&0x8000)==0)&((h[3:]&0x8000)==0))[0]
        g=lambda a,b:((a&15)<<12)|(((a>>10)&1)<<11)|(((b>>12)&7)<<8)|(b&0xff)
        a=h.astype(np.int64); v=g(a[m],a[m+1])|(g(a[m+2],a[m+3])<<16); k=(v>=lo)&(v<hi)
        out+=[(s.ta+int(x)*2,int(y),"movw/t") for x,y in zip(m[k],v[k])]
        return out
    def func(s,va):
        h=s.hw; i=(va-s.ta)//2
        while i>0:
            w=int(h[i])
            if w==0xE92D and int(h[i+1])&0x4000: return s.ta+i*2
            if (w&0xFF00)==0xB500: return s.ta+i*2
            i-=1
        return s.ta
    def nm(s,t):
        t&=~1; n=s.plt.get(t) or s.names.get(t)
        return subprocess.run(["c++filt",n],capture_output=True,text=True).stdout.strip()[:120] if n else None
    def dis(s,va,end=None,n=60):
        md=Cs(CS_ARCH_ARM,CS_MODE_THUMB); va&=~1; o=s.off(va); size=(end-va) if end else n*4; lit={}; cnt=0; out=[]
        for ins in md.disasm(s.raw[o:o+size],va):
            c=""; ops=ins.op_str
            m=re.match(r"(\w+), \[pc, #(0x[0-9a-f]+|\d+)\]",ops)
            if ins.mnemonic.startswith("ldr") and m:
                v=s.u32(((ins.address+4)&~3)+int(m[2],0)); lit[m[1]]=v; c=f"= {v:#x}" if v is not None else ""
            elif ins.mnemonic=="add" and ops.endswith(", pc"):
                r=ops.split(",")[0]
                if lit.get(r) is not None:
                    t=(ins.address+4+lit[r])&0xffffffff; q=s.cstr(t); u=s.u32(t); c=f"-> {t:#x} "+(repr(q) if q else (s.nm(t) or (f"[{u:#x}]" if u is not None else "")))
            elif ins.mnemonic in("bl","blx") and ops.startswith("#"):
                c="; "+(s.nm(int(ops[1:],0)) or "")
            out.append(f"{ins.address:#x}: {ins.mnemonic:7s} {ops:34s} {c}"); cnt+=1
            if not end and cnt>=n: break
        return "\n".join(out)
if __name__=="__main__":
    L=Lib(sys.argv[1]); c=sys.argv[2]; a=sys.argv[3:]
    if c=="str":
        rx=re.compile(a[0].encode()); s_,t_=L.xrefs(); lim=int(a[1]) if len(a)>1 else 40; k=0
        for m in re.finditer(rb"[\x09\x0a\x20-\x7e]{4,}",L.raw):
            if not rx.search(m.group()): continue
            va=[x+m.start()-o for x,o,n in L.segs if o<=m.start()<o+n]
            if not va: continue
            r=s_[(t_>=va[0])&(t_<va[0]+len(m.group()))]
            print(hex(va[0]),m.group()[:110].decode(),"<-",[f"{int(x):#x}(f {L.func(int(x)):#x})" for x in r[:6]]); k+=1
            if k>=lim: break
    elif c=="dis": print(L.dis(int(a[0],0),int(a[1],0) if len(a)>1 and int(a[1],0)>0x1000 else None,int(a[1],0) if len(a)>1 else 60))
    elif c=="func": print(hex(L.func(int(a[0],0))))
    elif c=="abs":
        lo=int(a[0],0); hi=int(a[1],0) if len(a)>1 else lo+4
        for x,y,k in L.absrefs(lo,hi)[:60]: print(hex(x),hex(y),k,"f",hex(L.func(x)))
    elif c=="call":
        rx=re.compile(a[0]); s_,t_=L.bls(); lim=int(a[1]) if len(a)>1 else 12
        for d in (L.plt,L.names):
            for k,v in d.items():
                if rx.search(v):
                    r=s_[(t_&~1)==k]; print(hex(k),v[:110],len(r),[f"{int(x):#x}(f {L.func(int(x)):#x})" for x in r[:lim]])
    elif c=="to":
        s_,t_=L.bls(); k=int(a[0],0)&~1; r=s_[(t_&~1)==k]; print(len(r),[f"{int(x):#x}(f {L.func(int(x)):#x})" for x in r[:60]])
    elif c=="imm":
        v=int(a[0],0); h=L.hw; hits=[]
        i=np.nonzero(((h[:-1]&0xFBF0)==0xF240)&((h[1:]&0x8000)==0))[0]; a1=h[i].astype(int); b1=h[i+1].astype(int)
        val=((a1&15)<<12)|(((a1>>10)&1)<<11)|(((b1>>12)&7)<<8)|(b1&0xff)
        for x,b in zip(i[val==(v&0xffff)],b1[val==(v&0xffff)]): hits.append((L.ta+int(x)*2,"movw r%d"%((b>>8)&15)))
        lo=np.nonzero((h[:-1]==(v&0xffff))&(h[1:]==(v>>16)))[0]
        for x in lo: hits.append((L.ta+int(x)*2,"literal"))
        print(len(hits)); [print(hex(x),w,"f",hex(L.func(x))) for x,w in sorted(hits)[:int(a[1]) if len(a)>1 else 40]]
