p='monitor.html';s=open(p,encoding='utf8').read()
def r(a,b,n=1):
    global s
    c=s.count(a); assert c==n,(c,a[:90]); s=s.replace(a,b)
# reconnect: numbers start again after a new PIN or a broken line
r("locked=1;const g=$('#gate');","locked=1;N=shown=0;wait=[-1,-1];const g=$('#gate');")
r("errs[i]=typeof e=='number'?e:0;fails++;wait[i]=-1;N=0;status();","errs[i]=typeof e=='number'?e:0;fails++;wait[i]=-1;N=shown=0;status();")
r("It stands on the screen of the camera, or in the Mac app.","You find it on the screen of the camera, or in the Mac app.")
# measured after the LUT, the picture is no longer log
r("const scaleNow=()=>S.fcs!='auto'?S.fcs:st&&CURVE[st.log]?st.log:'ire';","const scaleNow=()=>S.fcs!='auto'?S.fcs:st&&CURVE[st.log]&&!(S.aft&&lutNow())?st.log:'ire';")
# a held AF button that disappears must let go
r("  acts.key=k;acts.textContent='';\n","  acts.key=k;acts.textContent='';if(held){held=0;cmd({c:'af',on:0})}\n")
# an old picture: no measurements on it
r("#stage.old>canvas:not(.flt){opacity:.28}","#stage.old>canvas,#stage.old>#leg{opacity:.28}\n#stage.old>#marks,#stage.old>#split{display:none}")
# words
r("[1,'Red, green, blue']","[1,'RGB']",2)
r("[1,'Beside the picture'],[0,'On the picture']","[1,'Outside'],[0,'On the picture']")
r("z.lastChild.textContent=(o=='1:1'?'1:1, every dot of the ':o+' of the ')+Math.round(crop()[2])+' dots';","z.lastChild.textContent=o+', picture '+Math.round(crop()[2])+' dots wide';")
# information line: when it gets narrow, whole parts go, the least important first
r("#info i{font-style:normal;flex:0 1 auto;overflow:hidden;text-overflow:ellipsis;min-width:0}","#info i{font-style:normal;flex:none}\n#info .cut{flex:0 1 auto;min-width:76px;overflow:hidden;text-overflow:ellipsis}")
r("#info .k{flex:none}\n","")
r("#info .gap{flex:1 0 0;min-width:0;display:block!important}","#info .gap{flex:1 0 0;display:block!important}")
r("[['link','k'],['mode','wide'],['format',''],['log','k'],['lens','wide'],['busy','k acc'],['gap','gap'],['copy','k acc'],['pic','k'],['ms','k'],['min','k'],['bat','k']]","[['link',''],['mode','wide'],['format','cut'],['log',''],['lens','wide'],['busy','acc'],['gap','gap'],['copy','acc'],['pic',''],['ms',''],['min',''],['bat','']]")
r("I.link.className=s.link=='demo'?'k acc':'wide';","I.link.className=s.link=='demo'?'acc':'wide';")
r(" I.bat.classList.toggle('warn',s.battery>=0&&s.battery<=10);\n"," I.bat.classList.toggle('warn',s.battery>=0&&s.battery<=10);\n const go=['lens','mode','ms','pic','log','format'];\n for(const k of go)I[k].hidden=false;\n for(const k of go)if(infoEl.scrollWidth>infoEl.clientWidth)I[k].hidden=true;\n")
# room for the scopes on large screens
r(" const A=aspect(),w=Math.min(W,H*A),h=w/A,scopes="," const A=aspect(),scopes=")
r(" flt.forEach(e=>e.hidden=!list.includes(e));\n"," flt.forEach(e=>e.hidden=!list.includes(e));\n // on a large screen the picture gives up a little of its height, so that the scopes below it can be read\n let h=Math.min(H,W/A);const need=S.dock&&list.length&&H>480?clamp(H*(S.big?.34:.2),130,S.big?340:190):0;\n if(H-h<need&&W-h*A<190)h=Math.max(H-need,h*(S.big?.72:.88));\n const w=h*A;\n")
r("ew*(S.big?1:.6))","ew*(S.big?1:.76))")
open(p,'w',encoding='utf8').write(s)

p='test_monitor.mjs';s=open(p,encoding='utf8').read()
r("/^2\\.6x1:1/","/^2\\.6x1:1, picture 1024 dots wide/")
# false colour scale after the LUT
r("ok('scopes measure before the LUT, or after it', h0 > 0 && h1 == 0); await set({aft: 0, lut: 0, sc: ['wave']});",
"""ok('scopes measure before the LUT, or after it', h0 > 0 && h1 == 0);
const words = () => js("[...document.querySelectorAll('#leg span')].map(e=>e.textContent).join()");
await set({fc: 1}); const w1 = await words(); await set({aft: 0}); const w0 = await words();
ok('false colour after the LUT uses the normal scale', /clipped98 up/.test(w1) && /clipped94 up/.test(w0), w0);
await set({fc: 0, split: 1, sc: ['wave']});
// dragging: the before/after line, a scope into another corner
const drag = async (a, b) => {await touch('touchStart', a); for (let i = 1; i <= 6; i++) await touch('touchMove', [a[0] + (b[0] - a[0]) * i / 6, a[1] + (b[1] - a[1]) * i / 6]); await touch('touchEnd'); await wait(60)};
await drag(await place(.5, .4), await place(.2, .4)); ok('before/after line follows the finger', near(await js('A7.S.sx'), .2, .01), await js('A7.S.sx'));
await set({split: 0, lut: 0, dock: 0}); const f0 = await middle('canvas.flt'); await drag(f0, await place(.9, .1)); const f1 = await middle('canvas.flt');
ok('a scope can be pulled into another corner', await js('A7.S.pos[0]') == 1 && f1[0] > f0[0] + 50 && f1[1] < f0[1] - 50, [f0, f1]); await set({dock: 1, pos: [2, 3, 1]});""")
r("await until(\"!document.querySelector('#msg').hidden&&/menu/.test(document.querySelector('#msg').textContent)&&document.querySelector('#stage').classList.contains('old')\", 3500), await text('#msg'));",
  "await until(\"!document.querySelector('#msg').hidden&&/menu/.test(document.querySelector('#msg').textContent)&&document.querySelector('#stage').classList.contains('old')&&getComputedStyle(document.querySelector('#marks')).display=='none'\", 3500), await text('#msg'));")
# the graphics chip forgets everything, a slow phone, settings after a reload
r("// ---------- memory: as many pictures","""// ---------- the GPU forgets everything; a processor four times slower with all tools on ----------
await cam({cfg: {pic: 'greys'}}); await set({lut: 0}); await fresh(2);
await js("window.__x=document.querySelector('#cv').getContext('webgl2').getExtension('WEBGL_lose_context');__x.loseContext()"); await wait(300); await js('__x.restoreContext()'); await wait(300); await fresh(3);
ok('picture is back after the GPU lost its memory', near((await row(16, 0, 0)).flat(), G.flatMap(v => [v, v, v]), 1));
await set({fc: 1, zeb: 1, pk: 1, lut: 1, ln: 'auto', gd: 1, sc: ['parade', 'vec']}); await cam({cfg: {pic: 'marks', fps: 30}});
await send('Emulation.setCPUThrottlingRate', {rate: 4}); await wait(500); const c1 = await js('[A7.count,performance.now()]'); await wait(2000); const c2 = await js('[A7.count,performance.now()]');
await send('Emulation.setCPUThrottlingRate', {rate: 1}); const per = (c2[0] - c1[0]) * 1000 / (c2[1] - c1[1]);
ok('all tools and two scopes, processor 4 times slower: pictures per second', per > 27, +per.toFixed(1));
await shot('09b_everything_on'); await set({fc: 0, zeb: 0, pk: 0, lut: 0, gd: 0, sc: ['wave'], asp: 2.39});

// ---------- memory: as many pictures""")
r("  const seen = await until('window.A7&&A7.count>4');\n","  const seen = await until('window.A7&&A7.count>4');\n  if (q == '2d') {ok('settings and imported LUTs are still there after a reload', await js('A7.S.asp==2.39') && await until('A7.luts.length==5'), await js(\"A7.luts.map(l=>l.name).join(', ')\")); await set({asp: 0})}\n")
# all pages of the tools panel as pictures, phone and computer
r("  await js(\"document.querySelectorAll('#tabs button')[0].click()\"); await shot('11_' + name + '_tools');",
  "  if (name == 'iphone' || name == 'desktop') for (const i of [1, 2, 3, 4, 5]) {await js(`document.querySelectorAll('#tabs button')[${i}].click()`); await shot('12_' + name + '_' + i)}\n  await js(\"document.querySelectorAll('#tabs button')[0].click()\"); await shot('11_' + name + '_tools');\n  ok('  information line fits', await js(\"document.querySelector('#info').scrollWidth<=document.querySelector('#info').clientWidth\"));")
open(p,'w',encoding='utf8').write(s)
