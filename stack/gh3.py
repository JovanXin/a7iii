from gh1 import *
# rim of moved things: trust there should be as low as in their middle (else the rim is eaten)
def rims(i0,i1):
    yy,xx=np.mgrid[0:h//2,0:w//2]*2+.5; out=[]
    for k,(x,y,r,kind) in enumerate(objs):
        d=[np.sqrt((xx-x-i*(18+9*k))**2+(yy-y-i*(11 if k%2 else -13))**2) for i in (i0,i1)]
        out.append(((d[0]<r-1)&(d[0]>r-7)&(d[1]>r+4))|((d[1]<r-1)&(d[1]>r-7)&(d[0]>r+4)))
    return out
def small(p,mv):
    img=mv.warp(p.rgb()); return cv2.resize(img[:h//2*2,:w//2*2],(w//2,h//2),interpolation=cv2.INTER_AREA)
ready=[]
for (lens,full),(p,q) in S.items():
    mv=align.align(align.View(p),align.View(q),'free'); ready.append((lens,full,p,small(q,mv)))
m,still=masks(0,1); still[:12]=still[-12:]=False; still[:,:12]=still[:,-12:]=False; R=rims(0,1)
def show(name):
    print('==',name)
    for lens,full,p,s in ready:
        t=merge.Ghosts(p.small(),p.noise,p.wb,p.soft).trust(s)
        print('  lens %.2f full %6d still kept %.3f | middle:'%(lens,full,t[still].mean()),' '.join('%s %.2f'%(o[3],t[k].mean()) for o,k in zip(objs,m)),'| rim:',' '.join('%.2f'%t[k].mean() for k in R))
if __name__=='__main__': show('now')
