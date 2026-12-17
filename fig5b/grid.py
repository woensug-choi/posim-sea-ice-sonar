from pathlib import Path
import os,json
import numpy as np
from scipy.ndimage import distance_transform_edt
from field_replay import segments, ping_poses, measured_surface, cells, rays, trace, mesh, compare
from sonar import RATE
D=Path(os.environ['D'])
R=Path(os.environ['R'])
A=D/'outputs'
h=np.load(os.environ['H'])
x,y,z=[h[k] for k in ('x','y','ref')]
valid=np.isfinite(z)
area=np.outer(np.gradient(y),np.gradient(x))
total=area[valid].sum()
target=0.9738102126449193*total
def scene():
    ind=distance_transform_edt(~valid,return_distances=False,return_indices=True)
    return mesh(x,y,z[tuple(ind)])
def history():
    use,t=h['use'],h['t']
    poses,n=ping_poses(t,h['track'],use,5)
    np.testing.assert_array_equal(poses,h['poses'])
    clock=[]
    for g in segments(t,use):
        rel=(t[g[0]]-np.datetime64('2020-05-05T07:35:00'))/np.timedelta64(1,'s')
        tm=rel+np.arange(0,len(g)-1,1/RATE)
        clock.extend(tm[:len(tm)//3*3])
    assert len(clock)==len(poses) and n==6
    return poses,np.array(clock)
def votes(poses,ranges,physical,require_all=False):
    o,u=rays(poses)
    p=o[:,None]+u*ranges[:,:,None]
    idx=cells(x,y,p[:,:,:2].reshape(-1,2)).reshape(-1,3,480)
    if physical:
        supported=measured_surface(x,y,valid,p[:,:,:2]).reshape(idx.shape)
        if require_all: supported=supported.all(axis=1,keepdims=True)
        idx=np.where(supported,idx,-1)
    v=-p[:,:,2].reshape(idx.shape)
    for k in range(3):
        a=idx[:,k]
        take=(a>=0)&(a[:,None]!=idx[:,:k]).all(axis=1)
        same=a[:,None]==idx
        yield a[take],(np.where(same,v,0.).sum(axis=1)[take]/same.sum(axis=1)[take]),np.nonzero(take)[0]
def measure(poses,raw,tm,physical=True,require_all=False):
    counts=np.zeros(z.size,np.int32);sums=np.zeros(z.size)
    arrival=np.full(z.size,np.inf)
    n=len(tm)//3*3
    for a in range(0,n,768):
        b=min(n,a+768); inds=[]; groups=[]
        for idx,v,g in votes(poses[a:b],raw[a:b],physical,require_all):
            np.add.at(sums,idx,v);inds.append(idx);groups.append(g)
        ids=np.concatenate(inds); g=np.concatenate(groups)
        if physical and len(ids):
            # Find second vote in triplet time order. The last ping dates the whole group.
            keys=(ids.astype('int64')<<10)+g
            keys.sort()
            cells_at=keys>>10
            starts=np.r_[0,np.flatnonzero(np.diff(cells_at))+1]
            ix=cells_at[starts]; old=counts[ix]
            hit=(old<2)&(old+np.diff(np.r_[starts,len(keys)])>=2)
            grp=keys[starts[hit]+1-old[hit]]&1023
            arrival[ix[hit]]=tm[a+grp*3+2]
        np.add.at(counts,ids,1)
    m=np.divide(sums,counts,out=np.full(z.size,np.nan),where=counts>=2).reshape(z.shape)
    m[~valid]=np.nan
    arrival=arrival.reshape(z.shape);arrival[~valid]=np.inf
    if physical:np.testing.assert_array_equal(np.isfinite(m),np.isfinite(arrival))
    return counts.reshape(z.shape),m,arrival
def times(arrival):
    used=np.isfinite(arrival)
    times=arrival[used];order=times.argsort()
    cum=np.cumsum(area[used][order])
    out={}
    for k,threshold in [('t90',.9*total),('t95',.95*total),('tref',target)]:
        j=np.searchsorted(cum,threshold-1e-6)
        out[k]=None if j==len(times) else float(times[order[j]])
        if out[k]!=None:
            assert area[arrival<out[k]].sum()<threshold-1e-6 and area[arrival<=out[k]].sum()>=threshold-1e-6
    return out
def grade(arrival,m):
    got=area[np.isfinite(arrival)].sum()
    return dict(total_m2=float(total),gap_m2=float(total-got),coverage=float(got/total),
                empty_m2=float(total-area[np.isfinite(m)].sum()),**times(arrival),**compare(z,m))
def field():
    poses,tm=history()
    sim=scene()
    raw=np.vstack([trace(sim,poses[j:j+768]) for j in range(0,len(tm),768)])
    np.save(R/'observed.npy',raw)
    count,m,arrival=measure(poses,raw,tm)
    # Reuse the same hits for the earlier all-three-supported comparison.
    old_count,old_map,_=measure(poses,raw,tm,require_all=True)
    np.save(R/'three_hit.npy',old_map)
    assert np.all(count>=old_count)
    assert np.isfinite(m).sum()>np.isfinite(old_map).sum()
    stats=grade(arrival,m)
    stats.update(end_s=19380.,selected_s=len(tm)/RATE,first=poses[0,:3].tolist(),last=poses[-1,:3].tolist(),
                 last_ping_s=tm[-1],pings=len(tm),outside300_m2=float(area[valid & (np.hypot(x,y[:,None])>300)].sum()))
    np.savez_compressed(A/'record.npz',arrival=arrival,draft=m,track=poses[:,:3],tm=tm)
    (A/'record.json').write_text(json.dumps(stats,indent=2))
    print(stats)
if __name__=='__main__':field()
