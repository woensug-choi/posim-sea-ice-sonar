# POSIM 미지 해빙 자율 탐사와 상향 소나 지도 작성

목표는 투입구에서 출발한 기체가 **해빙의 범위를 모르는 상태에서 관측 결과를 보고 다음 경로를 정하는 것**이다. SLAM은 위치와 지형을 추정하는 데 쓴다. [자율 탐사 시험](#경계를-알려-주지-않는-자율-탐사)과 아래의 그림 5b 재현·간격 비교는 서로 다른 시험이다.

[MOSAiC 논문 그림 5](https://pmc.ncbi.nlm.nih.gov/articles/PMC12141493/#Fig5)에서 **(b) 2020년 5월 5일**의 해빙을 비교 대상으로 삼는다. (a) 1월 7일은 별도의 장면으로 선택할 수 있다. [POSIM 1.2.0](https://github.com/IOES-Lab/POSIM/releases/tag/v1.2.0)에서 BlueROV2 Heavy의 추진기 8개로 지그재그 경로를 따라가며 상향 멀티빔 점군을 기록한다. 같은 기록에서 추측항법과 오프라인 SLAM으로 지도를 만들고, 실측 흘수와 비교한다. 흘수는 수면에서 얼음 밑면까지의 깊이다.

[초록 기준 체크리스트](ABSTRACT_PLAN.md)에서 이번 시험과 후속 연구를 구분한다. [한국어 연구노트](RESEARCH_NOTES.md)에 자료 선택, 제어식, 시험 판정과 결과를 기록했다. 아래는 새 작업 공간에서 실행하는 방법이다.

## 재현 범위

- 현장에서는 M500 ROV와 Imagenex DT101을 썼다. 시뮬레이션은 Heavy의 부력·유체력·추진기를 쓰고, POSIM P900 외형의 지름을 유지하며 길이를 줄여 원통 부분을 중앙 하우징 안에 배치했다. `base_link` 기준 방사 중심은 +143 mm, 헤드 상단은 약 +152 mm, 레일 상단은 +137 mm다. 충돌 형상에는 노출된 헤드를 원기둥으로 근사했다. 가상 수심 기준점은 +190 mm여서 수심 20 m일 때 소나 중심은 약 20.047 m다. 실제 장비의 기계 설계나 질량을 검증한 모델은 아니다.
- 480개 빔, 횡방향 120°, 진행방향 3°를 3개 광선으로 표본화한다. 설정은 240 kHz, 음속 1,436 m/s, 최대 거리 70 m, 9.37 Hz다. POSIM의 기하 점군에서 중앙 행을 읽고 연속 세 핑의 같은 빔 거리를 평균한다. CPU 음향 계산의 대역폭은 2 kHz로 간소화했다. 실측 빔 폭 0.75°, 후방산란, 신호 검출, CARIS 수동 편집은 모사하지 않았다.
- 두 날짜의 공개 위치 기록으로 주된 측선 방향과 속도를 정했다. 탐사 반경 300 m, 측선 간격 23 m, 직선 측선 25개로 계획했다. 시작점에서 49개 목표점을 차례대로 따라간다. 1월은 Y축 방향 0.55 m/s, 5월은 X축 방향 0.72 m/s다. 기수 방향을 유지한 채 전진과 후진을 교대한다. 논문에 나온 조사 방식에서 정한 경로이며 현장 항적의 일대일 재생은 아니다.
- `guide.cc`가 모의 동체 속도·자세·각속도·압력 수심으로 추력 명령을 계산한다. 속도 기준은 빙판 고정 좌표계에서 연속 추적을 가정한다. 실제 DVL의 잠금·손실과 ArduSub GUIDED 펌웨어를 시험하지 않았다. 해류는 유속 보상 시험에서만 켠다. 테더 장력과 해빙의 상대 이동·변형은 제외했다.
- `slam.py`는 이웃한 관측 영역의 흘수를 0.4 m 격자에 투영하고 약 30 m 구간의 수평 변위를 구한 뒤 XYZ 점군의 점-평면 ICP로 다듬는다. 형상이 단조롭거나 정합이 불안정하면 제약을 거른다. 첫 위치를 고정하고 항법과 정합 제약을 결합해 XY만 보정한다. 전체 임무는 오프라인으로 처리한다. 중앙 120 m 정사각형의 제어 시험에서는 측선 끝마다 해당 시점까지의 SLAM 결과를 제어에 반영한다.

## 실행

Linux amd64 Docker와 호스트 Python 3.13을 사용한다. 새 작업 폴더에서 시작한다. 각 출력 디렉터리는 한 번만 만들 수 있다. Docker가 만든 폴더에 호스트 사용자의 쓰기 권한이 필요하다. 원자료의 해시와 이미지 안의 Heavy 모델 해시를 확인한 뒤 진행한다. POSIM 개발 호스트에서는 해당 기기의 격리 실행·저장소 규칙을 먼저 적용한다.

```bash
set -e
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python fetch.py runs/data
python field_track.py runs/data > runs/data/track.json
image=ioeslab/posim@sha256:43e5d459a8d20677c8547d6a9d46b3e8dcf034308da206681552b65a0da29d30
docker pull --platform linux/amd64 "$image"
run_ice_posim() {
  docker run --rm --network none --cpus 3 -e OPENBLAS_NUM_THREADS=1 -e OMP_NUM_THREADS=1 -v "$PWD:/work" -w /work "$image" bash "$@"
}
run_ice_posim run.sh build
run_ice_posim run.sh plate runs/plate
python sonar.py runs/data runs/plate plate
day=20200505
run_ice_posim run.sh "$day" "runs/check/$day" --check --data runs/data
python sonar.py runs/data "runs/check/$day" "$day"
python reconstruct.py runs/data "runs/check/$day" "$day" --check
python timing.py "runs/check/$day"
run_ice_posim capture.sh runs/check/20200505 runs/view 28.13
run_ice_posim capture.sh runs/check/20200505 runs/view-clear 28.13 --clear
```

`runs/view/mount.png`와 `floe.png`, `survey.png`는 가장 가까운 기록 시각의 기체 자세를 고정하고 같은 지형에 조명과 카메라를 추가한 Gazebo 화면이다. 평판 검사는 흘수 2 m와 좌현 돌출부 4 m를 구별한다. 해빙 검사는 POSIM 거리와 동일 자세의 삼각형 첫 교차 거리를 비교한다. 유효 여부 일치율 99% 이상, 절대 거리 차이의 중앙값 5 cm 이하, 95백분위수 25 cm 이하가 통과 기준이다.

촬영할 때만 POSIM의 `posim::Underwater` 시스템을 적용한다. 열린 물을 향하는 광선에도 거리 안개와 마린 스노우가 보이도록 기체에서 49 m 떨어진 곳에 충돌 판정이 없는 배경을 둔다. `--clear`는 동일한 자세와 조명에서 이 시스템과 배경을 뺀다. 수중 부유물의 농도나 소나의 산란을 모델링한 장면으로 해석할 수 없다.

## 경계를 알려 주지 않는 자율 탐사

앞에서 준비한 환경을 쓴다. 실측 구역의 가장자리는 실제 얼음 끝을 뜻하지 않는다. 이 시험에서는 5월 지형을 잘라 세 가지 가상 빙판을 만든다. 내부 흘수는 최소 1 m로 두고 바깥에는 수면을 나타내는 높이 0 m의 반사면을 둔다. 소나가 유효한 수면 반사를 받는다는 가정이다.

`scene.py`는 출발점과 첫 직진 명령만 만든다. `edge_policy.py`는 모의 항법 추정치, 그때까지 도착한 상향 점군과 측선 정합으로 다음 목표를 정한다. `guide.cc`가 그 명령을 추진기에 반영한다. 진행 축과 왕복 규칙은 주어진다. 얼음 끝의 좌표, 다음 측선 방향과 측선 수는 입력하지 않는다. 세 조건의 수심은 20 m로 고정하고 추정 유속 보상을 켠다.

```bash
python current_map.py runs/data runs/auto
for variant in near far wide; do
  run_ice_posim run.sh 20200505 "runs/auto/$variant" --edge-probe "$variant" \
    --data runs/data --current runs/auto/flow.txt --compensate-current --ray-skips 1 --rtf 0
done
python edge_score.py runs/auto

for step in 1 4; do
  run_ice_posim run.sh 20200505 "runs/interval/$step/near" --edge-probe near --decision-m "$step" \
    --data runs/data --current runs/auto/flow.txt --compensate-current --ray-skips 1 --rtf 0
done
python interval_score.py runs/interval
```

기본 시험은 4 m씩 목표를 갱신하며 도달 전에 감속한다. 두 번째 시험은 같은 짧은 빙판에서 직선 순항 중 판단 간격만 1 m와 4 m로 바꾼다. 긴 환경에서는 1 m 간격이 목표점 49개 제한을 넘을 수 있어 이 비교를 `near`에 한정했다. 각 분석은 운항 중의 결정들을 시간 순으로 재현하고, 경계 좌표와 참 항적은 사후 채점에만 쓴다. `edge.png`, `interval.png`와 동명의 JSON에 그림과 수치가 저장된다. 측면 관측이 충분하다는 종료 판정만으로 전체 면적의 관측 완료나 귀환을 보장하지 않는다.

## 투입구에서 시작하는 5월 시험

현재 권장하는 시작 조건은 `--from-hole`이다. 빙판 좌표 원점의 투입구 아래, 기체 상단 수심 20 m에서 출발한다. 접근 중에도 위치와 핑을 누적한다. 직선 측선에서만 정합 제약을 구하며 접근·선회 핑도 전체 관측 면적에 센다. 하강과 귀환은 제외한다. 기존 기록을 재현할 때는 이 인자를 생략한다.

```bash
day=20200505
pair=runs/hole
for policy in fixed adaptive; do
  run_ice_posim run.sh "$day" "$pair/$policy" --pilot "$policy" --data runs/data --from-hole --ray-skips 1
  python timing.py "$pair/$policy"
done
python pilot_score.py runs/data "$pair"
python pilot_plot.py runs/data "$pair"
python pilot_coverage.py runs/data "$pair" > "$pair/coverage.json"
run_ice_posim capture.sh "$pair/fixed" "$pair/launch" 0

out=runs/hole-full
run_ice_posim run.sh "$day" "$out" --flight --from-hole --data runs/data
python reconstruct.py runs/data "$out" "$day"
python plot.py runs/data "$out"
python track_plot.py runs/data "$out"
```

위의 두 경로는 POSIM 소나가 실제로 생성한 점군으로 측선 끝에서 SLAM을 다시 푼다. `pilot.json`의 `approach_s`와 `approach_coverage`는 첫 측선이 시작된 항법 시점까지의 시간과 실제 관측 면적 비율이다. `target.footprint`와 `budget.footprint`는 각각 T90과 종료 때의 실제·추정 관측 영역을 사후에 비교한다. 투입구 출발과 측선 출발 기록을 섞어서 채점할 수 없다.

마지막 네 명령은 25개 측선 전체에 대한 POSIM 물리 주행과 Embree 광선 재생이다. 결과의 `source`가 `embree`인지 확인한다. 같은 출발점에서 POSIM 소나로 전체 주행하려면 새 폴더를 지정하고 `--flight`를 생략한다.

### 수심 조절과 해류 보상을 함께 적용하는 주 비교

양쪽 모두 투입구에서 시작해 관측 폭에 따라 다음 측선의 목표 수심을 20~22 m에서 조절한다. 같은 모의 해류를 물리 엔진에 공급하고, 제어기는 얼음·물 기준 속도 차로 추정한 유속을 추력에 반영한다. 고정형은 23 m 간격을 유지한다. 적응형은 관측 폭과 위치 불확실성으로 다음 간격을 정한다. 이후의 실제 수심과 항적은 서로 달라질 수 있다.

```bash
pair=runs/integrated
python current_map.py runs/data "$pair"
for policy in fixed adaptive; do
  run_ice_posim run.sh 20200505 "$pair/$policy" --pilot "$policy" --from-hole \
    --adjust-depth --current "$pair/flow.txt" --compensate-current --data runs/data --ray-skips 1
  python timing.py "$pair/$policy"
done
python pilot_score.py runs/data "$pair"
python pilot_plot.py runs/data "$pair"
python pilot_coverage.py runs/data "$pair" > "$pair/coverage.json"
python current_score.py runs/data "$pair" --integrated
```

`pilot_score.py`에서 두 장면과 유속장의 일치, 측선별 명령, 항법 입력, 핑 시각을 확인한다. `pilot.json`에 각 경로가 실제 유효 면적 90%를 처음 채운 시각과 그때까지의 공통 격자 흘수 오차를 기록한다. `coverage.json`은 임무 종료 시점의 미관측·중복 면적이다. `current_score.py --integrated`는 두 기체의 2 Hz 유속 기록과 보상 여부를 검증하고 각 경로의 직선 구간에서 횡오차와 진행속도를 측정한다. `pilot.png`에는 지도·항적·관측률·실제 수심을, `current.png`에는 유속장과 경로 추종 결과를 그린다.

### 가속 검증과 중앙 우선 경로 비교

짧은 왕복에서 `--rtf 2`(기존), `--rtf 4`, `--rtf 0`(대기 해제)를 비교한다. 모두 물리 스텝 0.01초, 전 광선 계산, 같은 기체 속도를 사용한다. `timing.json`의 물리 시계와 실제 처리 시간을 구별한다. 다음 네 주행에는 단거리 검증을 통과한 계수 0을 쓴다. 다른 기기에서 누락이나 지연이 크면 검증된 계수로 네 조건을 맞춘다.

```bash
for rate in 2 4 0; do
  out="runs/speed-$rate"
  run_ice_posim run.sh 20200505 "$out" --check --data runs/data --rtf "$rate" --ray-skips 1
  python sonar.py runs/data "$out" 20200505
  python timing.py "$out"
done
python current_map.py runs/data runs/order
for order in outer center; do
  pair="runs/order/$order"
  args=()
  if [ "$order" = center ]; then args+=(--center-first); fi
  for policy in fixed adaptive; do
    run_ice_posim run.sh 20200505 "$pair/$policy" --pilot "$policy" --from-hole \
      --adjust-depth --current runs/order/flow.txt --compensate-current --data runs/data \
      --rtf 0 --ray-skips 1 "${args[@]}"
    python timing.py "$pair/$policy"
  done
  python pilot_score.py runs/data "$pair"
  python pilot_plot.py runs/data "$pair"
  python pilot_coverage.py runs/data "$pair" > "$pair/coverage.json"
  python current_score.py runs/data "$pair" --integrated
done
python survey_order.py runs/data runs/order/outer runs/order/center runs/order
```

중앙 우선은 원점에서 동쪽으로 60 m를 관측한 후 양의 Y 쪽을 훑고 +46에서 −23 m로 옮겨 음의 Y 쪽을 조사한다. 69 m 전환도 시간과 관측에 포함한다. 첫 반 측선의 출발 가속 10 m는 속도 추종 통계에서 제외한다. `target.npz`와 `pilot.npz`는 각각 T90까지와 시간 한도까지의 자료로 구성한다. 네 주행이 모두 90%에 도달하면 `order.png`에 각 T90의 지도·경로를, `order.json`에 네 지도 공통 칸의 오차와 서쪽 중앙에서의 미관측 면적을 기록한다.

## 기존 측선 출발 시험

첫 측선에서 시작한 5월 전체 임무는 12.88 km이며 CPU 렌더링에 수 시간이 걸릴 수 있다. 아래 명령은 완주한 한 기록을 세 번 처리한다.

```bash
day=20200505
out="runs/native/$day"
run_ice_posim run.sh "$day" "$out" --data runs/data
python reconstruct.py runs/data "$out" "$day"
python reconstruct.py runs/data "$out" "$day" --central
python reconstruct.py runs/data "$out" "$day" --noisy
python sensitivity.py runs/data "$out" "$day"
python plot.py runs/data "$out"
python track_plot.py runs/data "$out"
python widths.py runs/data "$out" > "$out/widths.json"
python timing.py "$out"
```

- `fig5.png`는 같은 날짜의 실측 격자와 소나 복원 지도다. `fig5_tracks.png`의 주황색 선은 시뮬레이터가 기록한 기체의 실제 주행 궤적이다. 원 그림처럼 X −330~350 m, Y −320~320 m, 흘수 0~4 m로 표시한다. 4 m를 넘는 값도 오차 계산에는 원래 값으로 쓴다. `comparison.png`는 아래 세 패널의 5월 비교 그림이다. `profiles.png`는 수평 오차와 폭 2 m인 흘수 단면을 보여준다. 회색은 실측 유효 격자 안의 관측 부족, 흰색은 평가 범위 밖이다.
- `score.json`의 `truth`는 실제 모의 자세에서 세 핑 중 가운데 핑을 투영한 결과다. `dr`과 `slam`은 세 핑 평균을 쓰며 `common`은 세 지도가 모두 유효한 칸의 오차다. `coverage`는 유효 격자 수 기준이고 `area_m2`는 축 간격으로 가중했다. 결과를 실측 지도에 사후 정렬하지 않는다.
- `--central`은 중앙 ±42.5°의 340개 빔만 사용한다. 얼음 밑면과의 이격거리 18 m에서 약 30%의 이론 중복률에 대응하는 보조 조건이다. `--noisy`는 원래 전 시야에서 개별 거리마다 독립적인 표준편차 5 cm의 정규 잡음과 10% 누락을 준다. 세 핑이 모두 있어야 하므로 평균 후 약 27%가 사라진다. `sensitivity.json`은 동일 항적과 관측 부분집합을 확인하고 세 조건 공통 격자에서 오차를 비교한다.
- `run.sh`의 선택 인자 `--flight`는 물리 주행만 기록한다. 이 경우 `reconstruct.py`가 Embree로 기하 거리를 별도 계산한다. 이 결과는 `source=embree`로 분리한다. POSIM에서 점군을 수신한 전체 임무는 `source=native`다.

## 짧은 제어 시험과 관측 간격 점검

앞의 평판·왕복 검사를 통과하면 전체 임무와 별개로 아래 시험을 할 수 있다. 각 명령은 저장소 루트에서 실행한다. 임무마다 새 출력 경로가 필요하다. 실행 환경, `runs/data` 원자료와 각 임무의 출력 디렉터리 전체를 보관하면 다시 주행하지 않고 재채점할 수 있다.

```bash
day=20200505
for stride in 0 1; do
  out="runs/cadence/check$stride"
  run_ice_posim run.sh "$day" "$out" --check --data runs/data --ray-skips "$stride"
  python sonar.py runs/data "$out" "$day"
  python timing.py "$out"
done
for policy in fixed adaptive; do
  run_ice_posim run.sh "$day" "runs/pilot/$policy" --pilot "$policy" --data runs/data
done
python pilot_score.py runs/data runs/pilot
python pilot_plot.py runs/data runs/pilot
python flat_control.py runs/pilot/fixed
python pilot_coverage.py runs/data runs/pilot > runs/pilot/coverage-exploratory.json

for policy in fixed depth; do
  run_ice_posim run.sh "$day" "runs/depth/$policy" --pilot "$policy" --data runs/data
  python timing.py "runs/depth/$policy"
done
python pilot_score.py runs/data runs/depth --pair fixed depth
python pilot_plot.py runs/data runs/depth
```

`pilot.json`의 `target`은 실제 관측 면적 90%에 처음 도달할 때까지의 관측으로 다시 푼 지도다. `budget`은 최대 1,100초까지의 결과다. 먼저 끝나면 마지막 지도를 유지한다. 수심 결과는 `runs/depth/pilot.json`과 `runs/depth/pilot.png`에 생성된다. 이번 기록은 이를 `runs/depth.json`과 `runs/depth.png`에도 복사했다. `control.json`은 실제 항법을 합성 평면과 능선 위에서 재생한 대조 시험이다. `coverage-exploratory.json`의 중복은 두 개 이상의 다른 측선에서 각각 두 빔 이상 관측한 칸이다. 시간 계측은 `timing.json`에서 확인한다. POSIM 1.2.0은 설정 0과 1을 모두 1로 처리하며 기본값은 1이다.

[Ocean City ADCP 자료](https://doi.pangaea.de/10.1594/PANGAEA.934792)를 받아 해빙 상대 평균 흐름을 만든다. X=동, Y=북 가정과 흘수에 따른 공간 배율은 시험 조건이다. 자세한 계산은 연구노트의 유속 절에 있다. 두 방향의 물리 응답을 먼저 검사한다.

```bash
flow=runs/current
python current_map.py runs/data "$flow"
for mode in off on; do
  args=()
  if [ "$mode" = on ]; then args+=(--compensate-current); fi
  out="$flow/check-$mode"
  run_ice_posim run.sh 20200505 "$out" --check --data runs/data --current "$flow/flow.txt" "${args[@]}"
  python sonar.py runs/data "$out" 20200505
  python timing.py "$out"
done
python current_score.py runs/data "$flow" --check
for mode in off on; do
  args=()
  if [ "$mode" = on ]; then args+=(--compensate-current); fi
  out="$flow/$mode/fixed"
  run_ice_posim run.sh 20200505 "$out" --pilot fixed --data runs/data --current "$flow/flow.txt" "${args[@]}"
  python timing.py "$out"
done
python current_score.py runs/data "$flow"
```

`flow.json`에 시각별 관측과 평균 조건, `current-check.json`에 짧은 왕복 시험, `current.json`에 5개 측선의 보상 유무 비교가 기록된다. 속도와 횡방향 오차는 선회부를 뺀 직선 구간에서 집계한다.

## 그림 5b 읽는 법

1. 왼쪽 노란색은 조사 시간대의 공개 LBL 항적이며 측위 품질이 낮은 구간은 회색이다. 바탕은 [논문 그림 5](https://doi.org/10.1038/s41597-025-05223-1)에서 5월 지도 부분을 발췌했다. 가로·세로의 −300~300 m 주요 눈금 7개로 픽셀 좌표를 각각 보정했다.
2. 가운데는 같은 원본을 44% 불투명도로 두고 SLAM 좌표에 직접 집계한 0.5 m 격자와 경로를 겹쳤다. 실측 마스크로 잘라내거나 원본에 맞춰 변환하지 않는다. 사선은 연장 지형을 포함해 관측됐으나 실측 지형만으로는 두 표본에 못 미치는 격자다. `score.json`의 `extent`는 실측 지형에 걸린 같은 빔을 두 위치에서 투영한 뒤 X·Y 최대 폭을 각각 기록한다. 지도 전체 외곽에는 탐사 경계와 자료 누락도 영향을 준다.
3. 오른쪽은 각 실측 격자의 복원 흘수에서 PANGAEA 수치 흘수를 빼고 같은 SLAM 경로를 그렸다. 빨간색은 더 깊은 추정, 파란색은 더 얕은 추정, 회색은 비교 불가를 뜻한다. 흘수 오차 색상은 ±0.5 m에서 포화된다. 원본 그림의 픽셀 색은 오차 계산에 쓰지 않는다.

원본은 [Anhaus 외 (2025), Scientific Data](https://doi.org/10.1038/s41597-025-05223-1)의 [Figure 5](https://www.nature.com/articles/s41597-025-05223-1/figures/5)이다. 원본과 수치 자료 모두 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)을 따른다. 그림은 5b 발췌, 좌표 표시, 반투명 중첩과 오차 표시를 추가했다.

## 자료와 평가 경계

[Anhaus 외, 2024, MOSAiC 멀티빔 흘수 v2.0](https://doi.pangaea.de/10.1594/PANGAEA.971872)과 [Anhaus 외, 2023, 1월 위치 기록](https://doi.pangaea.de/10.1594/PANGAEA.952706) 및 [5월 위치 기록](https://doi.pangaea.de/10.1594/PANGAEA.952745)을 사용한다. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)에 따라 두 날짜를 추출해 좌표를 변환하고 메시와 평가 격자를 구성했다.

원자료의 불규칙한 X·Y 좌표와 결측을 보존한다. 흘수 0~18 m 이외의 값과 결측은 장면을 연속으로 만들 때만 최근접 값으로 연장한다. SLAM은 원본 격자나 참위치를 받지 않으며 연장한 영역의 모의 관측도 볼 수 있다. 따라서 그 영역이 정합에 영향을 줄 수 있다. 채점에서는 세 핑 모두 원자료로 지지되는 삼각형을 맞힌 경우만 쓰고, 평균한 유효 빔이 두 개 이상 들어온 격자만 센다. 관측이 빈 곳은 채우지 않는다. 기준 자료가 장면 생성에도 쓰이므로 이 실험은 주어진 형상을 다시 측정하는 능력을 평가한다. 현장 정확도의 독립 검증에는 별도 관측이 필요하다.
