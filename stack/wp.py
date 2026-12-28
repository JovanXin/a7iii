import numpy as np, cv2
rng=np.random.default_rng(0); im=cv2.GaussianBlur(rng.normal(size=(500,750)).astype(np.float32),(0,0),2)
yy,xx=np.mgrid[0:500,0:750].astype(np.float32)
for M in ([[1,0,0],[0,1,0],[0,0,1]],[[1,0,1.25],[0,1,-.5],[0,0,1]],[[1.0004,.001,1.25],[-.001,1.0002,-.5],[1e-9,-1e-9,1]],[[1.0004,.001,-1.25],[-.001,1.0002,.5],[1e-7,-1e-7,1]],[[1.0004,.001,-11.25],[-.001,1.0002,20.5],[1e-7,-1e-7,1]]):
    M=np.array(M,float); d=M[2,0]*xx+M[2,1]*yy+M[2,2]; mx=((M[0,0]*xx+M[0,1]*yy+M[0,2])/d).astype(np.float32); my=((M[1,0]*xx+M[1,1]*yy+M[1,2])/d).astype(np.float32)
    r=cv2.remap(im,mx,my,cv2.INTER_LINEAR,borderValue=0); a=cv2.warpPerspective(im,M,(750,500),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderValue=0); b=cv2.warpPerspective(im,np.linalg.inv(M),(750,500),flags=cv2.INTER_LINEAR,borderValue=0)
    print(np.abs(r-a)[30:-30,30:-30].max(), np.abs(r-b)[30:-30,30:-30].max())
