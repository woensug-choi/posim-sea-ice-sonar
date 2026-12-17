# 추가 실험과 기존 실행 예제

[처음부터 따라 하기](README.md)를 먼저 읽어 주세요. 이 문서는 앞서 수행한 세부 시험의 기록입니다. 아래 자동화 예제는 **실행** 절의 Bash 함수와 각기 다른 새 출력 경로를 사용합니다. 발표 3판의 전체 지도 비교는 README 4절과 5절에서 재현합니다.

## 실제 항적에서 흘수 복원을 먼저 확인하기

[기본 설치](README.md)를 마친 뒤 `python field_replay.py runs/data runs/field-replay`를 실행한다. 5월 5일 그림 5b의 0.5 m 지형과 1월 28일 0.1 m 지형에서 공개 항법 기록을 따라 광선을 계산한다. 각 날짜의 0.5 m 격자와 대조한다. 입력 파일은 PANGAEA에서 받아 SHA-256을 확인한다. 날짜별 NPZ에 좌표, 기준 격자, 재생 지도, 항적과 단일빔 대조값을, JSON에 복원 면적, 오차와 거리별 흘수 변화량을 저장한다. 공표 위치에 따른 지도 비교이며 현장 절대 정확도는 검증 중이다. [연구노트](RESEARCH_NOTES.md#현장-항적-재생과-경로-연구의-판정-순서)에 결과와 한계를 정리했다.

기본값은 위치 등급 1~3, 개별 핑 투영이다. `--legacy`는 기존 등급 1·2와 가운데 자세 투영을 재현한다. 별도 폴더를 사용한다.

## 재현성과 제어 비교를 다시 실행하기

중앙에서 동쪽 절반을 먼저 측량하고 서쪽 절반을 지나 돌아오는 시험은 아래와 같이 실행한다. 같은 자료와 유속장에서 복귀까지의 총시간(`return_s`), 실제 미관측 면적(`gap_m2`), 지도에서 빠진 면적(`missing_m2`), 여덟 지도 공통 위치의 흘수 오차(`common_rmse_m`)를 계산한다. 단순 운동 모형이다.

```sh
python paired_control.py runs/data runs/integrated/fixed/current.txt 20200505 1 0 runs/return-may.json --return-routes
```

`center`는 중앙에서 측량을 시작하고 곧장 복귀한다. `west`는 같은 순서로 측량한 뒤 서쪽 중앙을 왕복한다. `turn`은 남쪽 두 줄의 진행 방향을 바꿔 서쪽 절반을 한 번만 지나며 복귀한다. `outer`는 외곽 우선 대조군이다. 날짜 20200107·20200505, 유속 배율 1·1.5, 시드 0~4를 바꿔 각각 다른 JSON에 저장한다. [중앙 출발 연구노트](RESEARCH_NOTES.md#중앙에서-바로-측량하고-서쪽에서-돌아온-시험)에 20개 조건의 비교를 정리했다.

```sh
python -m unittest discover
python field_replay.py runs/data runs/holdout --holdout
python field_replay.py runs/data runs/diagnostic --holdout --deep-mode
python terrain_sonar.py runs/data runs/july-selection.json --freeze
python terrain_sonar.py runs/data runs/july-selection.json > runs/july-sonar.json
```

2월·9월 고해상도 조사에서 사전 설정 수심과 실제 수심 분포를 본 뒤 정한 추가 조건을 나눈다. 7월 14일 시험은 선정 목록과 원자료 해시를 고정한 뒤 같은 관측의 추측항법·SLAM을 비교한다. `terrain_check.py`는 별도의 격자 정합 대조 시험이다.

기존 POSIM 주행 자료가 있는 경우 아래의 `$A`는 `integrated`, `outer`, `center`를 포함하는 디렉터리다. `python fetch.py runs/data`로 두 표준 지도를 준비한다. 축약 실험은 추진기 물리를 생략하고 실제 제어 규칙과 소나·SLAM을 실행한다. `paired_control.py`의 출력은 각 조건마다 다른 이름을 쓴다.

```sh
python online_stop.py "$A" > runs/stop.json
flow="$A/integrated/fixed/current.txt"
python paired_control.py runs/data "$flow" 20200505 1 0 runs/depth-adjusted.json --four
python paired_control.py runs/data "$flow" 20200505 1 0 runs/depth-fixed.json --four --fixed-depth
python paired_control.py runs/data "$flow" 20200505 1 0 runs/one-revisit.json --revisit
```

날짜는 20200107·20200505, 유속 배율은 1·1.5, 시드는 0~4로 바꾼다. `--four`는 균등 4측선을 추가하며 네 지도 공통 칸으로 다시 채점한다. `--revisit`는 직접 복귀와 추정 빈칸 재관측 후 복귀를 비교한다. POSIM의 폭 단독 간격은 `--pilot width`, 로그 사후 채점은 `pilot_score.py`의 `--pair fixed width`와 `--pair width adaptive`를 쓴다. 원자료와 출력 명세는 [연구노트](RESEARCH_NOTES.md#재현성과-제어-재검토--912번)에 있다.

## 재현 범위

[원 논문 그림 3과 5](https://www.nature.com/articles/s41597-025-05223-1#Fig3)는 투입구 주위 약 300 m를 ROV 도달 범위로 설명한다. [M500 장비 논문](https://www.frontiersin.org/journals/marine-science/articles/10.3389/fmars.2017.00281/full)은 광섬유 테더 길이를 300 m로 명시한다. 기체가 갈 수 있는 거리와 비스듬한 빔이 관측하는 지점은 다르다. 그림 5b의 흘수 자료가 끝나는 곳에서 얼음이 끝난다고 가정하지 않는다.

현재 `scene.py`는 전체 그림 재현용 고정 경로에서 수평 반경 300 m를 측선 끝 계산에 쓴다. 원 논문의 간격 20~25 m와 약 30% 중첩 목표를 참고해 고정형은 23 m 간격을 유지한다. 실제 중첩률은 소나 관측 폭에 따라 달라진다. 적응형 비교는 중앙 120 m 정사각형에서 수행했다. [연구노트](RESEARCH_NOTES.md)에 더 넓은 고정 경로의 광선 재생과 측선 간격 비교를 별도로 기록했다. 그림 5b 전체에서 복귀까지 모의한 결과는 [발표 비교표](results/fig5b/MOSAiC-Fig5b-Comparison.csv)에 있다. 이 짧은 시험과는 운동 모형과 평가 면적이 다르다.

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
python final_figure.py runs/data "$pair" runs/hole-full runs/final8
```

[8번 최종 그림](final_figure.py)은 위에서 만든 투입구 출발 전체 자료와 외곽 우선 통합 시험을 사용한다. 한글 글꼴은 나눔고딕, Apple SD Gothic Neo, Noto Sans CJK KR, 맑은 고딕 중 하나가 필요하다. `runs/final8/final.png`에는 각 경로의 첫 90% 도달 시점까지 다시 푼 `target.npz`의 지도와 항적을 그린다. 오른쪽 관측률 곡선은 각 임무가 끝날 때까지 표시한다. `final.pdf` 2쪽에는 전체 25개 측선의 그림 5b 비교를 담는다.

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
3. 오른쪽은 각 칸의 복원 흘수에서 PANGAEA 수치 흘수를 뺀 값만 불투명한 색으로 표시하고 검은 선으로 같은 SLAM 경로를 그렸다. 빨강은 더 깊은 추정, 파랑은 더 얕은 추정, 흰색은 비교 불가를 뜻한다. 흘수 오차 색상은 ±0.5 m에서 포화된다. 원본 그림의 픽셀 색은 오차 계산에 쓰지 않는다.

원본은 [Anhaus 외 (2025), Scientific Data](https://doi.org/10.1038/s41597-025-05223-1)의 [Figure 5](https://www.nature.com/articles/s41597-025-05223-1/figures/5)이다. 원본과 수치 자료 모두 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)을 따른다. 그림은 5b 발췌, 좌표 표시, 반투명 중첩과 오차 표시를 추가했다.

## 자료와 평가 경계

[Anhaus 외, 2024, MOSAiC 멀티빔 흘수 v2.0](https://doi.pangaea.de/10.1594/PANGAEA.971872)과 [Anhaus 외, 2023, 1월 위치 기록](https://doi.pangaea.de/10.1594/PANGAEA.952706) 및 [5월 위치 기록](https://doi.pangaea.de/10.1594/PANGAEA.952745)을 사용한다. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)에 따라 두 날짜를 추출해 좌표를 변환하고 메시와 평가 격자를 구성했다.

원자료의 불규칙한 X·Y 좌표와 결측을 보존한다. 흘수 0~18 m 이외의 값과 결측은 장면을 연속으로 만들 때만 최근접 값으로 연장한다. SLAM은 원본 격자나 참위치를 받지 않으며 연장한 영역의 모의 관측도 볼 수 있다. 따라서 그 영역이 정합에 영향을 줄 수 있다. 채점에서는 세 핑 모두 원자료로 지지되는 삼각형을 맞힌 경우만 쓰고, 평균한 유효 빔이 두 개 이상 들어온 격자만 센다. 관측이 빈 곳은 채우지 않는다. 기준 자료가 장면 생성에도 쓰이므로 이 실험은 주어진 형상을 다시 측정하는 능력을 평가한다. 현장 정확도의 독립 검증에는 별도 관측이 필요하다.
