import cv2,sys,numpy as np
# crop.py OUT.png W H  FILE X Y [FILE X Y ...]: 1:1 crops side by side
o,w,h=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]); a=sys.argv[4:]; P=[]
for i in range(0,len(a),3):
    g=cv2.imread(a[i],cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION); x,y=int(a[i+1]),int(a[i+2]); P.append(g[y:y+h,x:x+w].copy() if w else cv2.resize(g,None,fx=h/g.shape[0],fy=h/g.shape[0],interpolation=cv2.INTER_AREA))
cv2.imwrite(o,np.concatenate(P,1))
