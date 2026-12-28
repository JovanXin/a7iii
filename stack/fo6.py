from fo2 import *
one=sharesw(0.01,0.01); lv=4
al=np.stack([frames.unroot(focus._warped(S.load(i),moves[i],gain[i])[0].copy(),np.float32(S.soft),np.float32(1.0)) for i in range(n)])
f=lambda x: color.encode(np.clip(x,0,1))
e=np.stack([cv2.GaussianBlur(((f(a)-f(truth))**2).mean(2),(0,0),2) for a in al]); best=e.argmin(0); orc=np.take_along_axis(al,best[None,...,None],0)[0]; print('best possible choice per pixel'.ljust(34),P(orc))
def simple(a,s=3):
    e=np.stack([cv2.GaussianBlur(np.abs(cv2.Laplacian(np.sqrt(np.maximum(v@focus.LUMA,0)),cv2.CV_32F)),(0,0),s) for v in a]); k=e.argmax(0); return np.take_along_axis(a,k[None,...,None],0)[0]
smp=simple(al); print('simple'.ljust(34),P(smp)); print('simple, blur 6'.ljust(34),P(simple(al,6))); print('mean'.ljust(34),P(al.mean(0)))
img=run(name='tool')
D=lambda a: np.clip(np.abs(f(a)-f(truth)).max(2)*4*255,0,255).astype(np.uint8)
cv2.imwrite('out/v6.png',np.concatenate([D(smp),D(img)],1)); C=lambda a: color.develop(a.astype(np.float32),synth.CAM,'srgb',8)[...,::-1]
def crop(x,y,s=200,z=3): return np.concatenate([cv2.resize(C(a)[y:y+s*3//4,x:x+s],None,fx=z,fy=z,interpolation=cv2.INTER_NEAREST) for a in (truth,smp,img)],1)
cv2.imwrite('out/v7.jpg',np.concatenate([crop(650,140),crop(640,330),crop(1000,60),crop(300,480)],0),[cv2.IMWRITE_JPEG_QUALITY,93])
