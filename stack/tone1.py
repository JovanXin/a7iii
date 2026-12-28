# compare linear raw (LibRaw AHD, camera WB, sRGB primaries, linear) with the camera's own JPEG: tone relation
import rawpy,time,numpy as np,sys,cv2
for f in sys.argv[1:]:
    r=rawpy.imread('real/'+f+'.ARW')
    t=time.time()
    lin=r.postprocess(demosaic_algorithm=rawpy.DemosaicAlgorithm.AHD,use_camera_wb=True,no_auto_bright=True,gamma=(1,1),output_bps=16,output_color=rawpy.ColorSpace.sRGB,user_flip=0,user_sat=15360)
    print(f,'AHD',round(time.time()-t,2),'s',lin.shape)
    lin=lin[12:4012,12:6012].astype(np.float32)/65535
    j=cv2.cvtColor(cv2.imread('real/'+f+'.JPG',cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION),cv2.COLOR_BGR2RGB)
    a=cv2.resize(lin,(600,400),interpolation=cv2.INTER_AREA); b=cv2.resize(j,(600,400),interpolation=cv2.INTER_AREA).astype(np.float32)/255
    # neutral-ish pixels only, luma relation
    Y=a@np.array([.2126,.7152,.0722],np.float32); jl=np.where(b<=.04045,b/12.92,((b+.055)/1.055)**2.4); Yj=jl@np.array([.2126,.7152,.0722],np.float32)
    enc=lambda x: np.where(x<=.0031308,12.92*x,1.055*np.maximum(x,1e-9)**(1/2.4)-.055)
    ev=np.log2(np.maximum(Y,1e-6)); bins=np.arange(-12,0.5,1)
    for lo in bins:
        m=(ev>=lo)&(ev<lo+1)
        if m.sum()>100: print('  EV %5.1f..  n=%6d  lin %.4f -> jpeg sRGB value %.3f (p10 %.3f p90 %.3f)  plain sRGB %.3f'%(lo,m.sum(),np.median(Y[m]),np.median(enc(Yj[m])),*np.percentile(enc(Yj[m]),[10,90]),np.median(enc(Y[m]))))
