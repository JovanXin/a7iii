await js(`{const f=window.fetch;window.__r=[];window.fetch=async(u,o)=>{if(!String(u).includes('live'))return f(u,o);const e={a:+String(u).split('=')[1],t:Math.round(performance.now())};__r.push(e);const r=await f(u,o);e.n=+r.headers.get('X-Frame');e.h=Math.round(performance.now()-e.t);const b=r.blob.bind(r);r.blob=async()=>{const x=await b();e.b=Math.round(performance.now()-e.t);return x};return r}}`);
for(let k=0;k<4;k++){
await cam({cfg:{why:'menu'}});await wait(1800);await cam({cfg:{why:''}});await until("document.querySelector('#msg').hidden",2500);
await cam({cfg:{slow:.3}});await wait(2000);await js('__r.length=0');const c0=await js('A7.count');await wait(2400);
const c1=await js('A7.count'),r=await js('__r');console.log('shown',c1-c0,'asked',r.length,'double',r.filter((e,i)=>r.some((f,j)=>j<i&&f.n&&f.n==e.n)).length,'body ms',Math.round(r.filter(e=>e.b).reduce((s,e)=>s+e.b,0)/r.filter(e=>e.b).length));
if(k<2)console.log(r.map(e=>[e.t-r[0].t,e.a,e.n,e.h,e.b].join(' ')).join(' | '));
await cam({cfg:{slow:0}});await wait(400);}
