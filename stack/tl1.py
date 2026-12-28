import sys,os,shutil; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth, time, subprocess
from stackphotos import exif, color, timelapse as tl
from stackphotos.talk import Talk
W,H=1200,800; n=int(sys.argv[1]) if len(sys.argv)>1 else 48; jpg='jpg' in sys.argv; still='steps' not in sys.argv
rng=np.random.default_rng(7); base=synth.scene(W,H,12)*.5; clouds=cv2.GaussianBlur(synth.scene(W*3,H,13),(0,0),12); base[:20,:,:]=1.6   # a strip that is always burnt out
sun=-1.0*np.arange(n)/n if not still else .1*np.sin(np.arange(n)/9); fl=rng.normal(size=n)*.08
ev=np.zeros(n) if still else np.round(-sun*3)/3                          # automatic exposure follows in thirds of a stop
d='syn/tl_%s_%s'%('jpg' if jpg else 'raw','still' if still else 'steps'); os.makedirs(d,exist_ok=True); shots=[]; light=[]
for i in range(n):
    v=base.copy(); v[60:330]=clouds[60:330,i*23:i*23+W]*.7; x=int(i*W/n); v[420:560,max(x-90,0):x+90]=(.9,.85,.8)   # clouds, and a big thing driving through
    k=2.0**(sun[i]+fl[i]); light.append(sun[i]+ev[i])
    p='%s/T%03d.%s'%(d,i,'JPG' if jpg else 'dng')
    if jpg: synth.write_jpg(p,color.develop((v*k*2.0**ev[i]).astype(np.float32),synth.CAM,'srgb',8),synth.later(5*i),.01*2.0**ev[i])
    else: synth.write_dng(p,synth.sensor(v,k*2.0**ev[i],15000,3,np.random.default_rng(i)),synth.later(5*i),.01*2.0**ev[i])
    shots.append(exif.read(p))
def look(film,name):
    out='syn/tl_%s.mov'%name
    if os.path.exists(out): os.unlink(out)
    os.rename(film.part,out); c=cv2.VideoCapture(out); L=[]; first=None
    while True:
        ok,f=c.read()
        if not ok: break
        first=f if first is None else first; g=color.decode(f[..., ::-1]/255.)[600:780].mean((1,2)); L.append(np.log2(color.untone(np.float32(g))).mean())
    print('  ',name,subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_name,profile,pix_fmt,width,height,color_space,color_primaries,color_transfer,color_range,r_frame_rate,nb_frames','-of','csv=p=0',out],capture_output=True,text=True).stdout.strip(),'%.1f MB'%(os.path.getsize(out)/1e6)); return np.array(L),first
t=time.time(); r=tl.timelapse(shots,Talk(True),'syn'); dt=time.time()-t; a,f=look(r['film'],'even'); r0=tl.timelapse(shots,Talk(True),'syn',even=False); b,f0=look(r0['film'],'plain')
F=lambda v: tl.flicker(np.diff(v)); print('flicker measured by the tool: %.4f -> %.4f stops; in the decoded video: %.4f -> %.4f; %.1f s for %d photos'%(r['before'],r['after'],F(b),F(a),dt,n))
real=np.array(light); real=real-real.mean(); want=tl.smooth(np.array(light)+fl,20 if still else 40); print('course kept: correlation with the real light %.3f; largest step between frames %.3f before, %.3f after'%(np.corrcoef(a,want)[0,1],np.abs(np.diff(b)).max(),np.abs(np.diff(a)).max()))
i=0; still_pic=color.develop(cv2.resize(__import__('stackphotos.frames',fromlist=['Photo']).Photo(shots[0]).ready().rgb(),(W,H)),synth.CAM,'srgb',8) if not jpg else cv2.imread(shots[0].path)[...,::-1]
print('first frame against the photo itself: mean difference (R,G,B) in 8-bit levels',np.round((f0[...,::-1].astype(float)-still_pic).mean((0,1)),2),'burnt strip',f0[5:15].mean((0,1)).round(1))
