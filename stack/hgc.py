import numpy as np
from stackphotos import highres
def curve(a,tr,n=256):
    S=np.zeros((3,24)); f=lambda v: np.sqrt(np.maximum(v,0)+.003)
    for y in range(40,tr.shape[0]-n-40,n):
        for x in range(40,tr.shape[1]-n-40,n): S+=np.stack(highres._rings(f(a[y:y+n,x:x+n,1]),f(tr[y:y+n,x:x+n,1])))
    return S[0]/np.sqrt(S[1]*S[2])
