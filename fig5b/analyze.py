from grid import *
from scipy.spatial import cKDTree
from quality import times_at
import csv
ds={};Y,X=np.meshgrid(y,x,indexing='ij')
files=sorted(A.glob('*.json'))
main=['constant-300','adaptive-300','fixed-300','uniform-300']
region=valid.copy()
for key in [p.stem for p in files if p.stem=='record' or p.stem[:-2] in main]:
    d=np.load(A/(key+'.npz'))
    region &= np.isfinite(d['draft'])&np.isfinite(d['arrival'])
for file in files:
    name=file.stem;d=np.load(file.with_suffix('.npz'))
    a=json.loads(file.read_text())
    m=d['draft'];ar=d['arrival'];direct=valid&np.isfinite(m)&np.isfinite(ar)
    hole=valid&~direct
    tree=cKDTree(np.c_[X[direct],Y[direct]])
    dist,ids=tree.query(np.c_[X[hole],Y[hole]],k=8)
    weights=dist**(-2)
    filled=np.where(direct,m,np.nan)
    filled[hole]=np.sum(m[direct][ids]*weights,axis=1)/weights.sum(axis=1)
    assert np.array_equal(np.isfinite(filled),valid)
    if name in ['record','constant-300-0','adaptive-300-0']:
        np.savez_compressed(A/(name+'-filled.npz'),draft=filled,filled_mask=hole)
    er=(filled-z)[hole]
    rmse=lambda e:float(np.sqrt(np.mean(e**2))) if len(e) else None
    masks=[(dist[:,0]<=1),(dist[:,0]>1)&(dist[:,0]<=3),(dist[:,0]>3)]
    bins=[{'m2':area[hole][p].sum(),'rmse_m':rmse(er[p])} for p in masks]
    info={k:v for k,v in a.items() if type(v) in [int,float]}
    info.update(unseen_pct=100*(1-a['coverage']),t97=times_at(ar)[97],common=rmse((m-z)[region & direct]),common_n=int(region.sum()),inferred_m2=area[hole].sum(),inferred_rmse=rmse(er),filled_rmse=rmse((filled-z)[valid]),max_d=float(dist[:,0].max()),inferred_over_50=np.mean(abs(er)>.5),inferred_near=area[hole][dist[:,0]<=1].sum(),err_direct=rmse((m-z)[direct]))
    ds[name]=info
    print(name,info['unseen_pct'],info['max_d'],bins,flush=True)
with open(D/'runs.csv','w') as out:
    w=csv.DictWriter(out,fieldnames=['case']+sorted(set.union(*[set(m) for m in ds.values()])))
    w.writeheader()
    for k,m in ds.items():w.writerow(dict(case=k,**m))
summ={n:ds[n] for n in ['record','constant']}
for key in main+['fixed-310','adaptive-310']:
    coll=[ds[key+'-'+str(i)] for i in range(3)]
    summ[key]={'mean':{k:float(np.mean([a[k] for a in coll])) for k in coll[0]}}
(D/'summary.json').write_text(json.dumps(summ,indent=2))
