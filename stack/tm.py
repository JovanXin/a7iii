# $PY tm.py n hand jpg seed [way]: runs one case of test_motion and saves result, truth and error
import os,sys,shutil; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, cv2, test_motion as t
from stackphotos import color
import stackphotos.motion as m
keep={}; o=m.motion
def spy(*a,**k): r=o(*a,**k); keep['r']=r; return r
m.motion=spy; B=m._choose
def ch(bodies,base,count,at): keep['b']=bodies; return B(bodies,base,count,at)
m._choose=ch
d=os.path.expanduser('~/a7iii-lab/stack/syn/tm'); shutil.rmtree(d,ignore_errors=True)
f=lambda x: np.uint8(color.encode(np.clip(x*1.6,0,1))*255)[...,::-1]
src=open(t.__file__).read().replace("    a, b, c = like(","    globals()['T']=truth\n    a, b, c = like(")
ns={'__name__':'x','__file__':t.__file__}; exec(compile(src,'x','exec'),ns); a=sys.argv
try: ns['one'](d,'x',int(a[1]),a[2]=='1',a[3]=='1',int(a[4]),*[int(v) for v in a[5:6]])
except AssertionError: print('   (assert)')
T=ns['T']; img=keep['r']['image']; e=np.abs(color.encode(np.clip(img,0,1))-color.encode(np.clip(T,0,1))).max(2)
cv2.imwrite(os.path.join(d,'e.png'),np.hstack([f(img),np.repeat(np.uint8(np.clip(e*4,0,1)*255)[...,None],3,2)]))
print([None if b is None else int(b.sum()) for b in keep['b']], m._odd(keep['b']))
