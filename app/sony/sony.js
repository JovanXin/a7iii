// ---------- 9. The camera serves this page itself ----------
// The Wi-Fi Sync mod hands everything under /api/sony/PORT/ to Sony's own remote control in the camera ("Ctrl w/ Smartphone").
// This turns it into the answers the Mac app gives, so nothing else in this page has to know the difference.
function sonyCamera(){
 const HELP='On the camera: MENU, Network, Ctrl w/ Smartphone: On. This device has to be in the Wi-Fi named DIRECT-xxxx:ILCE-7M3.';
 const S={camera:'ILCE-7M3',link:'mod',size:[640,424],area:[0,0,640,424],mode:'',movie:0,rec:0,busy:'',battery:-1,min:-1,shots:-1,format:'',profile:'',log:'',lens:'',mm:-1,set:{},can:[],why:'Looking for the camera. '+HELP};
 let v=1,said='',recAt=0,port=10000,base='/sony',apis=new Set,cur={},opt={},step=1/3,lo=0,hi=0,kelvin=-1,img=null,n=0,at=0,dark='starting',on=0,spots=null,spotsAt=0;
 const ears=new Set,shout=()=>[...ears].forEach(f=>f());
 const hear=ms=>new Promise(r=>{const f=()=>{clearTimeout(t);ears.delete(f);r()},t=setTimeout(f,ms);ears.add(f)});
 const json=x=>new Response(JSON.stringify(x),{headers:{'Content-Type':'application/json'}}),head=()=>key?{'X-Sync-Key':key}:{};
 // one question; the answer is {ok: text} or {error: Sony's number, -1 = nobody there, -2 = no answer in time}
 async function get(path,ms,body){
  const c=new AbortController,t=setTimeout(()=>c.abort(),ms);
  try{
   const r=await fetch('/api/sony/'+path,{cache:'no-store',credentials:'same-origin',headers:head(),signal:c.signal,...(body?{method:'POST',body}:{})});
   if(r.status==401)door();
   return r.ok?{ok:await r.text()}:{error:-1};
  }catch(e){return{error:c.signal.aborted?-2:-1}}finally{clearTimeout(t)}
 }
 async function call(method,params=[],version='1.0',ms=5000){
  const r=await get(port+base+'/camera',ms,JSON.stringify({method,params,id:1,version}));
  if(r.error)return r;
  try{const j=JSON.parse(r.ok);return j.error?{error:j.error[0]||-3}:{result:j.result||j.results||[]}}catch(e){return{error:-3}}
 }
 async function find(){
  const d=await get('64321/dd.xml',3000);
  if(d.ok)for(const b of d.ok.split('X_ScalarWebAPI_Service>')){
   const m=b.includes('>camera<')&&/ActionList_URL>\s*(http:[^<\s]+)/.exec(b);
   if(m){const u=new URL(m[1]);port=u.port||80;base=u.pathname.replace(/\/$/,'');return 1}
  }
  for(const p of[10000,8080]){port=p;base='/sony';if((await call('getVersions',[],'1.0',2000)).result)return 1}
  return 0;
 }
 function tell(){
  S.set={};S.can=[];
  for(const[k,m]of[['iso','setIsoSpeedRate'],['shutter','setShutterSpeed'],['aperture','setFNumber'],['ev','setExposureCompensation'],['wb','setWhiteBalance'],['focus','setFocusMode']])
   if(cur[k]!=null){const o=opt[k]||[];S.set[k]={v:cur[k],o,rw:apis.has(m)&&o.length?1:0}}
  for(const[c,...m]of[['rec','startMovieRec','stopMovieRec'],['photo','actTakePicture'],['af','actHalfPressShutter'],['touch','setTouchAFPosition']])if(m.some(x=>apis.has(x)))S.can.push(c);
  const[w,h]=S.size,f=Math.min(h,Math.round(w*9/16));S.area=S.movie||S.rec?[0,h-f>>1,w,f]:[0,0,w,h];
  const t=JSON.stringify(S);if(t!=said){said=t;v++;shout()}
 }
 function down(t){apis=new Set;cur={};opt={};img=null;dark='off';Object.assign(S,{rec:0,busy:'',af:'',why:t});tell()}
 const ev=i=>i?(i>0?'+':'')+(i*step).toFixed(1):'0.0';
 function heard(list){
  for(const e of list.flat(9)){
   if(!e||!e.type)continue;
   const take=(k,a,b)=>{if(typeof e[a]=='string')cur[k]=e[a];if(Array.isArray(e[b])&&e[b].length)opt[k]=e[b]};
   switch(e.type){
   case'availableApiList':if(e.names)apis=new Set(e.names);break;
   case'cameraStatus':{const c=e.cameraStatus||'',r=c=='MovieRecording'||c=='MovieWaitRecStop'?1:0;if(r&&!S.rec)recAt=now();S.rec=r;S.busy=c=='StillSaving'||c=='MovieSaving'?'writing':'';break}
   case'isoSpeedRate':take('iso','currentIsoSpeedRate','isoSpeedRateCandidates');break;
   case'shutterSpeed':take('shutter','currentShutterSpeed','shutterSpeedCandidates');break;
   case'fNumber':take('aperture','currentFNumber','fNumberCandidates');break;
   case'focusMode':take('focus','currentFocusMode','focusModeCandidates');break;
   case'exposureCompensation':
    if(e.stepIndexOfExposureCompensation)step=e.stepIndexOfExposureCompensation==2?.5:1/3;
    if(e.minExposureCompensation!=null)lo=e.minExposureCompensation;if(e.maxExposureCompensation!=null)hi=e.maxExposureCompensation;
    if(e.currentExposureCompensation!=null)cur.ev=ev(e.currentExposureCompensation);
    if(hi>lo&&hi-lo<100)opt.ev=Array.from({length:hi-lo+1},(_,i)=>ev(lo+i));break;
   case'whiteBalance':{const m=e.currentWhiteBalanceMode;if(e.currentColorTemperature>0)kelvin=e.currentColorTemperature;if(m)cur.wb=m=='Color Temperature'&&kelvin>0?kelvin+'K':m=='Auto WB'?'AWB':m;break}
   case'exposureMode':{const m=e.currentExposureMode||'';S.mode={'Program Auto':'P',Aperture:'A',Shutter:'S',Manual:'M','Intelligent Auto':'Auto','Superior Auto':'Auto'}[m]||m;break}
   case'shootMode':S.movie=/^(movie|looprec)$/.test(e.currentShootMode)?1:0;break;
   case'batteryInfo':{const b=(e.batteryInfo||[e]).find(b=>b.levelDenom>0&&b.levelNumer>=0);if(b)S.battery=Math.round(b.levelNumer*100/b.levelDenom);break}
   case'storageInformation':if(e.recordTarget!==false){if(e.numberOfRecordableImages!=null)S.shots=e.numberOfRecordableImages;if(e.recordableTime!=null)S.min=e.recordableTime}
   }
  }
 }
 // choices that did not come with the news
 async function choices(){
  for(const[k,m]of[['iso','getAvailableIsoSpeedRate'],['shutter','getAvailableShutterSpeed'],['aperture','getAvailableFNumber']])
   if(!opt[k]&&apis.has(m)){const r=(await call(m)).result;if(r&&Array.isArray(r[1]))opt[k]=r[1]}
  if(!opt.wb&&apis.has('getAvailableWhiteBalance')){
   const r=(await call('getAvailableWhiteBalance')).result;
   if(r&&Array.isArray(r[1]))opt.wb=r[1].flatMap(w=>{const m=w.whiteBalanceMode,g=w.colorTemperatureRange||[];
    return m=='Color Temperature'&&g.length==3?[2500,3200,4300,5000,5600,6500,7500,9900].filter(k=>k<=g[0]&&k>=g[1]).map(k=>k+'K'):m=='Auto WB'?'AWB':m||[]});
  }
 }
 const dims=b=>{for(let i=2;i<b.length-9;){if(b[i]!=255)return;const m=b[i+1];if(m>=192&&m<195)return[b[i+7]<<8|b[i+8],b[i+5]<<8|b[i+6]];i+=2+(b[i+2]<<8|b[i+3])}};
 // Sony's stream: 136 bytes of head (FF type ... 24 35 68 79 size padding ...), then a JPEG
 async function pictures(){
  if(on||!(apis.has('startLiveview')||apis.has('stopLiveview')))return;
  on=1;const c=new AbortController;let t;
  const alive=()=>{clearTimeout(t);t=setTimeout(()=>c.abort(),4000)};
  try{
   const l=(await call('startLiveview')).result;if(!l||!l[0])return;
   const u=new URL(l[0]);alive();
   const r=await fetch('/api/sony/'+(u.port||80)+u.pathname+u.search,{cache:'no-store',credentials:'same-origin',headers:head(),signal:c.signal});if(!r.ok)return;
   const rd=r.body.getReader();let b=new Uint8Array(1<<20),z=0;
   for(;;){
    const{done,value}=await rd.read();if(done)break;
    if(z+value.length>b.length){const g=new Uint8Array(2*(z+value.length));g.set(b.subarray(0,z));b=g}
    b.set(value,z);z+=value.length;
    let i=0,j=null;
    while(z-i>=136){
     if(b[i]!=255||b[i+8]!=0x24||b[i+9]!=0x35||b[i+10]!=0x68||b[i+11]!=0x79){i++;continue}
     const s=b[i+12]<<16|b[i+13]<<8|b[i+14],p=i+136,e=p+s+b[i+15];
     if(s>4e6){i++;continue}
     if(e>z)break;
     if(b[i+1]!=1){i=e;continue}
     if(s>4&&b[p]==255&&b[p+1]==216&&b[p+s-2]==255&&b[p+s-1]==217){j=b.slice(p,p+s);i=e}else i++;      // broken: look for the next head
    }
    if(i){b.copyWithin(0,i,z);z-=i}
    if(j){
     alive();const d=dims(j);if(d&&d+''!=S.size+''){S.size=d;tell()}
     img=new Blob([j],{type:'image/jpeg'});n++;at=Math.round(now());dark='';shout();
    }
   }
  }catch(e){}finally{clearTimeout(t);c.abort();on=0;if(!dark)dark='starting';setTimeout(pictures,500)}
 }
 async function loop(){
  for(let first=1;;first=0){
   if(!first)await nap(1000);
   if(!await find()){down('The camera does not answer yet. '+HELP);continue}
   const w=(await call('getVersions')).result,l=(await call('getAvailableApiList')).result;
   let ver=['1.3','1.2','1.1','1.0'].find(x=>w&&w[0]&&w[0].includes(x))||'1.0',poll=false,bad=0;
   if(!l||!Array.isArray(l[0])){down('The camera does not answer properly. '+HELP);continue}
   apis=new Set(l[0]);if(apis.has('startRecMode'))await call('startRecMode');
   dark='starting';
   while(bad<3){
    const r=await call('getEvent',[poll],ver,poll?25000:5000);
    if(r.result){bad=0;poll=true;heard(r.result);await choices();S.why='';tell();pictures()}
    else if(r.error==-2&&poll){poll=false;bad++}
    else if(r.error==2)poll=false;
    else if([6,12,14].includes(r.error)){ver='1.0';bad++}
    else if(r.error==40402){await nap(500);poll=false}
    else{bad++;poll=false;await nap(300)}
   }
   down('The connection to the camera broke. '+HELP);
  }
 }
 // Sony's server does not tell where the autofocus is, the mod does: the camera's own focus frames. Asked only while pictures come and somebody looks,
 // less often on a slow way and while there has been nothing to show for 10 s.
 async function focusFrames(){
  for(let rest=500,busy=now();;await nap(rest)){
   rest=500;if(!on||dark||typeof document!='undefined'&&document.hidden)continue;
   const t=now(),c=new AbortController,k=setTimeout(()=>c.abort(),2000);
   try{
    const r=await fetch('/api/cam/state',{cache:'no-store',credentials:'same-origin',headers:head(),signal:c.signal}),j=r.ok?await r.json():{};
    if(Array.isArray(j.boxes)){
     spots=j.boxes.map(b=>b.join()).join(';');spotsAt=now();if(spots||j.af)busy=spotsAt;
     rest=clamp(120+2*(spotsAt-t),spotsAt-busy>1e4||typeof framesOff!='undefined'&&framesOff()?400:0,1000);
     if((S.af||'')!=(j.af||'')){S.af=j.af||'';tell()}
    }else{spots=null;rest=5000}
   }catch(e){spots=null;rest=2000}
   clearTimeout(k);
  }
 }
 async function act(q){
  const go=async(m,p=[])=>{if(!apis.has(m))return'The camera does not offer this right now';const r=await call(m,p,'1.0',7000);return r.result?'':r.error<0?'The camera did not answer':'The camera refused (error '+r.error+')'};
  const put=(k,x)=>{
   if(k=='ev')return go('setExposureCompensation',[lo+opt.ev.indexOf(x)]);
   if(k=='wb')return go('setWhiteBalance',/^\d+K$/.test(x)?['Color Temperature',true,parseInt(x)]:[x=='AWB'?'Auto WB':x,false,-1]);
   const m={iso:'setIsoSpeedRate',shutter:'setShutterSpeed',aperture:'setFNumber',focus:'setFocusMode'}[k];
   return m?go(m,[x]):'Cannot be changed over Wi-Fi';
  };
  const s=S.set[q.n]||{},o=s.rw?s.o:[],x=+q.x,y=+q.y;
  switch(q.c){
  case'rec':return S.can.includes('rec')?go(q.on=='1'?'startMovieRec':'stopMovieRec'):'Set the mode dial of the camera to Movie';
  case'photo':return S.can.includes('photo')?go('actTakePicture'):'Photos are not possible in this mode';
  case'af':return go(q.on=='1'?'actHalfPressShutter':'cancelHalfPressShutter');
  case'touch':return x>=0&&x<=1&&y>=0&&y<=1?go('setTouchAFPosition',[x*100,y*100]):'Outside the picture';
  case'set':return o.includes(q.v)?put(q.n,q.v):'Cannot be changed now';
  case'step':{const i=o.indexOf(s.v),j=i+ +q.by;return i>=0&&Math.abs(q.by)==1&&o[j]!=null?put(q.n,o[j]):'Cannot step that now'}
  }
  return'Not possible over Wi-Fi';
 }
 loop();focusFrames();
 return async(path,o={})=>{
  const u=new URL(path,location.href),a=+u.searchParams.get('after')||0,t=now();
  if(u.pathname.endsWith('/live')){
   while(n<=a&&now()-t<990)await hear(1000-(now()-t));
   return img&&n>a?new Response(img,{headers:{'X-Frame':n,'X-Time':at,...(spots!=null&&now()-spotsAt<1200?{'X-Boxes':spots}:{})}}):new Response(null,{status:204,headers:{'X-Why':dark||'busy'}});
  }
  if(u.pathname.endsWith('/state')){
   while(v==a&&now()-t<3990)await hear(4000-(now()-t));
   return json({v,...S,rec_s:S.rec?Math.floor((now()-recAt)/1000):0});
  }
  if(!u.pathname.endsWith('/do'))return json({});
  const no=await act(Object.fromEntries(new URLSearchParams(o.body)));
  return json(no?{ok:0,why:no}:{ok:1});
 };
}
