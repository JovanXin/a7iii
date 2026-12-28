# colours: a chart through the film writer and back, decoded by ffmpeg at 16 bit
import sys,os,subprocess; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, synth
from stackphotos import timelapse as tl
rng=np.random.default_rng(1); h,w=256,384; chart=np.repeat(np.repeat((rng.random((8,12,3))*.9+.05),32,0),32,1); chart[:32,:32]=1; chart[:32,32:64]=0; chart[:32,64:96]=.5
a=(chart*65535).round().astype(np.uint16); f=tl.Film('syn',(w,h),25)
for _ in range(5): f.add(a)
f.close(); p=f.save('syn','chart',None,None)[0]
raw=subprocess.run(['ffmpeg','-v','error','-i',p,'-vf','scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int','-pix_fmt','rgb48le','-f','rawvideo','-frames:v','1','-'],capture_output=True).stdout
b=np.frombuffer(raw,np.uint16).reshape(h,w,3); c=lambda v: v[8:24:,8:24]
e=[(b[y*32+8:y*32+24,x*32+8:x*32+24].astype(float).mean((0,1))-a[y*32+16,x*32+16])/257 for y in range(8) for x in range(12)]
print('chart: error in 8-bit levels: mean %s, largest %.2f'%(np.round(np.mean(e,0),3),np.abs(e).max()),'white',b[16,16]/257,'black',b[16,48]/257)
print(subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_name,codec_tag_string,profile,pix_fmt,color_range,color_space,color_primaries,color_transfer,r_frame_rate','-of','csv=p=0',p],capture_output=True,text=True).stdout.strip()); os.unlink(p)
