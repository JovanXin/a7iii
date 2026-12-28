import sys,time,numpy as np,cv2,rawpy
sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
from stackphotos import demosaic as D
def psnr(a,b,pk=1.0): 
    d=(a-b)[16:-16,16:-16]; return -10*np.log10(np.mean(d**2)/pk**2), [-10*np.log10(np.mean(d[...,c]**2)/pk**2) for c in range(3)]
pat=np.array([[0,1],[1,2]])
def mosaic(img): 
    m=np.empty(img.shape[:2],np.float32)
    for y in (0,1):
        for x in (0,1): m[y::2,x::2]=img[y::2,x::2,pat[y,x]]
    return m
def libraw(m,alg):
    # feed the mosaic through LibRaw by replacing the pixels of a real file (black 512, white 15360)
    r=rawpy.imread('real/DSC09371.ARW'); v=r.raw_image_visible; h,w=m.shape
    v[:]=512; v[:h,:w]=np.clip(m*14848+512+.5,0,16383).astype(np.uint16)
    o=r.postprocess(demosaic_algorithm=alg,use_camera_wb=False,user_wb=[1,1,1,1],no_auto_bright=True,gamma=(1,1),output_bps=16,output_color=rawpy.ColorSpace.raw,user_flip=0,user_sat=15360,user_black=512)
    return o[:h,:w].astype(np.float32)/65535
ims={}
for f in sys.argv[1:]:
    j=cv2.cvtColor(cv2.imread('real/'+f+'.JPG',cv2.IMREAD_COLOR|cv2.IMREAD_IGNORE_ORIENTATION),cv2.COLOR_BGR2RGB)
    s=cv2.resize(j,(2000,1332),interpolation=cv2.INTER_AREA).astype(np.float32)/255
    ims[f]=np.where(s<=.04045,s/12.92,((s+.055)/1.055)**2.4).astype(np.float32)
D.demosaic(np.zeros((128,128),np.float32),pat)
enc=lambda x: np.where(x<=.0031308,12.92*x,1.055*np.maximum(x,1e-9)**(1/2.4)-.055)
for f,t in ims.items():
    for noise in (0,0.01):
        m=mosaic(t); rng=np.random.default_rng(1)
        if noise: m=m+rng.normal(size=m.shape).astype(np.float32)*np.sqrt(noise**2*0.05+m*noise*0.02)
        t0=time.time(); o=np.clip(D.demosaic(m.astype(np.float32),pat),0,1); dt=time.time()-t0
        print(f,'noise',noise,'mine  %.2f dB'%psnr(enc(o),enc(t))[0],np.round(psnr(enc(o),enc(t))[1],2),round(dt,3),'s')
        for a in ('LINEAR','PPG','AHD','DHT','AAHD','DCB'):
            t0=time.time(); o2=libraw(m,getattr(rawpy.DemosaicAlgorithm,a)); print('    ',a,'%.2f dB'%psnr(enc(o2),enc(t))[0],np.round(psnr(enc(o2),enc(t))[1],2),round(time.time()-t0,2),'s (whole 24 MP)')
m=np.random.rand(4024,6024).astype(np.float32)
for i in range(3):
    t0=time.time(); D.demosaic(m,pat); print('24 MP mine',round(time.time()-t0,3),'s')
