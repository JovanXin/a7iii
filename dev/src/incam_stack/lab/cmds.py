import json,sys,re,importlib.util
SP="/Users/jovanxin/a7iii-lab"
argv=sys.argv; sys.argv=["re.py"]
sp=importlib.util.spec_from_file_location("reh",SP+"/tools/re.py"); reh=importlib.util.module_from_spec(sp)
try: sp.loader.exec_module(reh)
except SystemExit: pass
sys.argv=argv
L=reh.Lib(SP+"/fw404/av-cam.bin")
d=json.load(open(SP+"/fw404/S1B.json")); C=sorted(d["items"]["commands"],key=lambda x:x["id"])
for x in C:
    h=int(x["handler"],0)&~1; k=int(x["checker"],0)&~1
    t=L.dis(h,None,90); 
    s=re.findall(r"-> 0x[0-9a-f]+ '([^']*)'",t); 
    t2=L.dis(k,None,40); s2=[q for q in re.findall(r"-> 0x[0-9a-f]+ '([^']*)'",t2) if q.startswith("CheckSet") or q.startswith("Check")]
    print(hex(x["id"]),hex(h),hex(k),"flag",x["flag"],"|",(s[0] if s else "")[:60],"|",(s2[0] if s2 else ""))
