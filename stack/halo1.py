# how much does the finished HDR picture brighten each column, compared with the scene? (stops; the scene is evenly lit outside the window)
import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, synth
W,H=6000,4000; s=synth.scene(W,H,5); yy,xx=np.mgrid[0:H,0:W].astype(np.float32)/H; L=(0.12+5*np.clip((xx-.9)*8,0,1)*np.clip((1.4-xx)*8,0,1)*np.clip((.7-yy)*8,0,1)); t=(s*L[...,None])@np.float32([.25,.6,.15])
j=cv2.imread(sys.argv[1])[...,::-1].astype(np.float32)/255; lin=np.where(j<=.04045,j/12.92,((j+.055)/1.055)**2.4)@np.float32([.25,.6,.15])
g=np.log2((cv2.resize(lin,(300,200),interpolation=cv2.INTER_AREA)+1e-4)/(cv2.resize(t,(300,200),interpolation=cv2.INTER_AREA)+1e-4)); lm=cv2.resize(L,(300,200),interpolation=cv2.INTER_AREA)
row=np.median(g[20:110],0); print('gain in stops by column (every 200 px), window from 3600 to 5600:'); print(' '.join('%d:%.2f'%(x*20,np.median(row[x:x+10])) for x in range(0,300,10)))
col=np.median(g[:,205:255],1); print('below the window (it ends at 2800), by row:'); print(' '.join('%d:%.2f'%(y*20,np.median(col[y:y+5])) for y in range(100,200,5)))
