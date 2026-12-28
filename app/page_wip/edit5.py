p='monitor.html';s=open(p,encoding='utf8').read()
def r(a,b,n=1):
    global s
    c=s.count(a); assert c==n,(c,a[:90]); s=s.replace(a,b)
r(".seg button{min-width:44px;max-width:50%;height:44px;padding:0 10px;background:var(--s2);flex:1 0 auto}",".seg button{min-width:44px;height:44px;padding:0 10px;background:var(--s2);flex:1 0 auto}\n.seg button:nth-last-child(n+4)~button{max-width:50%}")
r("quickRow();layout();status()}\nconst TABS","quickRow();layout();status();infoLine()}\nconst TABS")
r("addEventListener('resize',()=>{layout();status();","addEventListener('resize',()=>{layout();status();infoLine();")
open(p,'w',encoding='utf8').write(s)
p='test_monitor.mjs';s=open(p,encoding='utf8').read()
r("return r.height<43.5||r.width<43.5||","return e.closest('.seg')&&(e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1)||r.height<43.5||r.width<43.5||")
open(p,'w',encoding='utf8').write(s)
