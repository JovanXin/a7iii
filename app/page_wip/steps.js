window.w=ms=>new Promise(r=>setTimeout(r,ms));window.T=o=>fetch('/_t',{method:'POST',body:JSON.stringify(o)});window.pics=async n=>{const c=A7.count;for(let i=0;i<200&&A7.count<c+n;i++)await w(25)};
window.bars=(n,t,l)=>{const d=A7.grab(1024,576,t,l).data,o=[];for(let i=0;i<n;i++){const p=(300*1024+Math.round((i+.5)*1024/n))*4;o.push([d[p],d[p+1],d[p+2]].join('/'))}return o.join(' ')};
for(let i=0;i<100&&!(window.A7&&!document.querySelector('#gate form').hidden);i++)await w(50);
document.querySelector('#pin').value='4711';document.querySelector('.go').click();
for(let i=0;i<120&&!(A7.count>10);i++)await w(50);
return ['pictures '+A7.count,'gpu '+A7.gl,'bitmap '+!!window.createImageBitmap,'recorder '+!!window.MediaRecorder,'canvas stream '+!!HTMLCanvasElement.prototype.captureStream,'hidden '+document.hidden].join(', ')
---
return 'greys: '+bars(16,0,0)
---
const c=A7.trace('wave',A7.sample()),o=[];for(let i=0;i<16;i++){let m=0;for(let y=0;y<256;y++)if(c[(y*256+i*16+8)*3]>c[(m*256+i*16+8)*3])m=y;o.push(255-m)}return 'waveform: '+o.join(' ')
---
await T({cfg:{pic:'hues'}});await pics(5);return 'colours: '+bars(8,0,0)
---
await T({cfg:{pic:'marks'}});await pics(5);A7.S.fc=1;A7.changed();const a=bars(16,1,0);A7.S.fc=0;A7.S.lut=1;A7.S.ln='slog3';A7.changed();return 'false colour: '+a+'\nLUT: '+bars(16,0,1)
---
let s='LUT_3D_SIZE 5\n';for(let b=0;b<5;b++)for(let g=0;g<5;g++)for(let r=0;r<5;r++)s+=[g,b,r].map(v=>v/4).join(' ')+'\n';await T({cfg:{pic:'hues'}});await A7.importLuts([new File([s],'turn.cube')]);await pics(5);const n=await new Promise(r=>{const o=indexedDB.open('a7mon',1);o.onsuccess=()=>{const q=o.result.transaction('luts').objectStore('luts').count();q.onsuccess=()=>r(q.result)}});return 'swapped by .cube: '+bars(8,0,1)+' stored '+n
---
A7.still(2);await w(600);const i=document.querySelector('#sheet img');const a='still '+i.naturalWidth+'x'+i.naturalHeight;document.querySelector('#sheet button.b').click();
A7.S.tab=4;document.querySelector('[data-t=tools]').click();const b=t=>[...document.querySelectorAll('.big')].find(b=>t.test(b.textContent));if(!b(/preview copy/))return a+', no preview copy';b(/preview copy/).click();await w(1500);b(/Stop/).click();await w(900);const v=document.querySelector('#sheet video');const z=v?v.videoWidth+'x'+v.videoHeight+' '+document.querySelector('#sheet a').download.slice(-4):'none';document.querySelector('#sheet button.b').click();document.querySelector('#tabs .x').click();return a+', preview copy '+z
---
Object.defineProperty(navigator,'wakeLock',{value:undefined,configurable:true});dispatchEvent(new PointerEvent('pointerup'));await w(1500);const v=document.querySelector('body>video');return 'silent film '+(v?'playing '+!v.paused+' at '+v.currentTime.toFixed(1)+' s':'missing')
---
const c=A7.count,t=performance.now();A7.S.fc=1;A7.S.zeb=1;A7.S.pk=1;A7.S.sc=['parade','vec'];A7.changed();await w(4000);return 'all tools on: '+((A7.count-c)*1000/(performance.now()-t)).toFixed(1)+' pictures per second'
---
A7.S.fc=A7.S.zeb=A7.S.pk=0;A7.S.sc=['wave'];A7.S.ln='auto';A7.changed();await pics(3);return 'ok'
---
shot /private/tmp/claude-501/s/658422414494/scratchpad/page/shots/t/20_webkit.png
