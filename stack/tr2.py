exec(open('tr1.py').read().split("plain=np.max(")[0])
S_=S; truth=np.load('syn/n_truth.npy'); f=lambda a: color.encode(np.clip(a,0,1))
fr=[S.frame(i) for i in range(n)]; ex=np.abs(np.max(fr,0)-np.max([S.frame(i,False) for i in range(n)],0)).max(2)>1e-4; ok=~cv2.dilate(ex.astype(np.uint8),np.ones((9,9))).astype(bool)
trail=(truth-S.sky*(1+S.drift/2)).max(2); g=S.ground[...,0]
def split(img):
    d=((f(img)-f(truth))**2).mean(2); tot=d[ok].sum()
    for nm,m in (('ground',g==1),('horizon',(g>0)&(g<1)),('empty sky',(g==0)&(trail<.001)),('skirts .001-.01',(g==0)&(trail>=.001)&(trail<.01)),('faint .01-.05',(g==0)&(trail>=.01)&(trail<.05)),('mid .05-.3',(g==0)&(trail>=.05)&(trail<.3)),('bright',(g==0)&(trail>=.3))):
        m=m&ok; e=(f(img)-f(truth))[m]; print('   %-16s share of error %.2f  rms %.4f bias %+.4f (%d px)'%(nm,d[m].sum()/tot,np.sqrt((e**2).mean()),e.mean(),m.sum()))
split(img); print('ideal lighten:'); split(np.max(fr,0))
j=np.argsort(-S.flux)
for q in j[:60]:
    p=S.at(S.interval*12+15)[q]; x,y=np.round(p).astype(int)
    if 20<x<w-20 and 20<y<h-20 and g[y,x]==0 and truth[y,x].max()<.8:
        print('star',x,y,'truth',np.round(truth[y-3:y+4,x,1],3),'tool',np.round(img[y-3:y+4,x,1],3),'ideal',np.round(np.max(fr,0)[y-3:y+4,x,1],3)); break
