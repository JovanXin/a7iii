"""blk.py FEATURE... : names of the setting values that switch a feature off"""
import sys; sys.path.insert(0,"/Users/jovanxin/a7iii-lab/tools")
import inh
name={}
for l in open("/Users/jovanxin/a7iii-lab/fw404/values.txt",errors="replace"):
    p=l.split()
    if len(p)>2 and p[0]=="V":
        try: name.setdefault(int(p[1],16),p[2].replace("VALUEID_",""))
        except: pass
cn={}
for i,v in enumerate(inh.VAL):
    if v: cn.setdefault(v,[]).append(name.get(i,"0x%x"%i))
if __name__=="__main__":
    for a in sys.argv[1:]:
        f=int(a,16); fs=inh.factors(f)
        nm=["/".join(cn[c]) for c in fs if c in cn]; nm=[x for x in nm if not x.startswith("0x")]
        print("== feature",a,len(fs),"conditions; named:",", ".join(nm)); print("   unnamed conditions:"," ".join(hex(c) for c in fs if c not in cn))
