// Runs sony.js outside a browser: one question per line on stdin, one answer per line on stdout. node node_side.mjs PORT
import fs from'node:fs';import readline from'node:readline';import crypto from'node:crypto';
const base='http://127.0.0.1:'+process.argv[2],real=globalThis.fetch;
globalThis.fetch=(p,o)=>{const q={...o};delete q.credentials;return real(p.startsWith('http')?p:base+p,q)};
globalThis.location={href:base+'/monitor'};globalThis.now=()=>performance.now();globalThis.nap=ms=>new Promise(r=>setTimeout(r,ms));globalThis.clamp=(v,a,b)=>Math.min(b,Math.max(a,v));globalThis.key=null;globalThis.door=()=>console.log(JSON.stringify({door:1}));
const cam=(0,eval)(fs.readFileSync(new URL('sony.js',import.meta.url),'utf8')+';sonyCamera')();
for await(const l of readline.createInterface({input:process.stdin})){
 const q=JSON.parse(l),r=await cam(q.p,q.b!=null?{method:'POST',body:q.b}:{}),b=Buffer.from(await r.arrayBuffer());
 console.log(JSON.stringify({status:r.status,n:+r.headers.get('X-Frame'),boxes:r.headers.get('X-Boxes'),why:r.headers.get('X-Why'),len:b.length,sha:crypto.createHash('sha1').update(b).digest('hex'),j:(r.headers.get('content-type')||'').includes('json')?JSON.parse(b):null}));
}
process.exit(0);
