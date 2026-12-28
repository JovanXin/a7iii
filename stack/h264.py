import sys,os,subprocess; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, shutil, test_timelapse as t; from stackphotos import timelapse; from stackphotos.talk import Talk
shutil.rmtree('syn/h',ignore_errors=True); os.makedirs('syn/h'); s=t.series('syn/h/s',False,False)
for name,f in (('prores',timelapse.find_ffmpeg),('h264',lambda: None)):
    timelapse.find_ffmpeg=f; r=timelapse.timelapse(s,Talk(True),'syn/h'); p,=r['film'].save('syn/h',name,s[0],''); c=cv2.VideoCapture(p); fr=[]
    while True:
        ok,x=c.read()
        if not ok: break
        fr.append(x)
    a,first=t.watch(p); print(name,os.path.basename(p),'%.1f MB'%(os.path.getsize(p)/1e6),len(fr),'white strip rows 4-14: min',[int(x[4:14].min()) for x in fr[:3]],'mean %.2f'%fr[0][4:14].mean(),'; land mean',fr[5][-100:].mean((0,1)).round(2),'flicker %.4f'%max(timelapse.flicker(np.diff(a[:,k])) for k in range(3)))
    print('  ',subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_name,profile,pix_fmt,color_range,color_space,color_transfer,color_primaries,bit_rate,nb_frames','-of','csv=p=0',p],capture_output=True,text=True).stdout.strip()); cv2.imwrite('syn/h_%s.png'%name,fr[5][300:600,300:900])
shutil.rmtree('syn/h')
