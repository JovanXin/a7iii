import time,sys
t=time.time()
import numpy as np, cv2, rawpy, numba
from PIL import Image
print('imports',round(time.time()-t,2),'s')
print('libraw',rawpy.libraw_version, 'flags',rawpy.flags)
print([d.name for d in rawpy.DemosaicAlgorithm if d.isSupported])
@numba.njit(parallel=True)
def f(a):
    s=0.0
    for i in numba.prange(a.size): s+=a[i]
    return s
t=time.time(); print(f(np.ones(1000,np.float32)),'numba jit',round(time.time()-t,2),'s', numba.threading_layer(), numba.config.NUMBA_DEFAULT_NUM_THREADS)
print(cv2.getNumThreads(), [l for l in cv2.getBuildInformation().splitlines() if 'Parallel' in l or 'TIFF' in l or 'JPEG:' in l or 'OpenCL' in l or 'Eigen' in l or 'Lapack' in l])
