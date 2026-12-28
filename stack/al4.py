import sys,time; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
import numpy as np, cv2
from stackphotos import exif, frames, align
A=lambda f: frames.Photo(exif.read('real/'+f+'.ARW')).ready()
def tiles(x,y,ny=6,nx=8):
    hp=lambda v: cv2.GaussianBlur(v,(0,0),1.5)-cv2.GaussianBlur(v,(0,0),6)
    x,y=hp(x),hp(np.nan_to_num(y)); H,W=x.shape; o=np.zeros((ny,nx))
    for i in range(ny):
        for j in range(nx):
            s=np.s_[i*H//ny+40:(i+1)*H//ny-40,j*W//nx+40:(j+1)*W//nx-40]; a,b=x[s],y[s]; o[i,j]=(a*b).sum()/np.sqrt((a*a).sum()*(b*b).sum()+1e-9)
    return o
np.set_printoptions(precision=2,suppress=True,linewidth=200)
for r,t in (('DSC09399','DSC09400'),('DSC09376','DSC09375'),('DSC09376','DSC09377'),('DSC09389','DSC09390')):
    a,b=A(r),A(t); va,vb=align.View(a),align.View(b); la=a.luma(.003); lb=b.luma(.003); res=[]
    for bend in (0,8,14):
        m=align.align(va,vb,'free',bend); w=m.warp(lb,cv2.INTER_LINEAR); res.append(tiles(la,w)); print(r,t,'bend',bend,'mean tile likeness %.4f'%res[-1].mean(),'max bend %.2f'%(np.abs(m.bend).max() if bend else 0), 'median bend %.2f'%(np.median(np.abs(m.bend)) if bend else 0))
    print(res[0]); print('gain from bend 14:'); print(res[2]-res[0])
