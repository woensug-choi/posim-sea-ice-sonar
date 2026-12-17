from grid import *
from model import graph
def times_at(arrival):
    i=np.isfinite(arrival); t=arrival[i]
    order=t.argsort(); cum=np.cumsum(area[i][order])
    r={}
    for p in [90,95,97]:
        j=np.searchsorted(cum,total*p/100-1e-6)
        if j>=len(t):continue
        k=t[order[j]]
        assert area[arrival<k].sum()<total*p/100 and area[arrival<=k].sum()>=total*p/100-1e-6
        r[p]=float(k)
    return r
def score(tag,a,nav,raw,edges,actions):
    data=np.load(A/(tag+'.npz')); arr=data['arrival']; tm=data['tm']
    np.testing.assert_allclose(a[:,:3],data['track'],atol=1e-7,rtol=0)
    levels=times_at(arr)
    obj={}
    pos=nav is not None
    for p,t in levels.items():
        n=int(np.searchsorted(tm,t,'right'))
        assert n%3==0
        N=0
        if pos:
            done=max((round(j['time']*RATE)//3 for j in actions if j['time']<=t+1e-8),default=0)
            filt=edges[np.max(edges[:,:2],axis=1)<done]
            N=len(filt)
            path=nav[:n,1:7].copy();mid=path[1::3,:2]
            delta=graph(mid,filt)[0]-mid
            path[:,:2]+=np.repeat(delta,3,axis=0)
        else:path=a[:n]
        _,m,_=measure(path,raw[:n],tm[:n],not pos)
        paired=np.isfinite(m)&(arr<=t)
        e=compare(z,m)
        obj[p]=dict(s=t,edges=N,rmse=e['rmse_m'],paired_rmse=float(np.sqrt(np.mean((m[paired]-z[paired])**2))),paired_fraction=float(area[paired].sum()/total),fraction=float(area[np.isfinite(m)].sum()/total))
        print(tag,p,obj[p],flush=True)
    if pos:
        _,dr,_=measure(nav[:,1:7],raw,tm,False)
        est=data['draft']
        use=np.isfinite(dr)&np.isfinite(est)&np.isfinite(arr)
        obj['paired']=dict(n=int(use.sum()),dr=compare(z[use],dr[use])['rmse_m'],slam=compare(z[use],est[use])['rmse_m'])
        print(tag,obj['paired'],flush=True)
    (D/('q-'+tag+'.json')).write_text(json.dumps(obj,indent=2))
if __name__=='__main__':
    import sys
    tag=sys.argv[1]
    if tag in ('constant','record'):
        f=np.load(A/(tag+'.npz'))
        if tag=='record':a=history()[0];raw=np.load(R/'observed.npy',mmap_mode='r')
        else:
            a=np.load(R/'retime.npy')
            sim=scene()
            raw=np.vstack([trace(sim,a[j:j+768]) for j in range(0,len(a),768)])
        score(tag,a,None,raw,None,None)
    else:
        f=np.load(R/(tag+'.npz'))
        score(tag,f['a'],f['nav'],f['raw'],f['edges'],json.loads((A/(tag+'.json')).read_text())['commands'])
