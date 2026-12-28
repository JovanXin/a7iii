import rawpy,time,numpy as np,sys,glob
for f in sys.argv[1:]:
    t=time.time()
    r=rawpy.imread(f)
    t1=time.time()
    v=r.raw_image_visible
    print(f, 'open',round(t1-t,3),'unpack',round(time.time()-t1,3), v.shape, v.dtype, 'full',r.raw_image.shape)
    print(' sizes',r.sizes)
    print(' black',r.black_level_per_channel,'white',r.white_level,'cam white',r.camera_white_level_per_channel)
    print(' wb cam',r.camera_whitebalance,'day',r.daylight_whitebalance)
    print(' cdesc',r.color_desc, r.raw_pattern.tolist(), 'colors at 0,0',r.raw_colors_visible[:2,:2].tolist())
    print(' matrix',np.round(r.color_matrix,4).tolist()); print(' rgb_xyz',np.round(r.rgb_xyz_matrix,4).tolist())
    print(' min',v.min(),'max',v.max(),'pct',np.percentile(v[::7,::7],[0.1,1,50,99,99.9,100]))
    h=np.bincount(v.ravel(),minlength=16384); top=np.nonzero(h)[0][-6:]; print(' top values',top.tolist(),h[top].tolist())
    print([a for a in dir(r) if not a.startswith('_')])
