p='monitor.html';s=open(p,encoding='utf8').read()
def r(a,b,n=1):
    global s
    c=s.count(a); assert c==n,(c,a[:90]); s=s.replace(a,b)
r("naps=new Set,twin=[0,0];","naps=new Set,sent=[0,0],apart=0;")
r("  // Both got the same picture last time, so the way is slower than the camera: first let the other one learn its number.\n  if(twin[i])for(let k=0;k<150&&wait[1-i]>=0;k++)await nap(8);\n",
  "  // On a slow way both can get the same picture. Then, for a while, the second one asks at least 60 ms after the first.\n  if(now()<apart)while(wait[1-i]>=0&&now()-sent[1-i]<60)await nap(8);\n")
r("  const sent=now();\n  try{\n   await api('/api/cam/live","  sent[i]=now();\n  try{\n   await api('/api/cam/live")
r("if(at-sent<300)await nap(300);return}","if(at-sent[i]<300)await nap(300);return}")
r("    twin[i]=after>0&&n<=N;\n","    if(after&&n<=N)apart=now()+6000;\n")
open(p,'w',encoding='utf8').write(s)
p='test_monitor.mjs';s=open(p,encoding='utf8').read()
r("/clipped98 up/.test(w1) && /clipped94 up/.test(w0), w0)","/clipped99 up/.test(w1) && /clipped94 up/.test(w0), w1)")
r("""ok('  information line fits', await js("document.querySelector('#info').scrollWidth<=document.querySelector('#info').clientWidth"));""",
  """const il = await js("[document.querySelector('#info').scrollWidth,document.querySelector('#info').clientWidth,document.querySelector('#info').innerText.replace(/\\\\n/g,' | ')]"); ok('  information line fits', il[0] <= il[1], il);""")
open(p,'w',encoding='utf8').write(s)
