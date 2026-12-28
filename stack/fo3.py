from fo2 import *
lv=4; w0,h0=S.size
shapes=[(h0,w0)]
for _ in range(lv-1): shapes.append(((shapes[-1][0]+1)//2,(shapes[-1][1]+1)//2))
k=5
idx=[np.full(s,k,np.uint8) for s in shapes]; sure=[np.ones(s,np.float32) for s in shapes]; lo=np.zeros((h0,w0),np.uint16); hi=np.full((h0,w0),65535,np.uint16)
o=focus._shares; focus._shares=sharesw(0.01,0.01); img=focus.build(S,moves,gain,idx,sure,T); focus._shares=o
ref_=frames.unroot(focus._warped(S.load(k),moves[k],gain[k])[0].copy(),np.float32(S.soft),np.float32(1.0))
d=np.abs(img-ref_); print('rebuild of one photo: largest difference',d.max(),'mean',d.mean())
# truth of that photo
zt=np.clip(view(synth.depth_view(L,zs[k],strength),Hs[ref]),0,1); f=lambda x: color.encode(np.clip(x,0,1))
print('one warped photo against its own truth %.2f dB'%synth.psnr(ref_,zt,24)); raw=S.load(k).rgb(); zt2=np.clip(view(synth.depth_view(L,zs[k],strength),Hs[k]),0,1); print('before warping %.2f'%synth.psnr(raw,zt2,24))
idx,sure=focus.choose(S,moves,gain,T,lv)
# best possible choice of photo per pixel (knowing the truth)
al=np.stack([focus._warped(S.load(i),moves[i],gain[i])[0] for i in range(n)]); al=np.stack([frames.unroot(a.copy(),np.float32(S.soft),np.float32(1.0)) for a in al])
e=np.stack([cv2.GaussianBlur(((f(a)-f(truth))**2).mean(2),(0,0),2) for a in al]); best=e.argmin(0); print('best possible photo per pixel',P(np.take_along_axis(al,best[None,...,None],0)[0]))
sel=idx[0]; print('this index, single pixels',P(np.take_along_axis(al,sel[None,...,None].astype(int),0)[0])); 
m=np.stack([(sel==i) for i in range(n)]); print('chosen photo off by (mean) %.2f, share off by >2: %.2f'%(np.abs(best-sel.astype(int)).mean(),(np.abs(best-sel.astype(int))>2).mean()))
np.save('out/fo_best.npy',best.astype(np.uint8)); np.save('out/fo_sel.npy',sel); q=lambda a: cv2.applyColorMap(np.uint8(a*(255//n)),cv2.COLORMAP_TURBO)
cv2.imwrite('out/v5.png',np.concatenate([q(best),q(sel),q(cv2.resize(idx[2],(w0,h0),interpolation=cv2.INTER_NEAREST))],1))
o=focus._shares; focus._shares=sharesw(0.01,0.01); img=focus.build(S,moves,gain,idx,sure,T); focus._shares=o
single=np.take_along_axis(al,sel[None,...,None].astype(int),0)[0]
D=lambda a: np.clip(np.abs(f(a)-f(truth)).max(2)*4*255,0,255).astype(np.uint8)
cv2.imwrite('out/v6.png',np.concatenate([D(single),D(img)],1))
# signed low-frequency error
for name,a in (('single',single),('pyramid',img)):
    lf=cv2.GaussianBlur(f(a)-f(truth),(0,0),4); print(name,'low-frequency error rms %.4f'%np.sqrt((lf**2).mean()),'fine error rms %.4f'%np.sqrt(((f(a)-f(truth)-lf)**2).mean()))
