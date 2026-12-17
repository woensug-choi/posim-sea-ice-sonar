from grid import *
from scipy.spatial import cKDTree
from maps import Figure,FigureCanvasAgg,BLUE
poses,tm=history();raw=np.load(R/'observed.npy',mmap_mode='r')
seen=np.zeros(z.size,bool); cnt=np.zeros(z.size,int);sm=np.zeros(z.size)
for i in range(0,len(tm),768):
    a=poses[i:i+768];r=raw[i:i+768]
    o,u=rays(a);p=o[:,None]+u*r[:,:,None]
    idx=cells(x,y,p[:,:,:2].reshape(-1,2))
    seen[idx[idx>=0]]=True
    for ids,vals,g in votes(a,r,True):
        np.add.at(cnt,ids,1);np.add.at(sm,ids,vals)
cnt,sm,seen=[q.reshape(z.shape) for q in (cnt,sm,seen)]
m=np.load(A/'record.npz')['draft']
d=valid&(cnt>=2);new=d&~np.isfinite(np.load(R/'three_hit.npy'));s=valid&(cnt==1);no=valid&~seen;edge=valid&seen&(cnt==0)
assert (d.astype(int)+s.astype(int)+no.astype(int)+edge.astype(int)==valid).all()
np.testing.assert_array_equal(d,np.isfinite(m))
arr=np.divide(sm,cnt,out=np.full_like(z,np.nan),where=cnt>=1);arr[~valid]=np.nan
np.testing.assert_allclose(arr[d],m[d],atol=1e-6)
opt=s|d;yy,xx=np.meshgrid(y,x,indexing='ij');X=np.c_[xx[opt],yy[opt]];miss=valid&~opt
dist,ids=cKDTree(X).query(np.c_[xx[miss],yy[miss]],k=8)
w=dist**-2
arr[miss]=(arr[opt][ids]*w).sum(axis=1)/w.sum(axis=1)
np.testing.assert_array_equal(np.isfinite(arr),valid)
masks={'recovered':new,'seen':d,'single':s,'no':no,'edge':edge,'inferred':miss,'weak':s|miss,'all':valid}
j={k:dict(area=float(area[v].sum()),**compare(z[v],arr[v])) for k,v in masks.items()}
print(j)
(D/'diagnosis.json').write_text(json.dumps(j,indent=2))
np.savez_compressed(A/'supplement.npz',draft=arr,status=np.select([d,s,miss],[1,2,3],default=0))
