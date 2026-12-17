from grid import *
from scipy.spatial.transform import Rotation
from scipy.ndimage import gaussian_filter
import collada,xml.etree.ElementTree as ET,hashlib
def pose(p):
    mat=np.eye(4);mat[:3,3]=p[:3];mat[:3,:3]=Rotation.from_euler('xyz',p[3:]).as_matrix()
    return mat
def get(x):return np.fromstring(x.findtext('pose','0 0 0 0 0 0'),sep=' ')
root=ET.parse(os.environ['WORLD']).find(".//model[@name='bluerov2_heavy_multibeam_sonar']")
models=Path(os.environ['M']);rows=[];assets={}
for link in root.findall('link'):
    for vis in link.findall('visual'):
        geo=vis.find('geometry/mesh')
        if geo is None:continue
        name=geo.findtext('uri').split('model://')[1]
        path=models/('posim_sensor_models' if 'p900' in name else 'posim_robot_models')/name
        assets[str(path.relative_to(models))]=hashlib.sha256(path.read_bytes()).hexdigest()
        tr=pose(get(link))@pose(get(vis))
        scl=np.fromstring(geo.findtext('scale','1 1 1'),sep=' ')
        for g in collada.Collada(str(path)).scene.objects('geometry'):
            for f in g.primitives():
                if f.vertex_index.shape[1]!=3:continue
                c=f.material.effect.diffuse if f.material else None
                if not isinstance(c,tuple):c=(.115,.135,.15,1.)
                pos=(f.vertex[f.vertex_index]*scl)@tr[:3,:3].T+tr[:3,3]
                norms=(f.normal[f.normal_index]/scl)@tr[:3,:3].T
                norms/=np.maximum(np.linalg.norm(norms,axis=2,keepdims=True),1e-8)
                rows.append(np.concatenate((pos.reshape(-1,9),norms.reshape(-1,9),np.broadcast_to(c[:3],(len(pos),3))),axis=1))
tri=np.vstack(rows).astype('f')
assert np.isfinite(tri).all()
print('robot',tri.shape,tri[:,:9].reshape(-1,3).min(0),tri[:,:9].reshape(-1,3).max(0))
tri.tofile(R/'robot.bin');(D/'assets.json').write_text(json.dumps(assets,indent=2))
# The simulation surface is regular in index space; use the published measured coordinates.
ind=distance_transform_edt(~valid,return_distances=False,return_indices=True)
surf=z[tuple(ind)]
for shot,(lo,hi) in enumerate([(100,268),(-108,90)]):
    sl=np.ix_(abs(y)<93,(x>=lo)&(x<=hi))
    grid=np.stack([*np.meshgrid(x,y),-surf],axis=2)[sl]
    n=grid.shape[1]; a=np.arange(grid.size//3).reshape(grid.shape[:2])[:-1,:-1].ravel()
    faces=np.vstack([np.c_[a,a+n,a+1],np.c_[a+n,a+n+1,a+1]])
    v=grid.reshape(-1,3);nn=np.zeros_like(v)
    u,vv,w=v[faces].transpose(1,0,2);cross=np.cross(vv-u,w-u)
    for f in faces.T:np.add.at(nn,f,cross)
    nn/=np.linalg.norm(nn,axis=1,keepdims=True)
    out=np.hstack((v[faces].reshape(-1,9),nn[faces].reshape(-1,9),np.zeros((len(faces),3))))
    out.astype('f').tofile(R/f'ice{shot}.bin')
p=np.load(A/'adaptive-300-0.npz')
tm,track=p['tm'],p['track']
clip=[]
for k,(start,duration,rate) in enumerate([(230,12,3),(tm[-1]-17,10,1.7)]):
    t=start+np.arange(duration*24)*rate/24
    xyz=np.column_stack([np.interp(t,tm,a) for a in track.T])
    np.savetxt(R/f'shot{k}.txt',np.c_[t,xyz],fmt='%.8f')
    print('shot',k,xyz[0],xyz[-1]);clip.append(dict(start_s=float(start),speed=rate,frames=len(t),fps=24))
(D/'clip.json').write_text(json.dumps(clip,indent=2))
