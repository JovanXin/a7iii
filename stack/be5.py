import be1, numpy as np, cv2, sys
from stackphotos import best, frames
from stackphotos.frames import Series
for jpg in (0,1):
    shots,blur,_,_=be1.burst('syn/be5',14,int(sys.argv[1]),0,1,jpg); s=Series(shots); s.set_reference(7); E=[best.Edges(p,s.code) for i,p in s.each(range(14))]
    usual=float(np.median([np.quantile(e.power,.95) for e in E]))*.3
    print('jpeg' if jpg else 'raw','usual %.2e'%usual)
    for i in np.argsort(blur):
        e=E[i]; k=1/(e.power+usual); f,c=(e.fine*k).sum((1,2)),(e.coarse*k).sum((1,2)); print('%.2f'%blur[i],'score %.3f'%e.score(usual),np.round(.5*np.log2(f/c),2),'fine sum %.3g coarse %.3g'%(e.fine.sum(),e.coarse.sum()))
