// quick look: node look.mjs outdir url "w,h,name[,js]" ...
import {spawn} from 'node:child_process';import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
const [,,out,url,...views]=process.argv,prof=mkdtempSync((process.env.TMPDIR||'/tmp/')+'a7look');
const ch=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--no-first-run','--hide-scrollbars','--remote-debugging-port=0','--user-data-dir='+prof,'--allow-file-access-from-files','about:blank'],{stdio:['ignore','ignore','pipe']});
const at=await new Promise(r=>{let b='';ch.stderr.on('data',d=>{b+=d;const m=b.match(/ws:\/\/[^\s]+/);if(m)r(m[0])})});
const s=new WebSocket(at);await new Promise(r=>s.onopen=r);let n=0;const p=new Map;
s.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){p.get(m.id)?.(m.result??m);p.delete(m.id)}else if(m.method=='Runtime.exceptionThrown')console.log('EXC',m.params.exceptionDetails.exception?.description??m.params.exceptionDetails.text);else if(m.method=='Runtime.consoleAPICalled')console.log('LOG',m.params.args.map(a=>a.value??a.description).join(' ').slice(0,600));else if(m.method=='Log.entryAdded')console.log('ENTRY',m.params.entry.text.slice(0,300))};
const send=(method,params={},sessionId)=>new Promise(r=>{const id=++n;p.set(id,r);s.send(JSON.stringify({id,method,params,sessionId}))});
const {targetId}=await send('Target.createTarget',{url:'about:blank'}),{sessionId:S}=await send('Target.attachToTarget',{targetId,flatten:true});
await send('Page.enable',{},S);await send('Runtime.enable',{},S);await send('Log.enable',{},S);
const js=async t=>{const r=await send('Runtime.evaluate',{expression:t,awaitPromise:true,returnByValue:true,userGesture:true},S);if(r.exceptionDetails)console.log('EVAL',r.exceptionDetails.exception?.description);return r.result?.value};
const wait=ms=>new Promise(r=>setTimeout(r,ms));let first=1;
for(const v of views){const [w,h,name,...code]=v.split(',');const W=+w,H=+h,ph=Math.min(W,H)<500;
 await send('Emulation.setDeviceMetricsOverride',{width:W,height:H,deviceScaleFactor:ph?3:W==1440?1:2,mobile:ph},S);
 await send('Emulation.setSafeAreaInsetsOverride',{insets:ph?(W<H?{top:47,bottom:34,left:0,right:0}:{top:0,bottom:21,left:47,right:47}):{top:0,bottom:0,left:0,right:0}},S);
 if(first){await send('Page.navigate',{url},S);await wait(2200);first=0}else await wait(500);
 if(code.length){const x=await js(code.join(','));if(x!==undefined)console.log(name,JSON.stringify(x));await wait(700)}
 if(name)writeFileSync(out+'/'+name+'.png',Buffer.from((await send('Page.captureScreenshot',{format:'png'},S)).data,'base64'))}
await send('Browser.close');setTimeout(()=>{ch.kill();rmSync(prof,{recursive:true,force:true,maxRetries:20,retryDelay:150});process.exit()},500);
