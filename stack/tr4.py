import re
src=open('tr1.py').read().replace("comet=comet)","comet=comet,ground=GROUND)").replace("import exif,","import exif,")
import os,sys; GROUND='average'
exec(src.split("plain=np.max(")[0])
g=S.ground[...,0]; m=r['sky']; print('sky found' if m is not None else 'NO SKY')
M=cv2.resize(m,(w,h),interpolation=cv2.INTER_LINEAR); t=1-g; b=(M>.5); T=t>.5; print('sky mask: right %.4f of the picture; sky missed %.4f, land taken for sky %.4f'%((b==T).mean(),(T&~b).mean(),(~T&b).mean()))
truth=np.load('syn/n_truth.npy') if os.path.exists('syn/n_truth.npy') else S.truth(8); f=lambda a: color.encode(np.clip(a,0,1))
land=(g==1); e=np.abs(f(img)-f(truth)).max(2)[land]; print('land against the truth: mean error %.4f, largest %.3f (car lights must be gone)'%(e.mean(),np.quantile(e,.9999)))
C=lambda a: color.develop(np.clip(a*3,0,1).astype(np.float32),synth.CAM,'srgb',8)[...,::-1]
cv2.imwrite('out/v9.jpg',np.concatenate([C(img),np.repeat((M*255).astype(np.uint8)[...,None],3,2)],1),[cv2.IMWRITE_JPEG_QUALITY,90])
