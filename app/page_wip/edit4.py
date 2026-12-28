p='monitor.html';s=open(p,encoding='utf8').read()
def r(a,b,n=1):
    global s
    c=s.count(a); assert c==n,(c,a[:90]); s=s.replace(a,b)
r("sent=[0,0],apart=0;","sent=[0,0],apart=0,took=0;")
r("  // On a slow way both can get the same picture. Then, for a while, the second one asks at least 60 ms after the first.\n  if(now()<apart)while(wait[1-i]>=0&&now()-sent[1-i]<60)await nap(8);\n",
  "  // On a slow way both can get the same picture. Then, for a while, they ask by turns, half a round apart.\n  if(now()<apart)while(now()-sent[1-i]<clamp(took/2,60,400))await nap(8);\n")
r("    const b=await r.blob();\n    if(own==run&&","    const b=await r.blob();took=now()-sent[i];\n    if(own==run&&")
open(p,'w',encoding='utf8').write(s)
