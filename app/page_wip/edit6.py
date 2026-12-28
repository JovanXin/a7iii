p='monitor.html';s=open(p,encoding='utf8').read()
def r(a,b,n=1):
    global s
    c=s.count(a); assert c==n,(c,a[:90]); s=s.replace(a,b)
a=s.index("// Keep the screen on. Over plain http");b=s.index("addEventListener('pointerup',stayAwake);")
s=s[:a]+"""// Keep the screen on. Over plain http there is no Wake Lock; there a tiny film does it. Safari counts it only
// when it has a sound track and is not muted, so it gets a silent one. Both ways need a first touch.
let awake=0,film=null;
function stayAwake(){
 if(awake)return;
 awake=1;
 if(navigator.wakeLock){navigator.wakeLock.request('screen').then(l=>l.addEventListener('release',()=>awake=0),()=>awake=0);return}
 if(!film){
  const c=mk('canvas');if(!c.captureStream)return;
  c.width=c.height=16;const g=c.getContext('2d'),t=c.captureStream(2);let n=0;
  film=mk('video');film.playsInline=true;film.setAttribute('playsinline','');
  try{film.sound=new(window.AudioContext||window.webkitAudioContext)();film.sound.createMediaStreamDestination().stream.getTracks().forEach(x=>t.addTrack(x))}catch(e){film.muted=true}
  setInterval(()=>{g.fillStyle=n++&1?'#000':'#010101';g.fillRect(0,0,16,16)},500);
  film.style.cssText='position:fixed;left:0;top:0;width:2px;height:2px;opacity:.01;pointer-events:none';
  film.srcObject=t;document.body.append(film);
 }
 if(film.sound)film.sound.resume();
 film.play().catch(()=>awake=0);
}
"""+s[b:]
r("wakeUp();if(awake)stayAwake();dirty()","wakeUp();if(film||navigator.wakeLock){awake=0;stayAwake()}dirty()")
open(p,'w',encoding='utf8').write(s)
p='test_monitor.mjs';s=open(p,encoding='utf8').read()
r("ok('demo camera runs without a server',","""await js("Object.defineProperty(navigator,'wakeLock',{value:undefined,configurable:true});dispatchEvent(new PointerEvent('pointerup'))"); await wait(600);
ok('screen stays on without Wake Lock: film plays, with a silent sound track', await js("(()=>{const v=document.querySelector('body>video');return !!v&&!v.paused&&!v.muted&&v.srcObject.getTracks().map(t=>t.kind).sort().join()=='audio,video'})()"));
ok('demo camera runs without a server',""")
open(p,'w',encoding='utf8').write(s)
p='README.md';s=open(p,encoding='utf8').read()
r("- Over plain http there is no Wake Lock; a tiny silent film keeps the screen on after the first touch.","- Over plain http there is no Wake Lock; after the first touch a tiny film with a silent sound track keeps the screen on (a muted one does not in Safari's engine). Music from other apps on the phone may stop.")
r("Not covered: a real camera, a real iPhone or iPad, and whether the screen stays on there.","Not covered: a real camera, and a real iPhone, iPad or Android phone.")
open(p,'w',encoding='utf8').write(s)
