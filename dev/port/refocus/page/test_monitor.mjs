// test_monitor.mjs URL TEMP_FOLDER [PICTURE_FOLDER]: drives the monitor page in a hidden Chrome with its own empty profile.
// Started by test_monitor.py, which plays the camera. No packages. Exit code 1 when a check fails.
import {spawn} from 'node:child_process';
import {mkdtempSync, writeFileSync, mkdirSync} from 'node:fs';
const [, , url, tmp, pics] = process.argv;
const chrome = spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ['--headless=new', '--no-first-run', '--no-default-browser-check', '--hide-scrollbars', '--mute-audio',
  '--remote-debugging-port=0', '--user-data-dir=' + mkdtempSync(tmp + '/profile'), 'about:blank'], {stdio: ['ignore', 'ignore', 'pipe']});
const end = code => {chrome.kill(); setTimeout(() => process.exit(code), 400)};
setTimeout(() => {console.log('FAIL  the test took longer than 180 s'); end(1)}, 180000).unref();
const at = await new Promise(r => {let b = ''; chrome.stderr.on('data', d => {b += d; const m = b.match(/ws:\/\/[^\s]+/); if (m) r(m[0])})});
const ws = new WebSocket(at); await new Promise(r => ws.onopen = r);
let id = 0; const waiting = new Map, errors = [];
ws.onmessage = e => {
  const m = JSON.parse(e.data);
  if (m.id) {waiting.get(m.id)?.(m.result ?? m); waiting.delete(m.id)}
  else if (m.method == 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text);
  else if (m.method == 'Runtime.consoleAPICalled' && /warning|error/.test(m.params.type)) errors.push(m.params.args.map(a => a.value ?? a.description).join(' '));
};
const send = (method, params = {}, sessionId = S) => new Promise(r => {waiting.set(++id, r); ws.send(JSON.stringify({id, method, params, sessionId}))});
let S;
const {targetId} = await send('Target.createTarget', {url: 'about:blank'});
S = (await send('Target.attachToTarget', {targetId, flatten: true})).sessionId;
await send('Page.enable'); await send('Runtime.enable');
await send('Emulation.setTouchEmulationEnabled', {enabled: true, maxTouchPoints: 5});
// count decoded pictures and how many of them were given back
await send('Page.addScriptToEvaluateOnNewDocument', {source: `window.__b={made:0,shut:0};{const c=window.createImageBitmap;window.createImageBitmap=async(...a)=>{const b=await c(...a),k=b.close.bind(b);__b.made++;b.close=()=>{__b.shut++;k()};return b}}`});

const wait = ms => new Promise(r => setTimeout(r, ms));
const js = async t => {
  const r = await send('Runtime.evaluate', {expression: t, awaitPromise: true, returnByValue: true, userGesture: true});
  if (r.exceptionDetails) errors.push('in the test: ' + r.exceptionDetails.exception?.description + ' <- ' + t.slice(0, 90));
  return r.result?.value;
};
const until = async (t, ms = 5000) => {const t0 = Date.now(); while (Date.now() - t0 < ms) {if (await js(t)) return Date.now() - t0 || 1; await wait(40)} return 0};
let good = 0, bad = 0, lastOk = Date.now();
const ok = (name, yes, seen = '') => {
  const s = (Date.now() - lastOk) / 1000; lastOk = Date.now(); if (yes) good++; else bad++;
  console.log((yes ? 'ok    ' : 'FAIL  ') + name + (seen === '' ? '' : ': ' + (typeof seen == 'string' ? seen : JSON.stringify(seen))) + (s > 1 ? `  [${s.toFixed(1)} s]` : ''));
};
const near = (a, b, d) => Array.isArray(b) ? a?.length == b.length && a.every((v, i) => near(v, b[i], d)) : Math.abs(a - b) <= d;
const cam = o => fetch(url + '/_t', {method: 'POST', body: JSON.stringify(o)}), log = async () => (await fetch(url + '/_log')).json();
const fresh = async (n = 3) => {const c = await js('A7.count'); return until(`A7.count>${c + n}`)};
const show = async pic => {await cam({cfg: {pic}}); await fresh(4)};
const size = async (w, h, dpr = 2, notch = 0) => {
  await send('Emulation.setDeviceMetricsOverride', {width: w, height: h, deviceScaleFactor: dpr, mobile: Math.min(w, h) < 900 && w != 1440});
  await send('Emulation.setSafeAreaInsetsOverride', {insets: !notch ? {top: 0, bottom: 0, left: 0, right: 0} : w < h ? {top: 47, bottom: 34, left: 0, right: 0} : {top: 0, bottom: 21, left: 47, right: 47}});
  await wait(150);
};
if (pics) mkdirSync(pics, {recursive: true});
const shot = async name => {if (pics) writeFileSync(`${pics}/${name}.png`, Buffer.from((await send('Page.captureScreenshot', {format: 'png'})).data, 'base64'))};
const touch = (type, ...p) => send('Input.dispatchTouchEvent', {type, touchPoints: p.map(([x, y], i) => ({x, y, id: i}))});
const tap = async (x, y) => {await touch('touchStart', [x, y]); await touch('touchEnd')};
const place = (a, b) => js(`(()=>{const s=document.querySelector('#stage').getBoundingClientRect(),r=A7.rect();return[s.left+r.x+${a}*r.w,s.top+r.y+${b}*r.h]})()`);
const middle = q => js(`(()=>{const r=document.querySelector('${q}').getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2]})()`);
const text = q => js(`document.querySelector('${q}')?.textContent??''`), click = q => js(`document.querySelector('${q}').click()`);
const set = o => js(`Object.assign(A7.S,${JSON.stringify(o)});A7.changed()`);
// colours in the middle of n equal bars of the drawn picture
const row = (n, tools, lut) => js(`(()=>{const d=A7.grab(1024,576,${tools},${lut}).data,o=[];for(let i=0;i<${n};i++){const p=(300*1024+Math.round((i+.5)*1024/${n}))*4;o.push([d[p],d[p+1],d[p+2]])}return o})()`);
const hex = c => '#' + c.map(v => v.toString(16).padStart(2, '0')).join('');

// ---------- door, first picture ----------
await size(390, 844, 3, 1);
await send('Page.navigate', {url: url + '/monitor'});
ok('asks for the PIN', await until("document.querySelector('#gate form')?.hidden===false"));
await shot('01_pin');
await js("document.querySelector('#pin').value='0000';document.querySelector('.go').click()");
ok('wrong PIN is named', await until("document.querySelector('.bad').textContent.includes('not the PIN')"), await text('.bad'));
await until("!document.querySelector('.go').disabled");
await js("document.querySelector('#pin').value='4711';document.querySelector('.go').click()");
ok('picture after the right PIN', await until('A7.count>2&&document.querySelector("#gate").hidden'));
ok('GPU is used', await js('A7.gl'));

// ---------- light and code values ----------
const cvs = await js(`['slog3','slog2','hlg'].map(k=>[0,.18,.9,1].map(r=>A7.CURVE[k].enc(r)))`);
ok('S-Log3: 0, 18, 90 % light are 10 bit codes 95, 420, 598', near(cvs[0].slice(0, 3).map(x => 64 + 876 * x), [95, 420, 598], .5), cvs[0].map(x => +(64 + 876 * x).toFixed(1)));
ok('S-Log3: as IRE 3.5, 41, 61', near(cvs[0].slice(0, 3).map(x => 100 * x), [3.5, 40.6, 61], .1));
ok('S-Log2: as IRE 3, 32, 59', near(cvs[1].slice(0, 3).map(x => 100 * x), [3, 32.3, 59.1], .1), cvs[1].map(x => +(100 * x).toFixed(1)));
ok('HLG: 18 % light at 38, white at 75', near([cvs[2][1], cvs[2][3]].map(x => 100 * x), [38, 75], .3), cvs[2].map(x => +(100 * x).toFixed(1)));
ok('and back again', await js(`['slog3','slog2','hlg'].every(k=>[.002,.01,.05,.18,.5,.9,4].every(r=>Math.abs(A7.CURVE[k].dec(A7.CURVE[k].enc(r))/r-1)<1e-6))`));

// ---------- crop, grey ramp, waveform, histogram ----------
await show('greys');
const G = Array.from({length: 16}, (_, i) => i * 17);
ok('grey values arrive unchanged', near((await row(16, 0, 0)).flat(), G.flatMap(v => [v, v, v]), 1));
ok('only the recorded part is shown', await js(`(()=>{const d=A7.grab(1024,576,0,0).data;for(let i=0;i<d.length;i+=4)if(d[i]>d[i+1]+40)return false;return d[0]<3&&d[d.length-4]>252})()`));
const wave = await js(`(()=>{const c=A7.trace('wave',A7.sample()),o=[];for(let i=0;i<16;i++){let m=0;for(let y=0;y<256;y++)if(c[(y*256+i*16+8)*3]>c[(m*256+i*16+8)*3])m=y;o.push(255-m)}return o})()`);
ok('waveform: every bar at its level', near(wave, G, 1), wave);
ok('waveform: 0, 20, 40, 60, 80, 100 % lie on their lines', await js(`(()=>{
  const c=document.querySelector('canvas.flt'),W=c.width,H=c.height,d=c.getContext('2d').getImageData(0,0,W,H).data,k=W/c.clientWidth,x0=24*k,w=W-29*k,at=(x,y)=>d[(y*W+x)*4];
  const col=i=>Math.round(x0+w*(i+.5)/16),peak=i=>{let m=0;for(let y=0;y<H;y++)if(at(col(i),y)>at(col(i),m))m=y;return m},lines=[];
  for(let y=0;y<H;y++)if(at(col(4),y)>=0x25&&at(col(4),y)<0x30)lines.push(y);
  const l=lines.filter((y,i)=>!i||y-lines[i-1]>4);
  return [15,12,9,6,3,0].every((b,i)=>Math.abs(peak(b)-l[i])<=2*k)&&l.length==6})()`));
await set({sc: ['hist']}); await fresh(2);
ok('histogram: 16 equal needles at the right places', await js(`(()=>{const h=A7.hist[0];return Array.from({length:16},(_,i)=>(h[i*17-1]||0)+h[i*17]+(h[i*17+1]||0)).every(n=>n==2304)})()`));

// ---------- false colour, zebra ----------
await show('marks');
const M = [6, 20, 75, 104, 125, 156, 230, 245, 82, 110, 151, 107, 153, 240, 255, 60];
const P = '#6a3aa8', D = '#2f62d9', N = '#35a853', K = '#f08fb4', W = '#a5e4ea', Y = '#f4dc3c', R = '#e8352e', _ = v => hex([v, v, v]);
const bands = async want => {const c = (await row(16, 1, 0)).map(hex); return Object.entries(want).filter(([v, h]) => c[M.indexOf(+v)] != h).map(([v, h]) => `${v}: ${c[M.indexOf(+v)]} instead of ${h}`)};
await set({fc: 1, sc: ['wave']});
let b = await bands({6: P, 20: D, 75: _(75), 104: N, 125: K, 156: W, 230: Y, 245: R, 82: _(82), 107: N, 153: W, 240: R, 255: R, 60: _(60)});
ok('false colour S-Log3: grey 41, skin 49, white 61, clipped from 94', !b.length, b.join(' '));
await cam({state: {log: 'slog2'}}); await until("A7.st.log=='slog2'");
b = await bands({6: P, 82: N, 104: K, 110: K, 151: W, 240: Y, 255: R});
ok('false colour follows the camera to S-Log2: grey 32, white 59', !b.length, b.join(' '));
await cam({state: {log: ''}}); await until("A7.st.log==''");
b = await bands({6: P, 20: D, 75: _(75), 107: N, 153: K, 240: Y, 255: R, 82: _(82)});
ok('false colour without log: grey 42, skin 60, clipped 100', !b.length, b.join(' '));
await cam({state: {log: 'slog3'}}); await until("A7.st.log=='slog3'");
await shot('02_false_colour_marks');
await set({fc: 0, zeb: 1, z1: 1, z1v: 70, z2: 0});
const stripes = () => js(`(()=>{const d=A7.grab(1024,576,1,0).data,m=${JSON.stringify(M)};return m.map((v,i)=>{let n=0;for(let y=100;y<200;y++)for(let x=i*64+12;x<i*64+52;x++)if(Math.abs(d[(y*1024+x)*4]-v)>4)n++;return n/4000})})()`);
let z = await stripes();
ok('zebra from 70 %: only the bright bars, 40 % covered', z.every((s, i) => M[i] >= 178 ? s > .3 && s < .5 : s == 0), z.map(v => +v.toFixed(2)));
await set({z1: 0, z2: 1, z2v: 41}); z = await stripes();
ok('zebra band 41 +-5 %', z.every((s, i) => Math.abs(M[i] / 2.55 - 41) < 4.8 ? s > .3 && s < .5 : s == 0));
await set({zeb: 0});

// ---------- vectorscope ----------
await show('hues'); await set({sc: ['vec'], vz: 1}); await fresh(2);
const vec = await js(`(()=>{const c=A7.trace('vec',A7.sample()),o=[];for(let i=0;i<65536;i++)if(c[i*3]>800)o.push([i&255,i>>8]);return o})()`);
const spot = (r, g, bl) => {const y = .2126 * r + .7152 * g + .0722 * bl; return [128 + (bl - y) / 1.8556, 128 - (r - y) / 1.5748]};
const hues = {red: [191, 0, 0], magenta: [191, 0, 191], blue: [0, 0, 191], cyan: [0, 191, 191], green: [0, 191, 0], yellow: [191, 191, 0], grey: [128, 128, 128], 'full red': [255, 0, 0]};
b = Object.entries(hues).filter(([, c]) => !vec.some(p => near(p, spot(...c), 1.6))).map(([n]) => n);
ok('vectorscope: 75 % colours in their boxes, grey in the centre', !b.length, b.join(' '));
await shot('03_vectorscope');

// ---------- LUTs ----------
const file = (name, body) => js(`A7.importLuts([new File([${body}],'${name}')])`);
const table = (n, f) => `(()=>{let s='';const n=${n};for(let b=0;b<n;b++)for(let g=0;g<n;g++)for(let r=0;r<n;r++)s+=(${f}).map(v=>(v/(n-1)).toFixed(6)).join(' ')+'\\n';return s})()`;
const H = Object.values(hues), before = await row(8, 0, 0);
await file('same.cube', `'TITLE "same # thing"\\n# a comment\\nLUT_3D_SIZE 17\\nDOMAIN_MIN 0 0 0\\nDOMAIN_MAX 1 1 1\\n\\n'+` + table(17, '[r,g,b]'));
ok('.cube that changes nothing', near((await row(8, 0, 1)).flat(), before.flat(), 1));
await file('turn.cube', `'LUT_3D_SIZE 5\\r\\n'+` + table(5, '[g,b,r]') + `.replace(/\\n/g,'\\r\\n')`);
ok('.cube that swaps the channels, Windows line ends', near((await row(8, 0, 1)).flat(), before.flatMap(([r, g, x]) => [g, x, r]), 1));
await file('half.cube', `'LUT_3D_SIZE 2\\nDOMAIN_MIN 0 0 0\\nDOMAIN_MAX 2 2 2\\n'+` + table(2, '[r,g,b]'));
ok('.cube with a domain from 0 to 2', near((await row(8, 0, 1)).flat(), before.flat().map(v => v / 2), 1.1));
await file('invert.cube', `'LUT_1D_SIZE 3\\n1 1 1\\n.5 .5 .5\\n0 0 0'`);
ok('1D .cube that inverts', near((await row(8, 0, 1)).flat(), before.flat().map(v => 255 - v), 1));
await set({ls: 50}); ok('strength 50 % is half way', near((await row(8, 0, 1)).flat(), before.flat().map(() => 127.5), 1.6)); await set({ls: 100});
await file('large.cube', `'LUT_3D_SIZE 65\\n'+` + table(65, '[r,g,b]'));
ok('.cube with 65 steps', near((await row(8, 0, 1)).flat(), before.flat(), 1));
await file('broken.cube', `'LUT_3D_SIZE 4\\n0 0 0\\n1 1 1\\n'`);
ok('broken .cube is refused with a reason', /missing/.test(await text('#toast')), await text('#toast'));
ok('five LUTs are kept in the browser', await until(`new Promise(r=>{const o=indexedDB.open('a7mon',1);o.onsuccess=()=>{const q=o.result.transaction('luts').objectStore('luts').count();q.onsuccess=()=>{o.result.close();r(q.result==5)}}})`));
await set({ln: 'slog3'}); await show('marks');
const l3 = (await row(16, 0, 1)).map(c => c[1]);
ok('S-Log3 LUT: grey stays at 41 %, white paper 76 %, black 0', near([l3[3], l3[5], l3[0]], [104, 195, 0], 3), {104: l3[3], 156: l3[5], 6: l3[0], 245: l3[7]});
await show('hues');
ok('LUT without the GPU gives the same colours', near(await js(`(()=>{const d=Uint8ClampedArray.from(${JSON.stringify(before)}.flatMap(c=>[...c,255]));A7.lutPixels(A7.builtin('slog3'),d);return[...d].filter((_,i)=>i%4<3)})()`), (await row(8, 0, 1)).flat(), 2));
await set({split: 1, sx: .5});
const sp = await row(8, 1, 1), lu = await row(8, 0, 1);
ok('before/after: left as it was, right with LUT', near(sp.slice(0, 4).flat(), before.slice(0, 4).flat(), 1) && near(sp.slice(4).flat(), lu.slice(4).flat(), 1));
await set({split: 0, ln: 'auto', sc: ['hist'], aft: 0}); await show('greys');
const h0 = await js('A7.hist[0][102]'); await set({aft: 1}); await fresh(3); const h1 = await js('A7.hist[0][102]');
ok('scopes measure before the LUT, or after it', h0 > 0 && h1 == 0);
const words = () => js("[...document.querySelectorAll('#leg span')].map(e=>e.textContent).join()");
await set({fc: 1}); const w1 = await words(); await set({aft: 0}); const w0 = await words();
ok('false colour after the LUT uses the normal scale', /clipped99 up/.test(w1) && /clipped94 up/.test(w0), w1);
await set({fc: 0, split: 1, sc: ['wave']});
// dragging: the before/after line, a scope into another corner
const drag = async (a, b) => {await touch('touchStart', a); for (let i = 1; i <= 6; i++) await touch('touchMove', [a[0] + (b[0] - a[0]) * i / 6, a[1] + (b[1] - a[1]) * i / 6]); await touch('touchEnd'); await wait(60)};
await drag(await place(.5, .4), await place(.2, .4)); ok('before/after line follows the finger', near(await js('A7.S.sx'), .2, .01), await js('A7.S.sx'));
await set({split: 0, lut: 0, dock: 0}); const f0 = await middle('canvas.flt'); await drag(f0, await place(.9, .1)); const f1 = await middle('canvas.flt');
ok('a scope can be pulled into another corner', await js('A7.S.pos[0]') == 1 && f1[0] > f0[0] + 50 && f1[1] < f0[1] - 50, [f0, f1]); await set({dock: 1, pos: [2, 3, 1]});

// ---------- framing ----------
await show('corners');
for (const sq of [1, 1.33, 2]) {await set({sq}); const f = await js('[A7.F.w,A7.F.h]'); ok('de-squeeze ' + sq + ' has the right shape', near(f[0] / f[1], 1024 / 576 * sq, .01), +(f[0] / f[1]).toFixed(3))}
await set({sq: 1});
const corner = () => js(`(()=>{const d=A7.grab(1024,576,0,0).data;return[[100,100],[900,100],[100,500],[900,500]].map(([x,y])=>{const p=(y*1024+x)*4,c=[d[p]>120,d[p+1]>120,d[p+2]>120].map(Number).join('');return({'100':'R','010':'G','001':'B','110':'Y'})[c]}).join('')})()`);
ok('as it is', await corner() == 'RGBY'); await set({mir: 1}); ok('mirror', await corner() == 'GRYB', await corner());
await set({mir: 0, ud: 1}); ok('upside down', await corner() == 'YBGR', await corner()); await set({ud: 0});

// ---------- fingers: touch focus, loupe, spot meter ----------
await cam({clear: 1});
await tap(...await place(.25, .25)); await until('0', 500);
await set({mir: 1}); await tap(...await place(.25, .25)); await until('0', 500); await set({mir: 0});
let l = (await log()).log;
ok('touch focus sends the place in the JPEG, also mirrored', l[0] == 'c=touch&x=0.2500&y=0.2941' && l[1] == 'c=touch&x=0.7500&y=0.2941', l);
let p = await place(.75, .5);
await tap(...p); await wait(60); await tap(...p); await wait(80);
const zoomed = await js('[A7.zoom.z,A7.rect().w]');
ok('double tap: one dot of the JPEG on one point', near(zoomed[1], 1024, .5) && /^2\.6x1:1, picture 1024 dots wide/.test(await text('#zoom')), await text('#zoom'));
p = await place(.75, .5); const c0 = await js("(()=>{const s=document.querySelector('#stage').getBoundingClientRect(),v=A7.V;return[s.left+v.x+v.w/2,s.top+v.y+v.h/2]})()"); ok('the tapped place is in the centre', near(p, c0, 2), p);
await touch('touchStart', [200, 200]); for (let i = 1; i <= 5; i++) await touch('touchMove', [200 + i * 10, 200]); await touch('touchEnd');
const q = await place(.75, .5); ok('one finger moves the loupe', near(q[0] - p[0], 50, 2), q[0] - p[0]);
await wait(330); await tap(...c0); await wait(60); await tap(...c0); await wait(80);
ok('double tap goes back', await js('A7.zoom.z') == 1);
const s0 = await place(.5, .5); await touch('touchStart', [s0[0] - 40, s0[1]], [s0[0] + 40, s0[1]]);
for (let i = 1; i <= 8; i++) await touch('touchMove', [s0[0] - 40 - i * 10, s0[1]], [s0[0] + 40 + i * 10, s0[1]]);
await touch('touchEnd'); ok('two fingers: three times as wide, three times as large', near(await js('A7.zoom.z'), 3, .05), await js('A7.zoom.z'));
await js("A7.toggle('loupe')"); ok('nothing was sent to the camera meanwhile', (await log()).log.length == 2);
await show('marks');
const hold = async (i, y, ms = 520) => {await touch('touchStart', await place((i + .5) / 16, y)); await wait(ms); const t = await js("[...document.querySelectorAll('.spot button')].pop()?.textContent"); await touch('touchEnd'); return t};
const meters = [await hold(3, .85), await hold(5, .5), await hold(7, .15)];
ok('spot meter: 41 % +0.0, 61 % +2.3 stops, clipped', meters.join('|') == '41 %+0.0 stops|61 %+2.3 stops|96 %clipped', meters);
await js("document.querySelectorAll('.spot button')[1].click()"); await shot('04_spot_meter');
const pinned = Date.now();

// ---------- peaking ----------
await show('edge'); await set({pk: 1, pkc: 2, pks: 5, pkb: 0});
const marked = () => js(`(()=>{const d=A7.grab(1024,576,1,0).data,o=[0,0];for(let y=200;y<300;y++)for(let x=8;x<1016;x++){const p=(y*1024+x)*4;if(d[p+1]>d[p]+60)o[x<516?0:1]++}return o.map(n=>n/100)})()`);
let e = await marked(); ok('peaking marks the 8 sharp edges, not the soft slopes', e[0] >= 8 && e[0] <= 24 && e[1] == 0, e);
await set({pkb: 1}); ok('edges on a grey picture', (await marked())[0] >= 7); await set({pk: 0, pkb: 0});

// ---------- remote control ----------
const cell = n => `#strip [data-n=${n}]`, pend = n => js(`document.querySelector('${cell(n)}').className.includes('pend')`);
await cam({clear: 1});
await click(cell('iso'));
ok('value wheel opens on the present value', await js(`document.querySelector('.wheel .on').textContent=='800'&&Math.round(document.querySelector('.wheel').scrollLeft/78)==1`));
await js("[...document.querySelectorAll('.wheel button')].find(b=>b.textContent=='1600').click()");
ok('chosen value is shown as waiting', await pend('iso') && await text(cell('iso') + ' b') == '1600' && await js("A7.st.set.iso.v") == '800', await text(cell('iso')));
await shot('05_waiting');
ok('until the camera confirms it', await until(`A7.st.set.iso.v=='1600'&&!document.querySelector('${cell('iso')}').className.includes('pend')`, 2000));
await js("const w=document.querySelector('.wheel');w.ontouchstart();w.scrollLeft=78*5;w.scrollLeft=78*6;w.ontouchend()");
ok('turning the wheel sends only the value where it stops', await until("A7.st.set.iso.v=='2500'", 2500));
await cam({set: {iso: {v: '1000'}}}); await until("A7.st.set.iso.v=='1000'"); await wait(500);
ok('a turn at the camera itself moves the wheel', await js("document.querySelector('.wheel .on').textContent") == '1000');
await click(cell('shutter')); ok('shutter also as an angle at 25p', /180°/.test(await text(cell('shutter'))) && /1\/100\s*90°/.test(await text('.wheel')), await text(cell('shutter')));
await js("document.querySelector('.wheel button').click()"); await until("A7.st.set.shutter.v=='30\"'", 1500);
await click(cell('wb')); await js("document.querySelectorAll('.wheel button')[1].click()"); await until("A7.st.set.wb.v=='Underwater Auto'", 1500);
await click(cell('aperture')); await js("document.querySelectorAll('.vals .st')[1].click()");
ok('a value that only knows steps waits too', await pend('aperture')); ok('and is confirmed', await until("A7.st.set.aperture.v=='3.2'&&!A7.pend.aperture", 1500));
await click(cell('aperture')); await click(cell('ev'));
ok('locked value: a mark, a reason, no wheel', await js(`!!document.querySelector('${cell('ev')} svg')&&document.querySelector('#draw').hidden`) && /locked/.test(await text('#toast')), await text('#toast'));
await click(cell('focus')); await js("document.querySelectorAll('.near button')[0].click();document.querySelectorAll('.near button')[4].click()");
await touch('touchStart', await middle('#af')); await wait(120); await touch('touchEnd'); await click('.act'); await wait(300);
l = (await log()).log;
ok('commands arrive as LINK.md says', JSON.stringify(l) == JSON.stringify(['c=set&n=iso&v=1600', 'c=set&n=iso&v=2500', 'c=set&n=shutter&v=30%22', 'c=set&n=wb&v=Underwater%20Auto', 'c=step&n=aperture&by=1', 'c=focus&by=-3', 'c=focus&by=2', 'c=af&on=1', 'c=af&on=0', 'c=photo']), l);
await cam({cfg: {refuse: 'The card is full'}}); await click(cell('iso')); await js("document.querySelectorAll('.wheel button')[7].click()");
ok('a refusal is shown and taken back', await until("document.querySelector('#toast').textContent=='The card is full'&&!A7.pend.iso", 1500));
await cam({cfg: {refuse: '', ignore: 1}}); await js("document.querySelectorAll('.wheel button')[7].click()"); const ignored = Date.now(); await wait(100); await click(cell('iso'));
// record
await cam({cfg: {ignore: 0}}); await click('#rec');
ok('record: "starting" until the camera says so', await text('#rec') == 'starting' && await js("document.querySelector('#frame').hidden"));
ok('then a red frame and the time', await until("!document.querySelector('#frame').hidden&&/^0:0\\d$/.test(document.querySelector('#rec').textContent)", 2000), await text('#rec'));
await wait(1400); ok('time runs', /^0:0[12]$/.test(await text('#rec')), await text('#rec')); await shot('06_recording');
await click('#rec'); ok('"stopping"', await text('#rec') == 'stopping'); ok('stopped', await until("document.querySelector('#rec').textContent=='Record'&&document.querySelector('#frame').hidden", 2000));
await cam({state: {can: ['rec']}, set: {iso: {rw: 0}}});
ok('what the camera no longer offers disappears', await until("!document.querySelector('.act')&&!document.querySelector('.near')&&/lock/.test(document.querySelector('#strip [data-n=iso]').className)", 1500));
await tap(...await place(.9, .85)); ok('without touch focus a tap clears the picture', await until("document.querySelector('#app').classList.contains('clean')", 1000));
await tap(200, 300); ok('and the next one brings everything back', await until("!document.querySelector('#app').classList.contains('clean')", 1000));
await cam({state: {can: ['rec', 'photo', 'af', 'focus', 'touch']}, set: {iso: {rw: 1}}});
await until(`document.querySelector('#toast').textContent.includes('ISO stayed')`, 5600 - (Date.now() - ignored));
ok('a value the camera ignores goes back after 5 s', /ISO stayed at 1000/.test(await text('#toast')), await text('#toast'));

// ---------- the camera's own focus frames, and the faces the app finds ----------
// what the layer above the picture shows in the middle of the edge of a frame; the place is given in parts of the recorded picture
const seenAt = (x, y) => js(`(()=>{const o=document.querySelector('#ov'),k=o.width/o.clientWidth,r=A7.rect(),g=o.getContext('2d'),q=Math.round((r.x+${x}*r.w)*k),p=Math.round((r.y+${y}*r.h)*k);
 let c=[0,0,0,0];for(let i=-4;i<5;i++)for(let j=-4;j<5;j++){const d=g.getImageData(q+i,p+j,1,1).data;if(d[3]>200&&d[0]+d[1]+d[2]>c[0]+c[1]+c[2])c=[...d]}return c.slice(0,3)})()`);
const GREEN = [91, 227, 125], YELLOW = [255, 210, 63], hue = (a, b) => Array.isArray(a) && near(a, b, 25), white = a => Array.isArray(a) && a[3] !== 0 && Math.min(...a) > 180, none = a => Array.isArray(a) && !a[0] && !a[1] && !a[2];
await set({fc: 0, zeb: 0, pk: 0, lut: 0, gd: 0, split: 0, whole: 0, mir: 0, ud: 0, face: 1, afb: 1});
// by cable the camera only says THAT it is in focus: a sign that can be seen, and the sharp places, measured by the page itself
const sign = async () => [await js("document.querySelector('#afs').hidden"), await text('#afs')].join();
await cam({cfg: {pic: 'edge', faces: null}, state: {af: 'ok'}}); await fresh(4);
ok('in focus: the sign, and green squares only on the sharp half', await until("A7.sharp.length>10", 3000) && await js("A7.sharp.every(b=>b[0]<=.51)") && await sign() == 'false,In focus', [await js('A7.sharp.length'), await sign()]);
{const b = await js('A7.sharp[0]'); ok('a square is really drawn', hue(await seenAt(b[0] + b[2] / 2, (b[1] * 680 - 56) / 576), GREEN), b)}
await shot('08b_in_focus');
await set({sh: 0}); await fresh(2); {const b = await js('A7.sharp[0]'); ok('they can be switched off, the sign stays', none(await seenAt(b[0] + b[2] / 2, (b[1] * 680 - 56) / 576)) && await sign() == 'false,In focus')}
await set({sh: 1}); await cam({cfg: {faces: '100,400,100,200,0'}}); ok('a sharp face: only its own frame', await until("A7.sharp.length==1&&Math.abs(A7.sharp[0][2]-.1)<.001", 2000), await js('A7.sharp[0]'));
await cam({cfg: {faces: null, pic: 'flat:120'}}); ok('nothing sharp anywhere: no squares', await until("!A7.sharp.length", 2000));
await cam({state: {af: 'search'}}); ok('searching', await until("document.querySelector('#afs').textContent=='Focusing'", 1500), await sign());
await cam({state: {af: 'fail'}}); ok('not found', await until("document.querySelector('#afs').textContent=='No focus'", 1500), await sign());
await cam({state: {af: ''}}); ok('let go: gone within a second', await until("document.querySelector('#afs').hidden", 1500), await sign());
await cam({cfg: {pic: 'edge'}}); await fresh(4);
await cam({cfg: {boxes: '250,250,100,200,1,1;600,250,100,200,0,2;800,600,100,200,3,0', faces: null}}); await fresh(4);
ok('focus frames: green in focus, yellow searching, white only found', hue(await seenAt(.25, .35), GREEN) && hue(await seenAt(.6, .35), YELLOW) && white(await seenAt(.8, .7)) && none(await seenAt(.45, .35)), [await seenAt(.25, .35), await seenAt(.6, .35), await seenAt(.8, .7)]);
await set({mir: 1}); await fresh(2); ok('they turn with a mirrored picture', hue(await seenAt(.75, .35), GREEN) && none(await seenAt(.25, .35)));
await set({mir: 0}); await cam({cfg: {faces: '100,400,100,200,0'}}); await fresh(4);
ok('the face of the camera counts, not the one the app finds', none(await seenAt(.1, .42)) && hue(await seenAt(.25, .35), GREEN));
await cam({cfg: {boxes: ''}}); await fresh(4);
ok('without one the app shows its own', await js("(()=>{const o=document.querySelector('#ov'),d=o.getContext('2d').getImageData(0,0,o.width,o.height).data;for(let i=3;i<d.length;i+=4)if(d[i]>200)return true;return false})()") && none(await seenAt(.25, .35)));
await cam({cfg: {boxes: '250,250,100,200,1,1', faces: null}}); await set({afb: 0}); await fresh(4); ok('can be switched off', none(await seenAt(.25, .35)));
await set({afb: 1}); await fresh(2); await js("document.querySelector('[data-t=tools]').click();[...document.querySelectorAll('#tabs button')].find(b=>b.textContent=='Focus').click()");
ok('and has its switch under Focus', await js("/Focus frames of the camera/.test(document.querySelector('#rows').textContent)")); await click('#tabs .x');
await cam({cfg: {boxes: null}}); await fresh(4); ok('none sent: none shown', none(await seenAt(.25, .35))); await set({face: 0, sc: ['wave']});

// ---------- keys, still, preview copy ----------
for (const k of ['f', 'z', 'p', 'l', 'w', 'v', 'h', 'g']) await js(`dispatchEvent(Object.assign(new KeyboardEvent('keydown',{key:'${k}'})))`).catch(() => 0);
ok('keys switch the tools', await js("[A7.S.fc,A7.S.zeb,A7.S.pk,A7.S.lut,A7.S.gd].join()+A7.S.sc.join()") == '1,1,1,1,1vec,hist', await js("[A7.S.fc,A7.S.zeb,A7.S.pk,A7.S.lut,A7.S.gd].join()+' '+A7.S.sc.join()"));
await js("dispatchEvent(new KeyboardEvent('keydown',{key:'4'}))"); ok('key 4 takes the first imported LUT', await js("A7.S.ln==A7.luts[0].id"));
await set({fc: 0, zeb: 0, pk: 0, lut: 0, gd: 0, sc: ['wave']});
await js('A7.still(2)'); ok('still as shown: 1024 x 576', await until("document.querySelector('#sheet img')?.naturalWidth==1024&&document.querySelector('#sheet img').naturalHeight==576"));
await js('A7.still(0)'); ok('still from the camera: the untouched JPEG', await until("document.querySelector('#sheet img')?.naturalHeight==680"), await js("fetch(document.querySelector('#sheet img').src).then(r=>r.blob()).then(b=>b.size)") + ' bytes');
await click('#sheet button.b');
await js("A7.S.tab=6;document.querySelector('[data-t=tools]').click();[...document.querySelectorAll('.big')].find(b=>/preview copy/.test(b.textContent)).click()"); await wait(1500);
await shot('07_preview_copy');
await js("[...document.querySelectorAll('.big')].find(b=>/Stop/.test(b.textContent)).click()");
ok('preview copy is a film', await until("document.querySelector('#sheet video')?.videoWidth==1280"), await js("(()=>{const a=document.querySelector('#sheet a');return a.download.replace(/_.*\\./,'_*.')+' '+document.querySelector('#sheet video').videoHeight})()"));
await click('#sheet button.b'); await click('#tabs .x');

// ---------- trouble with the connection ----------
await cam({cfg: {why: 'menu'}}); ok('menu open: says so and dims the old picture', await until("!document.querySelector('#msg').hidden&&/menu/.test(document.querySelector('#msg').textContent)&&document.querySelector('#stage').classList.contains('old')&&getComputedStyle(document.querySelector('#marks')).display=='none'", 3500), await text('#msg'));
await shot('08_menu'); await cam({state: {why: 'Turn the mode dial.'}}); ok('words from the other end come first', await until("document.querySelector('#msg p').textContent=='Turn the mode dial.'", 1500)); await cam({cfg: {why: ''}, state: {why: ''}}); ok('picture comes back', await until("document.querySelector('#msg').hidden", 2500));
await cam({cfg: {slow: .3}}); await wait(2000); const s1 = await js('[A7.count,A7.delay]'); await wait(2400); const s2 = await js('[A7.count,A7.delay]');
ok('slow connection: both requests share the work, nothing piles up', near((s2[0] - s1[0]) / 2.4, 6.3, 1.3) && s2[1] < 700, {per_second: +((s2[0] - s1[0]) / 2.4).toFixed(1), delay_ms: Math.round(s2[1])});
await cam({cfg: {slow: 0, cut: 1}}); await wait(900); await cam({cfg: {cut: 0}}); ok('half pictures do no harm', await fresh(5));
await cam({cfg: {gone: 1}}); ok('camera gone: says so', await until("/No connection/.test(document.querySelector('#msg').textContent)&&!document.querySelector('#msg').hidden", 6000), await text('#msg')); await shot('09_gone');
await cam({cfg: {gone: 0}, restart: 1, pin: 1}); ok('back again: asks for the PIN, because the camera was restarted', await until("!document.querySelector('#gate form').hidden&&!document.querySelector('#gate').hidden", 5000));
await js("document.querySelector('#pin').value='4711';document.querySelector('.go').click()"); ok('and shows the picture', await until("document.querySelector('#gate').hidden&&document.querySelector('#msg').hidden", 4000));
await cam({restart: 1}); await wait(300); ok('picture numbers start again at 1: goes on by itself', await until("!document.querySelector('#stage').classList.contains('old')&&A7.count>0", 6000) && await fresh(4));
ok('a pinned measurement stays', Date.now() - pinned > 5000 && await js("document.querySelectorAll('.spot').length") == 1);
ok('never more than 4 requests at a time', (await log()).most <= 4, (await log()).most);

// ---------- the GPU forgets everything; a processor four times slower with all tools on ----------
await cam({cfg: {pic: 'greys'}}); await set({lut: 0}); await fresh(2);
await js("window.__x=document.querySelector('#cv').getContext('webgl2').getExtension('WEBGL_lose_context');__x.loseContext()"); await wait(300); await js('__x.restoreContext()'); await wait(300); await fresh(3);
ok('picture is back after the GPU lost its memory', near((await row(16, 0, 0)).flat(), G.flatMap(v => [v, v, v]), 1));
await set({fc: 1, zeb: 1, pk: 1, lut: 1, ln: 'auto', gd: 1, sc: ['parade', 'vec']}); await cam({cfg: {pic: 'marks', fps: 30}});
await send('Emulation.setCPUThrottlingRate', {rate: 4}); await wait(500); const c1 = await js('[A7.count,performance.now()]'); await wait(2000); const c2 = await js('[A7.count,performance.now()]');
await send('Emulation.setCPUThrottlingRate', {rate: 1}); const per = (c2[0] - c1[0]) * 1000 / (c2[1] - c1[1]);
ok('all tools and two scopes, processor 4 times slower: pictures per second', per > 27, +per.toFixed(1));
await shot('09b_everything_on'); await set({fc: 0, zeb: 0, pk: 0, lut: 0, gd: 0, sc: ['wave'], asp: 2.39});

// ---------- memory: as many pictures as 60 s at 30 per second ----------
const heap = async () => {await send('HeapProfiler.collectGarbage'); return [await js('performance.memory.usedJSHeapSize/1e6'), await js("document.querySelectorAll('*').length"), await js('__b.made-__b.shut')]};
await cam({cfg: {free: 1}}); await fresh(60); const m0 = await heap(), n0 = await js('__b.made'), t0 = Date.now();
await until(`__b.made>${n0 + 1800}`, 40000); const m1 = await heap();
ok('memory after 1800 more pictures', await js('__b.made') > n0 + 1800 && m1[0] - m0[0] < 1.5 && m1[1] == m0[1] && m1[2] <= 3, {heap_MB: [m0[0], m1[0]].map(v => +v.toFixed(2)), elements: m1[1], open_pictures: m1[2], seconds: Math.round((Date.now() - t0) / 1000)});
await cam({cfg: {free: 0, pic: 'greys'}});

// ---------- other ways to draw ----------
for (const [q, name] of [['2d', 'without WebGL'], ['img', 'without createImageBitmap']]) {
  await send('Page.navigate', {url: url + '/monitor?' + q});
  const seen = await until('window.A7&&A7.count>4');
  if (q == '2d') {ok('settings and imported LUTs are still there after a reload', await js('A7.S.asp==2.39') && await until('A7.luts.length==5'), await js("A7.luts.map(l=>l.name).join(', ')")); await set({asp: 0})}
  // a canvas of WebGL can only be read in the very frame in which it was drawn: a read that came too late is black and is done again
  let g;for (let i = 0; i < 12 && !near(g, [51, 102, 204], 2); i++) g = await js(`new Promise(r=>requestAnimationFrame(()=>{const s=document.querySelector('#cv'),c=document.createElement('canvas');c.width=s.width;c.height=s.height;const g=c.getContext('2d');A7.changed();requestAnimationFrame(()=>{g.drawImage(s,0,0);const k=s.width/s.clientWidth,f=A7.rect();r([3,6,12].map(i=>g.getImageData((f.x+f.w*(i+.5)/16)*k,(f.y+f.h/2)*k,1,1).data[0]))})}))`);
  ok('picture ' + name, seen && near(g, [51, 102, 204], 2), g);
}

// ---------- the camera serves the page itself: Sony's remote control, passed through ----------
const pin = async () => {const seen = await until("document.querySelector('#gate form')?.hidden===false&&!document.querySelector('#gate').hidden", 6000); await js("document.querySelector('#pin').value='4711';document.querySelector('.go').click()"); return seen && await until("document.querySelector('#gate').hidden", 4000)};
await cam({cfg: {relay: 2, pic: 'greys'}, restart: 1, pin: 1, clear: 1}); await send('Page.navigate', {url: url + '/monitor'});
ok('camera without a computer: PIN', await pin());
ok('its own explanation is shown when there is no picture', await until("!document.querySelector('#msg').hidden&&/Ctrl w.. ?Smartphone/.test(document.querySelector('#msg p').textContent)", 4000), await text('#msg'));
await shot('09c_sony_off'); await cam({cfg: {relay: 1}});
ok('switched on at the camera: picture comes', await until("A7.count>5&&document.querySelector('#msg').hidden", 8000) && near((await row(16, 0, 0)).flat(), G.flatMap(v => [v, v, v]), 1));
ok('no delay is claimed that nobody measured', !/ms/.test(await text('#info')) && /\/s/.test(await text('#info')), await js("document.querySelector('#info').innerText.replace(/\\n/g,' | ')"));
await click(cell('iso')); await js("[...document.querySelectorAll('.wheel button')].find(b=>b.textContent=='1600').click()");
ok('ISO over this link', await until("A7.st.set.iso.v=='1600'&&!A7.pend.iso", 3000)); await click(cell('iso'));
await click('#rec'); ok('record over this link', await until("!document.querySelector('#frame').hidden", 3000)); await click('#rec'); ok('and stop', await until("document.querySelector('#frame').hidden", 3000), (await log()).log);
await cam({cfg: {frames: ['ok', [[250, 250, 100, 200, 2, 1]]]}}); ok('the camera tells where its autofocus is: green frame', await until("A7.st.af=='ok'&&A7.pic.f.cam.length==1", 8000) && await fresh(2) && hue(await seenAt(.25, .35), GREEN), await seenAt(.25, .35));
await cam({cfg: {frames: ['', []]}}); ok('and lets go again', await until("A7.st.af==''&&!A7.pic.f.cam.length", 4000)); await cam({cfg: {frames: null}});
await cam({restart: 1, pin: 1}); ok('camera restarted: PIN again, and it works', await pin()); const again = await js('A7.count'); ok('picture again', await until(`A7.count>${again + 5}`, 8000));
await cam({cfg: {relay: 0}, state: {why: ''}});

// ---------- Refocus: choosing afterwards what is sharp in a merged focus stack (only in the full page) ----------
// The made-up stack: left third near (depth 0), middle 0.5, right third far (1), all full of small squares.
const source = await (await fetch(url + '/monitor')).text(), full = source.includes('<full>'), wasTab = await js('A7.S.tab');
const press = t => js(`[...document.querySelectorAll('#panel button,#sheet button')].find(b=>b.textContent=='${t}').click()`), there = t => `[...document.querySelectorAll('#panel button,#sheet button')].some(b=>b.textContent=='${t}')`;
const merge = async (cfg, n) => {
  await cam({cfg}); await js("fetch('/api/lab/do',{method:'POST',headers:{'content-type':'application/x-www-form-urlencoded'},body:'c=open&mode=focus'}).then(r=>r.json())");
  return until(`[...document.querySelectorAll('#panel .md img')].length==${n}&&${there('Choose what is sharp')}`, 6000);
};
await size(1440, 900, 1); await cam({cfg: {lab: 1, pic: 'greys'}, clear: 1}); await send('Page.navigate', {url: url + '/monitor'}); await until('window.A7&&A7.count>3');
await until("document.querySelector('[data-t=tools]')"); await click('[data-t=tools]'); await until("[...document.querySelectorAll('#tabs button')].some(b=>b.textContent=='Sets')");
await js("[...document.querySelectorAll('#tabs button')].find(b=>b.textContent=='Sets').click()");
ok('a focus stack without the files for it: no Refocus', await merge({refocus: 0}, 1) && !await js(there('Refocus')));
await merge({refocus: 1, near: 1}, 2);
if (!full) ok('small page for the camera: no Refocus, not a word of it', !await js(there('Refocus')) && !await js("'refocus' in A7||'lens' in A7") && !/refocus/i.test(source));
else {
  const rest = () => until('A7.rf&&A7.rf.lens&&A7.rf.rest', 9000), dot = (u, v) => js(`(()=>{const r=document.querySelector('.rf canvas').getBoundingClientRect();return[r.left+${u}*r.width,r.top+${v}*r.height]})()`);
  const point = async (u, v) => {const [x, y] = await dot(u, v); for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', {type, x, y, button: 'left', clickCount: 1})};
  const slide = (i, v) => js(`(()=>{const e=document.querySelectorAll('.rf input')[${i}];e.value=${v};e.dispatchEvent(new Event('input'))})()`), key = async (k, code = k) => {for (const type of ['keyDown', 'keyUp']) await send('Input.dispatchKeyEvent', {type, key: k, code, windowsVirtualKeyCode: {ArrowRight: 39, Escape: 27, ' ': 32, r: 82}[k]})};
  // dots between two sides (0 to 1) that differ from the finished picture, and how strong the squares still are there (1 = as before)
  const differ = (a, b) => js(`(async()=>{const L=A7.rf.lens,w=L.w,h=L.h,get=i=>{const c=document.createElement('canvas');c.width=w;c.height=h;const g=c.getContext('2d',{willReadFrequently:true});g.drawImage(i,0,0);return g.getImageData(0,0,w,h).data};
   const id=(await(await fetch('/api/lab/state?after=0')).json()).done[0].id,q=window.__src=window.__src||get(await createImageBitmap(await(await fetch('/api/lab/refocus?f=jpg&id='+id)).blob()));
   L.again();const p=get(L.canvas),sum=[0,0],sq=[0,0];let n=0,m=0;
   for(let y=0;y<h;y++)for(let x=Math.ceil(w*${a});x<w*${b};x++){const k=(y*w+x)*4;m++;if(p[k]!=q[k]||p[k+1]!=q[k+1]||p[k+2]!=q[k+2])n++;[p,q].forEach((s,i)=>{const v=s[k]+s[k+1]+s[k+2];sum[i]+=v;sq[i]+=v*v})}
   const e=[0,1].map(i=>Math.sqrt(sq[i]/m-(sum[i]/m)**2));return[n,+(e[0]/e[1]).toFixed(2)]})()`);
  ok('with them there is one', await js(there('Refocus')));
  await press('Refocus'); ok('Refocus opens the picture, the middle is sharp', await rest() && near(await js('[A7.rf.lens.w,A7.rf.lens.h,A7.rf.goal]'), [960, 640, .5], .01), await js('[A7.rf.lens.w,A7.rf.lens.h,A7.rf.goal]'));
  ok('one line says what it is', /preview of 960 pixels, the full picture stays as it is/.test(await text('.rf p')), await text('.rf p')); await slide(1, 100); await rest(); await shot('13_refocus_middle');
  let d = [await differ(.42, 2 / 3), await differ(0, .3), await differ(.7, 1)]; ok('  the middle is as it was, both sides are soft', d[0][0] == 0 && d[1][1] < .4 && d[2][1] < .4, d);
  await point(1 / 6, .5); ok('a tap sets the depth: near, with a ring', near(await js('A7.rf.goal'), 0, .01) && await js("!!document.querySelector('.rf .ring')"), await js('A7.rf.goal'));
  await rest(); d = [await differ(0, 1 / 3), await differ(.4, 1)]; ok('  the near part is untouched up to its edge, the rest is soft', d[0][0] == 0 && d[1][1] < .4, d); await shot('13_refocus_near');
  ok('  the ring goes after a second', await until("!document.querySelector('.rf .ring')", 1500));
  await point(5 / 6, .5); await rest(); d = [await differ(.75, 1), await differ(0, .3)]; ok('and far', near(await js('A7.rf.goal'), 1, .01) && d[0][0] == 0 && d[1][1] < .4, d); await shot('13_refocus_far');
  await slide(1, 0); await rest(); d = await differ(0, 1); ok('Blur 0 is the finished picture, dot for dot', d[0] == 0 && await js("document.querySelectorAll('.rf output')[1].textContent") == 'All sharp', d);
  const soft = []; for (const v of [10, 20, 40]) {await slide(1, v); await rest(); soft.push((await differ(0, .3))[1])} ok('more Blur is softer', soft[0] > soft[1] + .1 && soft[1] > soft[2] + .1 && soft[2] < .4, soft); await slide(1, 50);
  const speed = await js(`(async()=>{const L=A7.rf.lens,o=L.pass,i=document.querySelectorAll('.rf input')[1];let n=0;L.pass=(...a)=>{o(...a);n+=a[2]==a[3]-1};const t=performance.now();for(let s=0;performance.now()-t<900;s++){i.value=50+40*Math.sin(s/8);i.dispatchEvent(new Event('input'));await new Promise(requestAnimationFrame)}
   L.value(0,0);L.pass=o;return Math.round(1000*n/(performance.now()-t))})()`); ok('at least 20 pictures a second while the slider moves', speed >= 20, speed);
  // keys: the sliders work, the camera's keys rest, Escape closes
  await slide(1, 50); await js("document.querySelectorAll('.rf input')[1].focus()"); await key('ArrowRight'); ok('arrow keys move the slider, the voice reads the value', await js("[document.querySelectorAll('.rf input')[1].value,document.querySelectorAll('.rf input')[1].getAttribute('aria-valuetext')].join()") == '51,51 %');
  await cam({clear: 1}); await key('r', 'KeyR'); await key(' ', 'Space'); await wait(150); ok('R and Space do not reach the camera meanwhile', !(await log()).log.length, (await log()).log);
  ok('a dialog with a name; the page behind it is out of reach', await js("(()=>{const e=document.querySelector('.rf');return e.getAttribute('role')=='dialog'&&!!e.getAttribute('aria-label')&&document.querySelector('#app').inert&&[...e.querySelectorAll('input')].every(i=>i.labels.length)&&!!e.querySelector('canvas').getAttribute('aria-label')})()"));
  await rest(); await press('Save picture'); await until("document.querySelector('#sheet img')?.naturalWidth");
  const file = await js(`(async()=>{const i=document.querySelector('#sheet img'),b=await(await fetch(i.src)).blob(),a=new Uint8Array(await b.arrayBuffer());return[b.type,a[0],a[1],i.naturalWidth,i.naturalHeight,document.querySelector('#sheet a').download,a.length]})()`);
  ok('Save picture gives a JPEG', file[0] == 'image/jpeg' && file[1] == 255 && file[2] == 216 && file[3] == 960 && file[4] == 640 && /^a7-refocus_[\d_-]+\.jpg$/.test(file[5]), file);
  await press('Close'); ok('  and leads back, nothing lost', near(await js('A7.rf.goal'), 1, .01) && await js("!!document.querySelector('.rf canvas')"));
  await js('window.__gone=0;A7.rf.lens.canvas.addEventListener("webglcontextlost",()=>__gone=1)'); await key('Escape'); ok('Escape closes, the graphics memory is given back', await until("document.querySelector('#sheet').hidden&&!A7.rf&&!document.querySelector('#app').inert&&__gone", 2000));
  // the other way round: the last photo is the nearest; Reduce Motion; a phone
  await merge({near: -1}, 3); await send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-reduced-motion', value: 'reduce'}]}); await size(390, 844, 3, 1); await js('delete window.__src');
  await press('Refocus'); await rest(); await slide(1, 100); let [x, y] = await dot(5 / 6, .5); await tap(x, y);
  ok('last photo nearest: Focus goes from near to far all the same; Reduce Motion: at once', near(await js('[A7.rf.at,A7.rf.goal,+document.querySelector(".rf input").value]'), [1, 1, 0], .01), await js('[A7.rf.at,A7.rf.goal,+document.querySelector(".rf input").value]'));
  await rest(); d = [await differ(2 / 3, 1), await differ(0, .6)]; ok('  the near part, now on the right, is untouched up to its edge', d[0][0] == 0 && d[1][1] < .4, d);
  [x, y] = await dot(.5, .5); await touch('touchStart', [x - 20, y]); await touch('touchStart', [x - 20, y], [x + 20, y]); for (let i = 1; i < 6; i++) await touch('touchMove', [x - 20 - 8 * i, y], [x + 20 + 8 * i, y]); await touch('touchEnd');
  ok('two fingers zoom and leave the sharp point alone', await js("document.querySelector('.rf canvas').getBoundingClientRect().width>500&&A7.rf.goal>.99"));
  for (const [w, h, name, dpr, notch] of [[390, 844, 'iphone', 3, 1], [844, 390, 'iphone_side', 3, 1], [320, 548, 'small', 2, 0], [820, 1180, 'ipad_up', 2, 0]]) {
    await size(w, h, dpr, notch); const r = await js(`(()=>{const e=[...document.querySelectorAll('.rf button,.rf input,.rf output,.rf p')].map(e=>[e,e.getBoundingClientRect()]);return[e.filter(([e,r])=>r.left<0||r.right>innerWidth||r.bottom>innerHeight||/BUTTON|INPUT/.test(e.tagName)&&r.height<43.5).map(([e])=>e.textContent||e.tagName),Math.round(100*document.querySelector('.rf .vw').clientHeight/innerHeight)]})()`);
    ok(`  ${w}x${h}: all of it fits`, !r[0].length && r[1] > 45, r); await shot('14_refocus_' + name);
  }
  await js("document.querySelector('.rf .btns button:last-child').click()"); ok('Done closes', await until("document.querySelector('#sheet').hidden&&!A7.rf", 2000)); await send('Emulation.setEmulatedMedia', {features: []});
}
await js(`A7.S.tab=${wasTab};A7.changed()`); await cam({cfg: {lab: 0, refocus: 0, near: 0}, clear: 1});

// ---------- how it looks: demo camera in all sizes ----------
await send('Page.navigate', {url: url + '/monitor?demo'}); await until('window.A7&&A7.count>10');
await set({fc: 0, zeb: 0, pk: 0, lut: 1, ln: 'auto', gd: 1, third: 1, sc: ['wave'], split: 0});
await js("Object.defineProperty(navigator,'wakeLock',{value:undefined,configurable:true});dispatchEvent(new PointerEvent('pointerup'))"); await wait(600);
ok('screen stays on without Wake Lock: film plays, with a silent sound track', await js("(()=>{const v=document.querySelector('body>video');return !!v&&!v.paused&&!v.muted&&v.srcObject.getTracks().map(t=>t.kind).sort().join()=='audio,video'})()"));
ok('demo camera runs without a server', await js("A7.st.link=='demo'") && await js("A7.count>10"));
for (const [w, h, name, dpr, notch] of [[390, 844, 'iphone', 3, 1], [844, 390, 'iphone_side', 3, 1], [667, 331, 'small_side', 2, 0], [320, 548, 'small', 2, 0], [820, 1180, 'ipad_up', 2, 0], [1180, 820, 'ipad', 2, 0], [1440, 900, 'desktop', 1, 0]]) {
  await size(w, h, dpr, notch); await wait(250);
  const r = await js(`(()=>{const bad=[],see=e=>{const r=e.getBoundingClientRect();return r.width?r:null};
   for(const e of document.querySelectorAll('#quick button,#acts button')){const r=see(e);if(!r)continue;const n=e.textContent;if(r.width<44||r.height<43.5)bad.push(n+' small '+Math.round(r.width)+'x'+Math.round(r.height));if(e.scrollWidth>e.clientWidth+1)bad.push(n+' cut');if(r.left<-1||r.right>innerWidth+1||r.top<-1||r.bottom>innerHeight+1)bad.push(n+' outside')}
   for(const e of document.querySelectorAll('#strip button')){const r=see(e);if(r&&(r.width<44||r.height<44))bad.push(e.textContent+' small')}
   if(document.documentElement.scrollWidth>innerWidth)bad.push('page too wide');
   return[bad,Math.round(100*A7.F.w*A7.F.h/innerWidth/innerHeight)]})()`);
  ok(`${w}x${h}: nothing cut off or too small`, !r[0].length, r[0].length ? r[0] : 'picture takes ' + r[1] + ' % of the screen');
  await shot('10_' + name);
  await js("document.querySelector('[data-t=tools]').click()"); await wait(120);
  const t = await js(`[0,1,2,3,4,5].flatMap(i=>{document.querySelectorAll('#tabs button')[i].click();const R=document.querySelector('#rows');return[...R.querySelectorAll('button,select,input')].filter(e=>{const r=e.getBoundingClientRect();return e.closest('.seg')&&(e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1)||r.height<43.5||r.width<43.5||r.right>innerWidth+1||r.right>R.getBoundingClientRect().right+1}).map(e=>(e.textContent||e.dataset.k)+' '+Math.round(e.getBoundingClientRect().width)+'x'+Math.round(e.getBoundingClientRect().height))})`);
  ok('  tools panel too', !t.length && await js("document.querySelector('#rec').getBoundingClientRect().width>0"), t.slice(0, 4));
  if (name == 'iphone' || name == 'desktop') for (const i of [1, 2, 3, 4, 5]) {await js(`document.querySelectorAll('#tabs button')[${i}].click()`); await shot('12_' + name + '_' + i)}
  await js("document.querySelectorAll('#tabs button')[0].click()"); await shot('11_' + name + '_tools');
  const il = await js("[document.querySelector('#info').scrollWidth,document.querySelector('#info').clientWidth,document.querySelector('#info').innerText.replace(/\\n/g,' | ')]"); ok('  information line fits', il[0] <= il[1], il);
  await click('#tabs .x');
}
ok('no errors in the page', !errors.length, errors.slice(0, 5));
console.log(`\n${good} checks passed, ${bad} failed`);
await Promise.race([send('Browser.close', {}, undefined), wait(1000)]);
end(bad ? 1 : 0);
