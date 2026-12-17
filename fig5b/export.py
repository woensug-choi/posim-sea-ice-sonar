import json,os,csv
from pathlib import Path
d=Path(os.environ['D'])
Q=json.loads((d/'quality.json').read_text())
S=json.loads((d/'summary.json').read_text())
with (d/'MOSAiC-Fig5b-Comparison.csv').open('w',encoding='utf-8-sig',newline='') as out:
    w=csv.writer(out)
    w.writerow(['비교 조건','반복 수','측선 수','90% 관측까지 (분)','95% 관측까지 (분)','97% 관측까지 (분)','95% 시점 지도 흘수 RMSE (cm)','95% 시점 RMSE 25 cm 이하 횟수','미관측률 (%)','미관측 면적 (m²)','복귀까지 (초)','종료 시 지도 전체 흘수 RMSE (cm)','동일 주행 보정 전 흘수 RMSE (cm)','동일 주행 보정 후 흘수 RMSE (cm)'])
    for k,name in [('record','기록 경로 재생 · 현장 시각'),('constant','기록 경로 재생 · 등속'),('constant-300','고정형 · 23 m 간격 수심 20 m'),('fixed-300','23 m 간격 수심 조절'),('uniform-300','34.5 m 간격 수심 조절'),('adaptive-300','적응형 · 300 m'),('fixed-310','23 m 간격 수심 조절 · 310 m'),('adaptive-310','적응형 · 310 m')]:
        a=S[k].get('mean',S[k]);b=Q.get(k,{});n=3 if 'mean' in S[k] else 1
        w.writerow([name,n,int(a.get('lines',0)) or '',*[round(a['t'+p]/60,3) for p in ['90','95','97']],round(b['95'][1],3) if b else '',b['95'][-1] if b else '',round(a['unseen_pct'],4),round(a['gap_m2'],3),round(a['end_s'],3) if n>1 else '',round(a['rmse_m']*100,3),*[round(x,3) if x else '' for x in b.get('pair',[None,None])]])
