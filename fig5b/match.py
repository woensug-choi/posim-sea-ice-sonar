from grid import *
# Keep six segments separate. Traverse between segment endpoints at 0.72 m/s without sonar.
def same():
    route,clock=history()
    seg=np.split(route,np.flatnonzero(np.diff(clock)>1)+1)
    start=0.;prev=None;poses=[];tm=[];links=0.
    for s in seg:
        arc=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(s[:,:2],axis=0),axis=1))]
        if prev is not None:
            d=np.linalg.norm(s[0,:2]-prev[:2])
            start+=d/.72;links+=d
        local=np.arange(0,arc[-1]/.72,1/RATE)
        local=local[:len(local)//3*3]
        poses.append(np.column_stack([np.interp(.72*local,arc,c) for c in s.T]))
        tm.extend(start+local)
        start+=arc[-1]/.72;prev=s[-1]
    a=np.vstack(poses);tm=np.array(tm)
    np.save(R/'retime.npy',a)
    sim=scene()
    raw=np.vstack([trace(sim,a[j:j+768]) for j in range(0,len(a),768)])
    _,m,arrival=measure(a,raw,tm)
    stats=grade(arrival,m)
    stats.update(end_s=start,distance_m=start*.72,links_m=links)
    np.savez_compressed(A/'constant.npz',arrival=arrival,draft=m,track=a[:,:3],tm=tm)
    (A/'constant.json').write_text(json.dumps(stats,indent=2))
    print(stats)
same()
