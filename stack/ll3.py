exec(open('ll2.py').read().split("st=(-4.,4.)")[0])
z=np.load('syn/ll.npz'); img,L,ev,mid,cam=[z[k] for k in ('img','light','ev','mid','cam')]; st=(ev.min(),ev.max()); img=img*np.float32(mid)
enc=lambda v: color.encode(color.tone(np.clip(v,0,None)))
def bands(v): return [cv2.GaussianBlur(v,(0,0),a)-cv2.GaussianBlur(v,(0,0),2*a) for a in (1,4,16,48)]
where={'window':np.s_[200:1300,2150:2500],'room':np.s_[200:1900,100:1500]}
outs=[]
for m,f in (('fusion (now)',lambda L: hdr.local_exposure(L,st)),('laplace .5 / 7',lambda L: eval_l(L,st,.5,7,.5)),('laplace .5 / 7 step 1',lambda L: eval_l(L,st,.5,7,1.)),('laplace 1 / 5',lambda L: eval_l(L,st,1.,5)),('laplace .7 / 6',lambda L: eval_l(L,st,.7,6,.7))):
    t0=time.time(); g=f(L); t=time.time()-t0; y=np.float32(enc(L*g)); b=bands(y); lin=bands(np.log2(L))
    print('%-22s %.1f s '%(m,t),'; '.join(k+': contrast in the picture at 1, 4, 16, 48 px '+' '.join('%.3f'%b[i][w].std() for i in range(4))+', middle tone %.2f'%np.median(y[w]) for k,w in where.items())); outs.append(cv2.resize(picture(img,g,cam),(900,600),interpolation=cv2.INTER_AREA))
cv2.imwrite('syn/v2.png',np.concatenate([np.concatenate(outs[:2],1),np.concatenate([outs[3],outs[4]],1)],0))
