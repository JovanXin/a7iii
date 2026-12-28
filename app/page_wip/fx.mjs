import {spawn} from 'node:child_process';import {mkdtempSync,writeFileSync,readFileSync} from 'node:fs';
const [,,url,tmp,steps,png]=process.argv,f=spawn('/Applications/Firefox.app/Contents/MacOS/firefox',['--headless','--no-remote','--profile',mkdtempSync(tmp+'/fx'),'--remote-debugging-port','0','--remote-allow-origins=*'],{stdio:['ignore','ignore','pipe']});
const end=c=>{f.kill();setTimeout(()=>process.exit(c),800)};setTimeout(()=>{console.log('too long');end(1)},70000).unref();
const at=await new Promise(r=>{let b='';f.stderr.on('data',d=>{b+=d;const m=b.match(/ws:\/\/[^\s]+/);if(m)r(m[0])})});
const ws=new WebSocket(at+'/session');await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j});let id=0;const q=new Map;
ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){q.get(m.id)?.(m.result??m);q.delete(m.id)}else if(m.method=='log.entryAdded'&&/warn|error/.test(m.params.level))console.log('PAGE',m.params.level,m.params.text)};
const send=(method,params)=>new Promise(r=>{q.set(++id,r);ws.send(JSON.stringify({id,method,params}))});
await send('session.new',{capabilities:{}});await send('session.subscribe',{events:['log.entryAdded']});
const context=(await send('browsingContext.getTree',{})).contexts[0].context;
await send('browsingContext.setViewport',{context,viewport:{width:844,height:390}});await send('browsingContext.navigate',{context,url,wait:'complete'});
for(const s of readFileSync(steps,'utf8').split('\n---\n')){if(s.startsWith('shot'))continue;const r=await send('script.evaluate',{expression:`(async()=>{${s}\n})()`,target:{context},awaitPromise:true,userActivation:true});console.log('=>',r.result?.value??JSON.stringify(r.exceptionDetails?.text??r).slice(0,300))}
const shot=await send('browsingContext.captureScreenshot',{context});writeFileSync(png,Buffer.from(shot.data,'base64'));end(0);
