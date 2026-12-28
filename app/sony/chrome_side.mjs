// Opens the monitor page exactly as the camera serves it (packed, with its security rules) in a hidden Chrome. node chrome_side.mjs URL TEMP_FOLDER PICTURE.png
import{spawn}from'node:child_process';import{mkdtempSync,writeFileSync}from'node:fs';
const[,,url,tmp,pic]=process.argv,wait=ms=>new Promise(r=>setTimeout(r,ms));
const chrome=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--no-first-run','--no-default-browser-check','--hide-scrollbars','--mute-audio','--remote-debugging-port=0','--user-data-dir='+mkdtempSync(tmp+'/profile'),'about:blank'],{stdio:['ignore','ignore','pipe']});
const end=c=>{chrome.kill();setTimeout(()=>process.exit(c),300)};setTimeout(()=>{console.log('too slow');end(1)},50000).unref();
const at=await new Promise(r=>{let b='';chrome.stderr.on('data',d=>{b+=d;const m=b.match(/ws:\/\/[^\s]+/);if(m)r(m[0])})});
const ws=new WebSocket(at);await new Promise(r=>ws.onopen=r);
let id=0,S;const w=new Map,bad=[];
ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){w.get(m.id)?.(m.result??m);w.delete(m.id)}
 else if(m.method=='Runtime.exceptionThrown')bad.push('exception: '+(m.params.exceptionDetails.exception?.description??m.params.exceptionDetails.text));
 else if(m.method=='Log.entryAdded'&&/error|warning/.test(m.params.entry.level))bad.push('log: '+m.params.entry.text+' '+(m.params.entry.url||''));
 else if(m.method=='Runtime.consoleAPICalled'&&/warning|error/.test(m.params.type))bad.push('console: '+m.params.args.map(a=>a.value??a.description).join(' '))};
const send=(method,params={},sessionId=S)=>new Promise(r=>{w.set(++id,r);ws.send(JSON.stringify({id,method,params,sessionId}))});
const{targetId}=await send('Target.createTarget',{url:'about:blank'});S=(await send('Target.attachToTarget',{targetId,flatten:true})).sessionId;
for(const d of['Page','Runtime','Log'])await send(d+'.enable');
await send('Emulation.setTouchEmulationEnabled',{enabled:true,maxTouchPoints:5});await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:3,mobile:true});
await send('Page.addScriptToEvaluateOnNewDocument',{source:'window.__csp=[];document.addEventListener("securitypolicyviolation",e=>__csp.push(e.violatedDirective+" "+e.blockedURI))'});
const js=async t=>(await send('Runtime.evaluate',{expression:t,awaitPromise:true,returnByValue:true,userGesture:true})).result?.value;
let fail=0;const ok=(n,y,s='')=>{if(!y)fail++;console.log((y?'ok    ':'FAIL  ')+n+(s===''?'':': '+JSON.stringify(s)))};
const until=async(t,ms)=>{const a=Date.now();while(Date.now()-a<ms){if(await js(t))return Date.now()-a||1;await wait(50)}return 0};
await send('Page.navigate',{url:url+'/monitor'});
ok('pictures arrive',await until('window.A7&&A7.count>10',15000));
const n=await js('A7.count'),t0=Date.now();await wait(3000);const fps=((await js('A7.count'))-n)/((Date.now()-t0)/1000);ok('and keep coming, per second',fps>8,Math.round(fps*10)/10);
const text=await js('document.body.innerText');ok('ISO, shutter, aperture on the page',/1\/\d+/.test(text)&&/2\.8|4\.0/.test(text),text.replace(/\s+/g,' ').slice(0,260));
await send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:195,y:300}]});await send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await wait(1500);
if(pic)writeFileSync(pic,Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
ok('the security rules block nothing the page needs',(await js('__csp.length'))===0,await js('__csp'));
ok('no errors',!bad.length,bad.slice(0,6));
end(fail?1:0);
