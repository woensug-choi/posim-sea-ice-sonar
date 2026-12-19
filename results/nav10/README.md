# 발표 10판에서 고정형과 적응형을 비교한 방법

[15~17쪽과 부록의 정상 LBL 운항 기록 18개](routes.csv)는 모두 5월 5일 공개 지도를 사용한 모의시험입니다. 수중 음향 기준점(LBL)으로 위치를 보정하며 여섯 조건을 세 번씩 시험했습니다. [7쪽의 카메라·소나 시연](../../SENSORS.md)은 한 측선에서 센서 작동을 보여 줍니다. 아래 기록은 전체 지도를 조사한 별도 계산입니다.

**16쪽과 17쪽을 확인하려면** 저장소 최상위 호스트 터미널에서 아래를 실행하세요. 투입구에서 최대 300 m까지 목표점을 둔 조건을 고르고, 공개 면적의 95%에 도달한 시각을 초에서 분으로 바꿔 평균합니다. 흘수 오차는 각 시행에서 계산한 제곱평균제곱근 오차(RMSE)의 평균입니다.

```bash
python3 - <<'PY'
import csv
from statistics import mean
with open("results/nav10/routes.csv", encoding="utf-8-sig") as stream:
    rows = list(csv.DictReader(stream))
times = {}
for policy in ("fixed", "depth", "uniform", "adaptive"):
    runs = [r for r in rows if r["policy"] == policy and r["radius"] == "300"]
    assert len(runs) == 3
    times[policy] = mean(float(r["t95"]) for r in runs) / 60
    error = mean(float(r["draft95"]) for r in runs) * 100
    print(policy, f"{times[policy]:.2f}분, 흘수 오차 {error:.1f} cm")
for baseline in ("fixed", "uniform"):
    print(baseline, f"대비 적응형 단축 시간 {times[baseline]-times['adaptive']:.2f}분")
PY
```

적응형은 95%에 약 195.52분이 걸렸습니다. 25개 측선을 쓰는 고정형과 비교하면 95.5분, 같은 17개 측선에서 수심 조절도 같은 조건으로 맞추면 7.43분을 줄였습니다. 두 비교의 기준이 다릅니다. 복귀 때까지 관측하지 못한 면적 비율도 15쪽에서 함께 확인하세요.

| 열 이름 | 의미 |
|---|---|
| `policy` | `fixed`는 수심 20 m와 간격 23 m, `depth`는 가변 수심과 간격 23 m, `uniform`은 가변 수심과 간격 34.5 m, `adaptive`는 가변 수심과 관측 폭에 따른 간격 |
| `radius`, `seed`, `lines` | 목표점 최대 반경(m), 오차를 다르게 생성하는 반복 번호, 측선 수 |
| `t90`, `t95`, `t97`, `seconds` | 조사 면적 90%, 95%, 97%에 도달한 시간과 복귀까지의 시간(초) |
| `draft95`, `xy95`, `draft_end` | 95% 시점 흘수·수평 위치 RMSE와 복귀 시 흘수 RMSE(m) |
| `gap_pct`, `distance` | 복귀까지 유효 관측을 두 번 채우지 못한 면적 비율(%)과 총 이동 거리(m) |

이 표로 발표 수치를 다시 집계할 수 있습니다. 전체 LBL 운항 18회를 새로 계산하는 절차는 이 실습에 포함되지 않습니다.
