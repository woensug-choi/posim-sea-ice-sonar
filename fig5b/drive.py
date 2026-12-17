import sys
from grid import *
from model import Motion,graph
from pilot import next_depth
from reconstruct import project
from slam import _map,_edges

def run(policy,radius,seed):
    tag=f'{policy}-{radius}-{seed}'
    sim=scene()
    current=np.loadtxt(os.environ['CURRENT'],skiprows=1).reshape(141,141,2)
    motion=Motion(current,seed)
    maps=[];constraints=[];legs=[];actions=[]
    truth=[];obs=[];rays_seen=[];ends=[];li=0;line_ids=[]
    shift=np.zeros(2);depth=20.
    border=radius-24.
    def move(gx,gy,line):
        actual,nav=motion.leg(np.array([gx,gy,-depth-.19]),line,shift)
        truth.append(actual);obs.append(nav)
        ranges=np.vstack([trace(sim,actual[j:j+768]) for j in range(0,len(nav),768)])
        rays_seen.append(ranges)
        legs.append([line,gx,gy,depth,motion.k,len(nav)])
    def update(lane):
        nonlocal shift
        # All earlier complete triplets are fixed. Cache per-line grids and add only new edges.
        n=motion.k//3*3
        ids0=0 if not ends else ends[-1]
        ends.append(n)
        nav=np.vstack(obs)
        i=ids0//3
        # Include the last partial group crossing a leg boundary.
        raw=np.vstack(rays_seen[-3:]) if len(rays_seen)>=3 else np.vstack(rays_seen)
        raw=raw[len(raw)-motion.k+ids0:len(raw)-motion.k+n]
        xy,offsets,drafts=project(nav[ids0+1:n:3,1:7],raw.reshape(-1,3,480).mean(axis=1),'20200505')
        take=np.flatnonzero(nav[ids0+1:n:3,7]==lane)
        vec=xy[take[-1]]-xy[take[0]]
        grid=_map(xy,take,offsets,drafts,vec/np.linalg.norm(vec))
        new=[]
        if grid:
            grid=grid._replace(ping=grid.ping+i)
            for prev in maps:new.extend(_edges([prev,grid]))
            maps.append(grid)
        constraints.extend(new)
        edges=np.array(constraints,float).reshape(-1,5)
        full_xy=nav[1:n:3,1:3]
        corr,_,sigma=graph(full_xy,edges)
        shift=corr[-1]-full_xy[-1]
        latest=offsets[take,:,1]
        latest=latest[np.isfinite(latest).sum(axis=1)>=2]
        width=float(np.percentile(np.nanmax(latest,axis=1)-np.nanmin(latest,axis=1),10)) if len(latest)>=10 else None
        return width,len(new),float(sigma),corr-full_xy
    cy=0.;side=1;lane=0
    while True:
        xx=float(np.sqrt(radius**2-cy**2))
        if cy==-border:side=-1
        if lane:move(-side*xx,cy,-1)
        move(side*xx,cy,lane)
        width,matches,sigma,offset=update(lane)
        step=23.
        if policy=='adaptive' and matches and width is not None:
            step=float(np.clip(.70*width-2*sigma,18,40))
        if policy=='uniform': step=border/8
        actions.append(dict(y=cy,endpoint=side*xx,depth=depth,width=width,matches=matches,sigma=sigma,step=step,shift=shift.tolist(),time=motion.k/RATE))
        print(tag,lane,round(cy,2),width,matches,round(step,2),motion.k,flush=True)
        if cy==-border:break
        depth=20. if policy=='constant' else next_depth(0,depth,width)
        if cy==border:
            cy=-23. if policy!='uniform' else -step
        else:
            cy=min(border,cy+step) if cy>=0 else max(-border,cy-step)
            side=-side
        lane+=1
        assert lane<40
    move(-radius,0.,-1)
    move(0.,0.,lane+1)
    _,_,_,offset=update(lane+1)
    edges=np.array(constraints,float).reshape(-1,5)
    del maps[:]
    n=motion.k//3*3
    a=np.vstack(truth)[:n];nav=np.vstack(obs)[:n];raw=np.vstack(rays_seen)[:n]
    truth.clear();obs.clear();rays_seen.clear()
    tm=np.arange(n)/RATE
    est=nav[:,1:7].copy();est[:,:2]+=np.repeat(offset,3,axis=0)
    rms=lambda p:float(np.sqrt(np.mean(np.sum((p[:,:2]-a[:,:2])**2,axis=1))))
    print(tag,'home',motion.k/RATE,'edges',len(edges),'dr',rms(nav[:,1:3]),'slam',rms(est),flush=True)
    if radius==300 and seed==0:np.savez(R/(tag+'.npz'),a=a,nav=nav,raw=raw,edges=edges)
    _,ideal,arrival=measure(a,raw,tm)
    _,draft,_=measure(est,raw,tm,False)
    stats=grade(arrival,draft)
    stats.update(ideal=compare(z,ideal),end_s=motion.k/RATE,final_position=motion.pos.tolist(),home_error_m=float(np.linalg.norm(motion.pos[:2])),
        distance_m=float(np.linalg.norm(np.diff(a[:,:2],axis=0),axis=1).sum()),max_radius=float(np.linalg.norm(a[:,:2],axis=1).max()),
        slam_m=rms(est),dr_m=rms(nav[:,1:3]),edges=len(edges),lines=lane+1,commands=actions,legs=legs)
    np.savez_compressed(A/(tag+'.npz'),track=a[:,:3],est=est[:,:3],tm=tm,arrival=arrival,draft=draft,ideal=ideal)
    (A/(tag+'.json')).write_text(json.dumps(stats,indent=2,allow_nan=False))
    if radius==300:
        from quality import score
        score(tag,a,nav,raw,edges,actions)
    print({k:v for k,v in stats.items() if k not in ('commands','legs')})
if __name__=='__main__':run(sys.argv[1],int(sys.argv[2]),int(sys.argv[3]))
