from grid import *
import csv
report=json.loads((D/'summary.json').read_text())
keys=['constant','record','constant-300','adaptive-300','fixed-300','uniform-300']
r={}
with open(D/'quality.csv','w') as f:
  w=csv.writer(f);w.writerow('strategy seed percent seconds rmse_cm pass30 pass25 map_pct paired_pct edges dr_paired_end_cm slam_paired_end_cm'.split())
  for k in keys:
    suite=[k+'-'+str(i) for i in range(3)] if k.endswith('300') else [k]
    qs=[json.loads((D/('q-'+tag+'.json')).read_text()) for tag in suite]
    stats=report[k].get('mean',report[k])
    res={}
    for p in ['90','95','97']:
        ts=[a[p]['s'] for a in qs]; errs=[a[p]['rmse']*100 for a in qs]
        assert abs(np.mean(ts)-stats['t'+p])<.0001
        res[p]=[np.mean(ts)/60,np.mean(errs),min(errs),max(errs),sum(e<=25 for e in errs)]
        for i,q in enumerate(qs):
            a=q[p];pair=q.get('paired',dict(dr=0,slam=0))
            w.writerow([k,i,p,ts[i],errs[i],int(errs[i]<=30),int(errs[i]<=25),100*a['fraction'],100*a['paired_fraction'],a['edges'],pair['dr']*100,pair['slam']*100])
    if 'paired' in qs[0]:res['pair']=[np.mean([q['paired'][m] for q in qs])*100 for m in ('dr','slam')]
    r[k]=res
    print(k, {p:[float('%.3f'%n) for n in a] for p,a in res.items()})
(D/'quality.json').write_text(json.dumps(r,indent=2))
