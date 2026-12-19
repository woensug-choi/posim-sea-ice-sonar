# 해빙 밑면을 더 빨리 측량할 수 있을까?

북극에서는 얼음에 뚫은 구멍으로 수중 로봇을 내리고, 위쪽으로 소리를 보내 얼음 밑면까지의 거리를 잽니다. **흘수**는 수면에서 얼음 밑면까지의 깊이입니다. 로봇이 지나간 길을 **항적**, 측량을 위해 곧게 가는 한 줄을 **측선**이라고 합니다. 이 연구는 측선 간격과 로봇 수심을 바꿔 같은 면적을 더 빨리 관측할 수 있는지 살펴봅니다.

## 최신 발표 10판과 센서 실습

**Dropbox에서 바로 다운로드**　[발표 원본 PPTX · 영상 3편 포함](https://www.dropbox.com/scl/fi/2gxvaa05iph2dsm16yegz/MOSAiC-Fig5b-Film-v10.pptx?rlkey=ubfw32ufeg31rdh45vu21un6z&dl=1) · [7쪽 상향 소나·카메라 영상 MP4](https://www.dropbox.com/scl/fi/liqxuph6qby4zad1ij5it/MOSAiC-v10-07-Sonar.mp4?rlkey=dsziemw9upzen7z162nhxmx6t&dl=1)

[발표 PDF 32쪽](presentation/MOSAiC-Fig5b-Film-v10.pdf) · [GitHub에서 PPTX와 MP4 받기](https://github.com/woensug-choi/posim-sea-ice-sonar/releases/tag/film-v10) · [15~17쪽 수치 확인](results/nav10/README.md)

![시뮬레이션 22초에 기록한 로봇과 얼음, 상향 소나, 기체 카메라와 추정 경로](presentation/observations-v10.jpg)

**발표 7쪽과 같은 장면을 실행하려면** 아래 1~2절에서 설치와 입력 준비를 마친 뒤 [센서 실습의 터미널 1~4](SENSORS.md)를 따라 하세요. POSIM이 가상 해빙 아래에서 생성한 상향 소나와 기체·외부 카메라 영상을 ROS 2로 기록합니다. 마지막 명령이 좌표와 추정 경로를 붙여 MP4를 만듭니다. 3절의 중앙부 자율탐사와는 실행 순서가 다릅니다.

**발표의 결과를 확인하려면** [정상적인 음향 측위(LBL)를 적용한 18회 기록](results/nav10/routes.csv)에서 고정형과 적응형의 소요 시간과 흘수 오차를 다시 집계하세요. 아래 3~6절은 초기 비교 실험을 보존한 3판 기준입니다.

## 이전 발표 3판과 실험 안내

[발표 PDF 26쪽](presentation/MOSAiC-Fig5b-Film-v3.pdf) · [비교표 CSV](results/fig5b/MOSAiC-Fig5b-Comparison.csv) · [그림과 판정 기준](results/fig5b/README.md) · [참고문헌](presentation/MOSAiC-References.md) · [실험 데이터](https://github.com/woensug-choi/posim-sea-ice-sonar/releases/tag/fig5b-v3)

**Dropbox에서 바로 다운로드**  [발표 원본 PPTX · 37.6 MB](https://www.dropbox.com/scl/fi/sju3uoijeew0m8xfbzt1c/MOSAiC-Fig5b-Film-v3.pptx?rlkey=tq6vrlx29zr1zm09a1sibtqdn&dl=1) · [7쪽 상향 소나 영상 · 7.1 MB](https://www.dropbox.com/scl/fi/t1ml2mvospv2v38fz6wss/MOSAiC-Sonar.mp4?rlkey=982i9n4c8mzi50rbwwsbzr8o9&dl=1) · [17쪽 복귀 영상 · 2.6 MB](https://www.dropbox.com/scl/fi/6hw2wec7ovukjolexomen/MOSAiC-Return.mp4?rlkey=v7zc402ulc11f4du2686v4s39&dl=1)

![발표 15쪽의 세 경로별 90%, 95%, 97% 관측 시간](results/fig5b/figures/time-comparison.png)

**무엇부터 하면 되나요?** 모든 실험은 같은 2020년 5월 5일의 [MOSAiC 그림 5(b)](https://www.nature.com/articles/s41597-025-05223-1#Fig5)를 사용합니다. 목표에 따라 아래 순서를 고르세요.

| 하고 싶은 일 | 읽을 절 | 직접 얻는 결과 |
|---|---|---|
| 10판의 7쪽 영상 직접 녹화 | 1 → 2 → [센서 실습](SENSORS.md) | 카메라 2대와 소나 영상, 추정 경로와 수심이 담긴 MP4 |
| 3판 발표 그림과 숫자를 가장 먼저 확인 | 1 → 2 → 4 | 공개한 계산 결과로 지도, 단면도, 그래프와 표 다시 그리기 |
| POSIM에서 로봇에 운항 명령 내리기 | 1 → 2 → 3 | 중앙 120 m × 120 m의 추진기 운동, 가상 소나, 제어 결정 기록 |
| 현장 자료에서 시작해 경로 선택까지 재계산 | 1 → 2 → 5 → 6 | 그림 5b 전체에서 기록 경로 2회와 새 경로 18회 계산 |

현장 장비는 M500 기반 BEAST와 상향 멀티빔 소나 Imagenex DT101입니다. 여기서는 공개한 수치 지도를 얼음 밑면으로 만들고 POSIM의 BlueROV2 Heavy로 움직임을 시험합니다. 전체 구역 비교에는 계산량을 줄인 Python 운동 모형을 사용합니다. **3절의 짧은 Gazebo 주행만으로 발표 15쪽의 시간이 나오지는 않습니다.** 4~6절은 Docker 없이도 실행할 수 있습니다.

## 1. 설치하고 작업 폴더 열기

명령은 한 줄씩 위에서 아래로 실행하세요. 오류가 나오면 그 단계를 해결한 뒤 계속하세요. 줄 끝의 `\`는 다음 줄까지 한 명령이라는 뜻입니다. **호스트**는 내 컴퓨터의 터미널, **컨테이너**는 Docker가 띄운 별도 Linux 환경입니다. Windows에서는 Docker Desktop의 Linux 컨테이너와 WSL2의 Ubuntu Bash 터미널을 사용하세요. macOS에서는 터미널, Linux에서는 Bash를 사용합니다.

1. [Git](https://git-scm.com/downloads)과 [Python 3.13](https://www.python.org/downloads/)을 설치합니다. Python이 이미 있다면 `python3.13 --version`으로 확인합니다. 명령 이름이 `python`이고 버전이 3.13이면 아래의 `python3.13`만 `python`으로 바꿉니다.
2. **센서 실습 또는 3절을 실행할 때** [Docker Desktop](https://docs.docker.com/get-docker/)을 설치해 시작합니다. Ubuntu에서는 [Docker Engine 설치 절차](https://docs.docker.com/engine/install/ubuntu/)도 쓸 수 있습니다. `docker version`에 Client와 Server가 모두 나와야 합니다. POSIM은 해당 실습의 첫 터미널에서 내려받습니다.
3. 한국어 그림에는 macOS의 Apple SD Gothic Neo, Windows의 맑은 고딕, 나눔고딕, Noto Sans CJK KR 중 하나가 필요합니다. Ubuntu와 WSL에서는 **Python을 처음 실행하기 전** `sudo apt update && sudo apt install -y git curl unzip fonts-nanum`을 실행하세요.

**호스트 터미널**에서 아래를 실행합니다. 저장소를 한 번 복제한 다음부터는 `cd ~/posim-sea-ice-sonar`와 `source .venv/bin/activate`만 다시 하면 됩니다.

```bash
cd ~
git clone https://github.com/woensug-choi/posim-sea-ice-sonar.git
cd ~/posim-sea-ice-sonar
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r fig5b/analysis.lock
python -m pip check
python -m unittest discover
```

마지막에 `OK`가 나오면 기본 설치가 끝납니다. 검사 중 출력되는 모의 수치와 실제 실험 결과는 다릅니다. 10판 센서 실습은 `main` 또는 `git switch --detach film-v10`을 사용합니다. 3판 소스가 필요한 경우에만 `git switch --detach fig5b-v3`를 실행합니다. 새 실험은 항상 새 폴더에 기록하세요.

## 2. 얼음 지도와 유속장 준비하기

처음에는 발표 때 사용한 입력을 내려받으세요. 5절에서는 같은 입력을 원자료에서 만드는 방법을 다룹니다. ZIP 이름과 해시는 [검증 목록](results/fig5b/archives.sha256)에 있습니다. 아래 명령은 저장소 최상위에서 실행합니다.

```bash
mkdir -p runs
base=https://github.com/woensug-choi/posim-sea-ice-sonar/releases/download/fig5b-v3
curl -fL "$base/fig5b-input.zip" -o runs/fig5b-input.zip
grep '  fig5b-input.zip$' results/fig5b/archives.sha256 | (cd runs && shasum -a 256 -c -)
unzip -q runs/fig5b-input.zip -d runs/input
ls runs/input
```

`fig5b-input.zip: OK`를 확인합니다. Linux에서 `shasum`이 없다면 `shasum -a 256` 대신 `sha256sum`을 사용하세요. 두 날짜 표기가 비슷하므로 파일 이름은 바꾸지 마세요.

| 파일 | 들어 있는 것 | 쓰는 곳 |
|---|---|---|
| `20200505.npz` | 얼음 밑면의 가로·세로 좌표와 흘수 | POSIM 장면 생성 |
| `2020-05-05.npz` | 기준 흘수, 현장 위치·수심·시각, 재생할 소나 위치 | 발표용 전체 지도 계산 |
| `flow.txt` | 5 m 간격의 모의 수평 유속장 | 두 실험의 해류와 보상 |
| `CREDITS.md` | 원자료 DOI와 가공 내역 | 자료 출처 확인 |

### 해빙의 3D 형상은 어떻게 만들었나요?

[해빙 모델을 원자료에서 직접 만드는 절차](ICE_MESH.md) · [완성한 OBJ와 SDF 받기](https://github.com/woensug-choi/posim-sea-ice-sonar/releases/download/fig5b-v3/fig5b-ice.zip)

수치표의 각 위치에 높이 `Z = −흘수`를 주고 이웃 점 네 개를 삼각형 두 개로 연결합니다. 아래 첫 줄은 실측점으로 만든 밑면만 단일 OBJ로 내보냅니다. 두 번째 줄은 가상 소나를 위해 공백을 임시로 연장한 표면을 156개 OBJ로 나눕니다. 위쪽 얼음 표면이나 두께를 가정하지 않았습니다. 3절에서 장면을 만들 때도 같은 함수를 호출하므로 이 두 줄은 형상을 따로 보고 싶을 때만 실행하세요.

```bash
python ice_mesh.py runs/input 20200505 runs/cad --measured-only
python ice_mesh.py runs/input 20200505 runs/tiles
```

## 3. POSIM 설치와 터미널별 제어 실습

[POSIM 1.2.0](https://github.com/IOES-Lab/POSIM/releases/tag/v1.2.0)의 **빌드된 Linux amd64 이미지**를 설치합니다. 이미지 안에 ROS 2 작업 공간, Gazebo, 로봇과 소나가 있습니다. 이 저장소의 별도 C++ 플러그인만 CMake로 빌드합니다. 여기에는 `ros2 launch`용 패키지가 없고 이미지 안의 POSIM을 다시 `colcon build`할 필요도 없습니다. Apple Silicon에서는 amd64 에뮬레이션이 느릴 수 있습니다.

세 터미널이 한 컨테이너를 공유합니다. 터미널 1에서만 `docker run`을 실행합니다. 터미널 2와 3은 `docker exec`로 그 컨테이너에 들어갑니다. 호스트의 저장소가 컨테이너의 `/work`에 그대로 연결됩니다. 예제는 그래픽 창 없이 실행되며 모든 명령을 직접 입력할 수 있습니다.

### 터미널 1에서 POSIM을 설치하고 시뮬레이터를 대기시키기

호스트에서 시작합니다. `docker pull`은 최초 한 번만 필요합니다. 이미지 파일은 압축 상태로 약 6 GB이고 압축을 풀 공간도 필요합니다.

```bash
cd ~/posim-sea-ice-sonar
image=ioeslab/posim@sha256:43e5d459a8d20677c8547d6a9d46b3e8dcf034308da206681552b65a0da29d30
docker pull --platform linux/amd64 "$image"
docker run --rm -it --name ice-demo --platform linux/amd64 --network none --cpus 3 \
  -e OPENBLAS_NUM_THREADS=1 -e OMP_NUM_THREADS=1 -e GZ_PARTITION=ice_demo \
  -e ICE_PILOT_SOCKET=/tmp/ice-pilot.sock -v "$PWD:/work" -w /work "$image" bash
```

프롬프트가 바뀌면 컨테이너 안입니다. 아래의 [환경 설정](posim_env.bash)은 POSIM을 불러와 모델·플러그인 경로와 CPU 소나를 지정하고 Heavy 모델 파일을 검사합니다. 실행 명령은 들어 있지 않습니다.

```bash
cd /work
source ./posim_env.bash
gz sim --versions
python3 -c 'import numpy, scipy.ndimage'
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j2
ls build/libguide.so
```

`model.sdf: OK`, Gazebo Sim `10.5.0`, `Built target guide`를 확인합니다. 이어서 같은 터미널에서 중앙에서 측량을 시작하는 **적응형** 장면을 만듭니다.

```bash
python3 scene.py "$sdf" 20200505 runs/demo/adaptive --data runs/input \
  --pilot adaptive --from-hole --center-first --adjust-depth \
  --current runs/input/flow.txt --compensate-current --ray-skips 1 --rtf 0
cd /work/runs/demo/adaptive
cat waypoints.txt
gz sim -s --headless-rendering -v 3 "$PWD/world.sdf" >sim.log 2>&1
```

처음 두 점은 중앙 `(0, 0)`과 동쪽 `(60, 0)`입니다. 목표점의 z는 기체 기준이며 압력 수심 20 m일 때 −20.19 m입니다. `--ray-skips 1`은 모든 광선을 쓰고 `--rtf 0`은 실시간 속도 제한을 풉니다. 마지막 명령에 `-r`을 넣지 않아 **아직 움직이지 않습니다**. 이 창은 그대로 두세요.

### 터미널 2에서 다음 측선을 정하는 제어기 켜기

새 호스트 터미널에서 첫 줄을 실행해 같은 컨테이너에 들어갑니다. 다음 줄부터는 그 안에서 실행합니다.

```bash
docker exec -it -w /work ice-demo bash
source ./posim_env.bash
cd /work/runs/demo/adaptive
python3 -u -m pilot --serve
```

`Pilot ready /work/runs/demo/adaptive`가 보이면 준비됐습니다. 측선 끝에 도착할 때마다 이 창에 결정이 한 줄씩 출력됩니다. [pilot.py](pilot.py)는 방금 지나온 항적과 소나를 읽고 위치를 보정한 뒤 다음 측선과 수심을 정합니다. [guide.cc](guide.cc)는 Gazebo 안에서 매 물리 단계마다 자세와 속도를 읽어 8개 추진기에 추력을 보냅니다. 운항 중 로봇을 계속 움직이는 제어기는 이 플러그인입니다. 별도 ROS 노드나 키보드 조종은 필요 없습니다.

### 터미널 3에서 출발 명령을 보내고 상태 확인하기

세 번째 호스트 터미널에서 첫 줄로 들어간 뒤 나머지를 실행합니다.

```bash
docker exec -it -w /work ice-demo bash
source ./posim_env.bash
gz service -l | grep /world/ice/control
gz service -s /world/ice/control --reqtype gz.msgs.WorldControl \
  --reptype gz.msgs.Boolean --timeout 5000 --req 'pause: false'
cd /work/runs/demo/adaptive
tail -f sim.log
```

**실제 출발 명령은 `pause: false`입니다.** 서비스 이름이 먼저 보여야 합니다. 응답이 `data: true`이고 `Guide t=` 뒤의 시간이 증가하면 운항 중입니다. 네트워크를 차단한 컨테이너에서 `127.0.0.1` 안내가 나올 수 있습니다. `Ctrl+C`로 이 창의 로그 보기만 끝낼 수 있습니다. 일시정지는 같은 서비스 명령의 마지막 값을 `'pause: true'`로 바꿔 보냅니다.

첫 측선 끝에서 터미널 2의 `width_p10_m`은 좁게 관측된 구간을 대표하는 폭, `next_y_m`은 다음 측선의 가로축에 수직인 위치, `next_depth_m`은 다음 목표 수심입니다. 첫 줄은 비교할 이웃 측선이 없어 23 m 간격으로 시작합니다. `next_y_m=99`는 종료 신호입니다. 실제 99 m를 이동하지 않습니다.

```bash
tail -1 decisions.jsonl
tail -2 waypoints.txt
wc -l nav.txt
ls -lh cloud.bin
```

### 주행이 끝난 뒤 검사하고 고정형과 비교하기

터미널 1의 프롬프트가 돌아오면 그 **컨테이너 안**에서 실행합니다. `complete.txt`에는 시뮬레이션 시간이 초 단위로 남습니다. 한 소나 프레임은 5,768바이트입니다.

```bash
cat complete.txt
test -s cloud.bin && test $(( $(stat -c %s cloud.bin) % 5768 )) -eq 0 && echo "cloud OK"
```

고정 간격도 돌리려면 터미널 3의 로그 보기를 Ctrl+C로 끝내고, 터미널 2에서 제어기가 종료됐는지 확인하세요. 세 창 모두 `cd /work`를 실행합니다. 터미널 1에서 장면 생성부터 반복하세요. **세 터미널 모두** `runs/demo/adaptive`를 `runs/demo/fixed`로 바꾸고 장면 생성 때 `--pilot fixed`를 씁니다. 이미 컨테이너 안에 있는 창에서는 `docker exec`를 생략합니다. 아래 비교 명령은 `runs/demo` 안의 `fixed`와 `adaptive` 두 폴더가 모두 있어야 합니다. 이 짧은 시험의 두 경로는 모두 수심을 조절합니다. 5절에서 수심까지 20 m에 고정한 경우는 `constant-300`입니다.

두 주행을 마치면 터미널 2와 3에서 먼저 `exit`하고, 터미널 1에서 마지막으로 `exit`합니다. 생성한 파일은 호스트에 남습니다. 아래는 **호스트**에서 실행합니다. Linux에서 Docker가 만든 결과 폴더에 쓰지 못하면 본인이 방금 만든 `runs/demo`의 소유권만 `sudo chown -R "$(id -u):$(id -g)" runs/demo`로 돌려놓으세요.

```bash
cd ~/posim-sea-ice-sonar
source .venv/bin/activate
python timing.py runs/demo/adaptive
python timing.py runs/demo/fixed
python pilot_score.py runs/input runs/demo
python pilot_plot.py runs/input runs/demo
python pilot_coverage.py runs/input runs/demo > runs/demo/coverage.json
```

`runs/demo/pilot.png`에서 경로·관측률·수심을, `pilot.json`에서 90% 도달 시간과 흘수 오차를, `coverage.json`에서 놓친 면적을 확인합니다. 두 경로 모두 출발 후 최대 1,100초까지의 관측을 평가합니다. 짧은 실험은 중앙 120 m의 제어 기능을 점검합니다. 전체 구역과 복귀 시간 비교는 다음 절에서 합니다.

[실제 실행 그래프](results/posim/pilot.png) · [측선 결정과 오차](results/posim/pilot.json) · [미관측 면적](results/posim/coverage.json) · [고정형 소나 기록](results/posim/fixed/timing.json) · [적응형 소나 기록](results/posim/adaptive/timing.json)

| 중앙 구역에서 POSIM을 한 번씩 실행한 결과 | 고정 간격 | 적응 간격 |
|---|---:|---:|
| 마지막 측선까지의 모의 운항 시간 | 951.79초 | 951.73초 |
| 관측하지 못한 면적 | 19.39 m² | 18.89 m² |
| 소나 수신 횟수 / 순번 누락 | 8,979회 / 0회 | 8,979회 / 0회 |

두 방식 모두 중앙에서 시작해 Y 좌표가 0, 23, 46, −23, −46 m인 다섯 측선을 지났습니다. 왜 같은 길을 갔을까요? 예를 들어 Y가 23 m일 때 적응형은 다음 간격을 약 39 m로 계산했습니다. 하지만 [양의 Y 방향 마지막 측선](pilot.py)은 46 m에 있으므로 23 m만 더 이동했습니다. 두 방식 모두 끝에서 멈추며 이 실습에는 중앙 복귀가 없습니다. 여기서는 제어 명령과 소나 수신을 점검할 수 있습니다. 0.06초 차이로 적응형의 시간 절약을 판단할 수는 없습니다.

### BlueROV2 Heavy 테더 시험

[POSIM 테더 패키지](https://github.com/IOES-Lab/POSIM/pull/89)가 설치된 환경에서 `--tether`에 해빙 예제의 설정 파일을 지정한다. 기존 조사와 비교할 수 있도록 이 옵션을 생략하면 예전과 같이 테더 없이 실행한다. 테더를 사용하면 기본 목표 배율은 실시간 1배다. 설정 파일 옆 `heavy/`의 메시와 재질, 설정 파일의 수중 조명과 시야 감쇠를 함께 불러온다. `ice.sdf.in`만 따로 복사하지 말고 설치 경로를 지정한다. 화면 없이 운동만 기록하는 `--flight`에는 이 렌더링을 적용하지 않는다. 성능 시험에서는 `--rtf`로 배율을 지정할 수 있다. 아래 명령은 POSIM 컨테이너에서 2020년 5월 5일 MOSAiC 관측 자료를 준비한 후 실행한다.

```bash
source /opt/posim_ws/install/setup.bash
./run.sh build
template="$(ros2 pkg prefix --share posim_gz_tether)/examples/ice_survey/ice.sdf.in"
./run.sh 20200505 runs/tether-check --check --tether "$template"
```

투입구 원점의 해빙 밑면에 릴을 달고 30 cm 아래에서 줄이 나오도록 했다. 5월 5일 자료에서 밑면은 수심 2.02 m, 사출구는 수심 2.32 m에 있다. 테더 끝은 선미에 연결한다. 시작할 때 사출구에서 선미까지의 직선거리에 5 cm를 더해 줄을 풀어 둔다. 위 `--check` 경로의 초기 길이는 약 30.54 m다.

줄과 릴의 물성은 POSIM 해빙 데모의 설정을 그대로 쓴다. 외경 3 mm, 질량 8.2 g/m인 피복 광섬유를 가정했다. 밀도 1,025 kg/m³인 해수에서 부력을 뺀 무게는 약 0.0094 N/m다. 여유가 생긴 줄은 천천히 가라앉아 기체가 멀어질수록 아래로 처진다. 절점의 목표 간격은 6 cm다. 설정 파일의 `<spacing>` 값을 줄이면 굽힘을 더 세밀하게 계산할 수 있지만 계산량이 늘어난다. 릴 쪽 장력이 0.35 N에 이르면 사출을 시작하고, 0.28 N 아래로 떨어지면 릴의 관성에 따라 감속해 멈춘다. 회수는 `/ice/retrieve`로 명령한다.

설정 파일에서 `<visual_brightness>1.25</visual_brightness>`로 줄만 조금 더 밝게 표시한다. 범위는 0부터 2까지다. 생략하면 1이고 0이면 화면에서만 숨긴다. `<visual_diameter>`는 화면에 그리는 굵기다. 두 설정 모두 줄의 물성이나 소나 설정에 영향을 주지 않는다.

`cable.csv`에 장력과 길이, 비틀림을 기록하고 `cable.csv.nodes`에 각 시점의 줄 좌표를 기록한다. 수심까지 고려하면 반경 300 m인 전체 조사 경로는 이 릴의 한계를 넘는다. 짧은 구간에서 시험한다.

테더 모드에서는 Gazebo가 전방 RGB 카메라를 사용해 수중 장면을 초기화한다. 항법에는 이 영상을 쓰지 않는다. 위 명령은 화면 없이 실행한다. GUI를 지원하는 POSIM 환경에서 기체와 줄을 보려면 저장소 루트에서 별도 폴더에 같은 시험을 생성한다.

```bash
source ./posim_env.bash
python3 scene.py "$sdf" 20200505 runs/tether-view --check --tether "$template"
(cd runs/tether-view && gz sim -r world.sdf)
```

연구용 해빙 타일은 소나와 화면에 쓰이며 테더와 충돌하지 않는다. 해빙과 테더의 접촉은 [POSIM 해빙 데모](https://github.com/IOES-Lab/POSIM/tree/feature/rov-tether-winch/gazebo/posim_gz_tether/examples/ice_survey)에서 확인한다. 데모에서는 [MOSAiC 해빙 관측자료](https://doi.org/10.1594/PANGAEA.971872)의 2020년 5월 5일 격자에서 잘라낸 99 × 99개 관측점으로 시각화와 충돌에 같은 표면을 사용한다. 데모의 ROV는 12 m 전진한 뒤 정지하고 후진한다. 이어서 기수를 유지한 채 다시 전진하면서 수심 5.45 m에서 3.85 m까지 올라가 해빙 밑면에 접근한다. 이 시연은 SLAM 정확도 평가와 분리했다.

## 4. 저장한 결과로 발표 그림 다시 그리기

**호스트 터미널 한 개**면 됩니다. 새 폴더에서 보관된 집계표를 제외하고 압축을 풉니다. 시뮬레이터를 켜지 않아도 됩니다. 2절에서 받은 입력 외에 경로별 지도와 관측 시각을 담은 ZIP(약 493 MB)을 받습니다. `D`는 그림과 표를 쓸 폴더, `R`은 계산 중간 파일을 놓을 폴더, `H`는 현장 재생에 쓰는 배열 파일입니다.

```bash
cd ~/posim-sea-ice-sonar
source .venv/bin/activate
base=https://github.com/woensug-choi/posim-sea-ice-sonar/releases/download/fig5b-v3
curl -fL "$base/fig5b-maps.zip" -o runs/fig5b-maps.zip
grep '  fig5b-maps.zip$' results/fig5b/archives.sha256 | (cd runs && shasum -a 256 -c -)
export D="$PWD/runs/redraw" H="$PWD/runs/input/2020-05-05.npz"
export R="$D/work" PYTHONPATH="$PWD" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir "$D" && mkdir "$R"
unzip -q runs/fig5b-maps.zip -d "$D" -x summary.json quality.json section.json
python fig5b/analyze.py
python fig5b/prefix_stats.py
python fig5b/export.py
python fig5b/maps.py
python fig5b/section.py
python fig5b/chart.py
python fig5b/verify.py "$D"
```

`analyze.py`는 20개 주행의 종료 지표를 계산합니다. `prefix_stats.py`는 90·95·97%에 처음 도달했을 때까지의 자료로 계산해 둔 결과를 집계합니다. `export.py`는 한글 CSV를 씁니다. 이어지는 세 명령은 지도, 단면, 시간 그래프를 각각 그립니다. 마지막에 **발표 비교표 8행 일치**가 나와야 합니다. 이 검사는 표에 표시한 자릿수와 그림 파일 생성을 확인합니다. 물리 모형의 현장 정확도를 검증하는 시험은 별도입니다.

파일 탐색기에서 `runs/redraw`를 엽니다. Mac은 `open "$D"`, Ubuntu 데스크톱은 `xdg-open "$D"`, WSL은 `explorer.exe "$(wslpath -w "$D")"`로 열 수 있습니다.

| 발표 쪽 | 파일 또는 명령 | 무엇을 확인할까요? |
|---|---|---|
| 5~6, 8 | `record-track.png`, `record-remap.png`, `record-res.png` | 공개 지도 위 현장 항적, 복원 흘수, 복원값에서 공개값을 뺀 오차 |
| 7, 17 | [영상 제작 절차](fig5b/video/README.md) | 가상 소나가 얼음을 보는 과정과 중앙으로 복귀하는 모습 |
| 9 | `clock_audit.json` | 기록 시각과 초속 0.72 m로 다시 이동한 시간의 차이 |
| 11~13 | `constant-300-0-section.png`, `adaptive-300-0-section.png`, 각각의 `-route.png` | 수심, 관측 폭과 측선 간격이 바뀌는 순서 |
| 14 | `quality.json`의 `pair`, `summary.json`의 `dr_m`과 `slam_m` | 같은 주행에서 위치 보정 전후의 흘수 오차와 수평 위치 오차 |
| 15~16, 21 | `time-comparison.png`, `MOSAiC-Fig5b-Comparison.csv` | 95%까지 걸린 시간, 그때의 오차, 복귀까지의 총시간 |
| 19, 22 | `record-gap.png`, `diagnosis.json`, `adaptive-300-0-remap.png`, `adaptive-300-0-res.png` | 측량하지 못한 위치와 측량한 곳의 흘수 오차 |
| 23~24 | `quality.csv`, `adaptive-300-0-gap.png`, `adaptive-310-0-gap.png` | 조건별 반복 결과와 반경을 늘렸을 때 남는 미관측 영역 |

`-remap`의 흐린 배경은 원래 지도의 크기를 비교하기 위한 것입니다. `-res`는 오차만 표시합니다. 파랑은 더 얕게, 빨강은 더 깊게 추정한 곳입니다. 색 범위 ±0.5 m는 표시 범위입니다. 흰 곳은 오차를 구할 수 없는 곳이므로 0 m로 세지 않습니다. `-gap`의 주황색은 관측이 부족한 영역입니다.

## 5. 원자료와 제어 규칙으로 직접 계산하기

4절은 보관된 결과를 사용했습니다. 여기서는 항적과 얼음 지도로부터 가상 광선을 다시 쏘고 다음 측선도 새로 정합니다. 4절을 생략해도 됩니다. 중간 광선 파일이 커서 디스크에 수 GB의 여유가 필요합니다. 모의 시간 수 시간과 컴퓨터가 계산하는 시간은 다릅니다.

### 5.1 원자료에서 입력 만들기

2절의 검증된 입력을 그대로 쓰려면 이 단계만 건너뜁니다. 원자료를 내려받을 경우 아래 명령을 호스트에서 차례대로 실행합니다.

```bash
cd ~/posim-sea-ice-sonar
source .venv/bin/activate
python fetch.py runs/data
python fig5b/prepare.py runs/data runs/source/2020-05-05.npz
python current_map.py runs/data runs/source
cp runs/data/20200505.npz runs/source/20200505.npz
```

- [멀티빔 흘수](https://doi.org/10.1594/PANGAEA.971872)에서 5월 5일 값 1,083,292개를 읽습니다. 발표 분석은 0~18 m를 유효 범위로 정해 음수 254개를 제외한 1,083,038개 격자를 사용합니다. 격자 한 개는 지도 위 가로와 세로가 약 0.5 m인 작은 사각형입니다. 실제 좌표 간격을 곱해 더한 기준 면적은 271,585.29 m²입니다. 지도가 끝나는 곳을 얼음 가장자리로 가정하지 않습니다.
- [같은 잠항의 위치 기록](https://doi.org/10.1594/PANGAEA.952745)에서 07:35~12:58 UTC, 수심 17~23 m, 위치 등급 1~3을 사용합니다. 여섯 구간에서 소나 위치를 계산합니다. 구간 사이 빈 시간을 가상의 관측으로 채우지 않습니다.
- [한 지점의 ADCP 유속](https://doi.org/10.1594/PANGAEA.934792)에서 같은 시간대 수심 22 m의 유속과 빙판 속도의 차를 구합니다. 주변 흘수가 깊을수록 흐르는 단면이 좁아진다고 가정해 국소 유속을 조절합니다. `runs/source/flow.png`에서 관측 시계열과 가정한 유속장을 비교하세요. 공간 전체에서 측정한 해류나 로봇에 탑재한 ADCP 자료로 해석하지 않습니다.

`prepare.py`는 계산에 필요한 배열 7개만 만듭니다. 보관본에는 이전 진단 배열도 들어 있어서 ZIP 전체의 해시는 달라집니다. 2절도 실행했다면 아래처럼 실제로 쓰는 배열과 유속장을 대조합니다.

```bash
python - <<'PY'
import numpy as np
a = np.load("runs/input/2020-05-05.npz")
b = np.load("runs/source/2020-05-05.npz")
for key in ("x", "y", "ref", "track", "t", "use", "poses"):
    np.testing.assert_array_equal(a[key], b[key])
    print(key, b[key].shape, "OK")
PY
cmp runs/input/flow.txt runs/source/flow.txt && echo "flow OK"
```

### 5.2 기록된 경로를 재생해 복원부터 점검하기

호스트에서 변수를 설정합니다. **5.1을 실행했다면** 첫 번째 `input=` 줄에서 `runs/input`을 `runs/source`로 바꾸세요. 이후 5.4까지 같은 터미널에서 계속합니다.

```bash
cd ~/posim-sea-ice-sonar
source .venv/bin/activate
input="$PWD/runs/input"
export H="$input/2020-05-05.npz" CURRENT="$input/flow.txt"
export D="$PWD/runs/recalculate"
export R="$D/work" PYTHONPATH="$PWD" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir "$D" && mkdir "$R" "$D/outputs"
python fig5b/grid.py
python fig5b/quality.py record
cat "$D/outputs/record.json"
```

`grid.py`가 초당 약 9.37번, 매번 480개 방향으로 소나를 모의합니다. 연속 세 번의 송신을 묶고, 각 방향에서 같은 격자에 들어간 유효 반사점은 한 번으로 셉니다. 관측이 두 번 이상 남은 격자만 복원합니다. `pings`는 172,686회, `coverage`는 약 0.98136, `gap_m2`는 약 5,063.4, `rmse_m`는 약 0.1777입니다. RMSE는 각 지점의 오차를 제곱해 평균한 뒤 제곱근을 취한 값입니다.

다음은 같은 경로를 일정한 속도로 재생합니다. `constant`는 여섯 구간의 현장 항적을 초속 0.72 m로 따라갑니다. 기록이 끊긴 다섯 곳은 소나를 끈 채 같은 속도로 직선 연결하며 그 이동 시간을 합산합니다. 실제 공백 중 경로는 알 수 없습니다. 새로 계획한 고정 측선 경로는 뒤의 `constant-300`입니다.

```bash
python fig5b/match.py
python fig5b/quality.py constant
python fig5b/clock_audit.py
python fig5b/diagnose.py
```

`outputs/constant.json`의 `t95`를 60으로 나누면 264.5분입니다. 시간 기록대로 재생한 `record`는 약 279.3분입니다. `diagnosis.json`은 미복원 원인을 분해합니다. 주변 값으로 보간한 그림은 보조 설명용으로만 사용합니다.

### 5.3 새 경로를 한 번 주행하고 판단 내용 읽기

```bash
python fig5b/drive.py adaptive 300 0
python - <<'PY'
import json, os
from pathlib import Path
run = json.loads((Path(os.environ["D"]) / "outputs/adaptive-300-0.json").read_text())
for c in run["commands"][:3]:
    print("측선 위치", c["y"], "관측 폭", c["width"], "채택한 간격", c["step"])
print("측선 수", run["lines"], "복귀까지 걸린 초", run["end_s"])
PY
```

첫 인수는 제어 방식, 두 번째는 계획 반경(m), 세 번째는 센서 오차를 재현하는 난수 번호입니다. `0`은 첫 반복입니다. 이 주행에서 17개 측선이 생깁니다. 처음에는 중앙을 지나며 23 m 간격을 쓰고, 그다음에는 40 m를 선택해 측선 위치가 0 → 23 → 63 m로 바뀝니다.

얼음이 아래로 돌출되면 로봇과 얼음 사이 거리가 줄어 한 번에 보는 폭이 좁아집니다. 폭이 좁으면 로봇이 더 깊이 내려가 폭을 회복합니다. 폭이 충분하고 위치도 확실하면 다음 측선을 더 멀리 둡니다.

- **간격**은 방금 측선의 관측 폭 중 하위 10% 지점의 값 `W`와 수평 위치 불확실성 `σ`로 정합니다. `0.70 × W − 2 × σ`를 18~40 m로 제한해 다음 간격을 제안합니다. 끝 측선은 반경에서 24 m를 뺀 위치에 맞춰 실제 간격이 짧아질 수 있습니다. 첫 적응형에서는 263 m에서 276 m로 13 m만 이동한 뒤 반대편 −23 m로 넘어갑니다. 30%는 목표 겹침률입니다. 이웃 지형과 맞출 수 없을 때는 23 m로 돌아갑니다.
- **수심**은 `(62.52 − W) / (2 × tan 60°)`만큼 조절합니다. 한 번에 최대 1 m, 목표 수심은 20~22 m입니다. 이 식은 특정 능선 하나보다 방금 지나온 측선 전체의 폭에 반응합니다.
- **위치 보정**은 이웃 측선에서 겹쳐 본 얼음의 모양을 맞춰 수평 위치를 고칩니다. 이 과정에서 위치와 지도를 함께 추정하는 방식을 SLAM이라고 합니다. 반경, 진행 순서와 복귀 규칙은 미리 정했고 해빙의 형태는 경로 결정에 직접 제공하지 않습니다.

### 5.4 나머지 조건을 반복하고 최종 표와 그림 만들기

아래는 **Bash** 문법입니다. 앞에서 실행한 적응형 첫 주행을 제외하고 17회를 더 계산합니다. 300 m에서는 네 가지 방법을, 310 m에서는 두 가지를 각각 세 번 실행합니다. 310 m에서는 95% 도달 시각만 산출하고 그 시점의 흘수 오차는 계산하지 않아 표에 빈칸으로 남습니다. 중간에 오류가 나오면 표를 만들기 전에 해당 조건부터 다시 확인하세요.

```bash
(
  set -e
  for policy in constant fixed uniform adaptive; do
    for seed in 0 1 2; do
      if [ "$policy" = adaptive ] && [ "$seed" = 0 ]; then continue; fi
      python fig5b/drive.py "$policy" 300 "$seed"
    done
  done
  for policy in fixed adaptive; do
    for seed in 0 1 2; do
      python fig5b/drive.py "$policy" 310 "$seed"
    done
  done
)
ls "$D"/outputs/*.json | wc -l
```

위 개수가 **20**이면 아래를 실행합니다. 각 주행의 항적·추정 위치·흘수·관측 시각은 `outputs/*.npz`, 경로 선택과 종료 지표는 같은 이름의 JSON에 있습니다.

```bash
python fig5b/analyze.py
python fig5b/prefix_stats.py
python fig5b/export.py
python fig5b/maps.py
python fig5b/section.py
python fig5b/chart.py
python fig5b/verify.py "$D"
```

`runs/recalculate`에 4절과 같은 이름의 결과물이 생깁니다. 모의 오차나 정합 조건이 바뀌면 다음 측선이 달라질 수 있습니다. 비교표가 다르면 `verify.py`가 표시한 행과 열, 해당 주행의 `commands`를 차례로 확인하세요.

## 6. 발표 결론과 비교하기

아래 시간은 목표 면적의 **95%에 처음 도달할 때**까지입니다. 신규 경로 수치는 세 번의 평균이고 기록 재생은 한 번입니다. 관측률은 실제 모의 광선이 도달한 면적, 흘수 오차는 추정 지도를 만들 수 있는 위치에서 계산합니다. 새 경로는 이후에도 측량하며 투입구로 돌아옵니다.

| 경로와 파일 이름 | 95%까지 | 그때의 흘수 RMSE | 종료 시 미관측률 |
|---|---:|---:|---:|
| 기록 경로 등속 재생 `constant` | 264.50분 | 17.74 cm | 2.29% |
| 간격 23 m, 수심 20 m `constant-300` | 290.94분 | 25.35 cm | 1.61% |
| 간격 23 m, 수심 조절 `fixed-300` | 287.09분 | 24.72 cm | 1.46% |
| 간격 34.5 m, 수심 조절 `uniform-300` | 202.82분 | 22.97 cm | 1.87% |
| 간격과 수심 조절 `adaptive-300` | 195.36분 | 24.22 cm | 2.05% |

**시간 차이의 대부분은 측선을 25개에서 17개로 줄인 데서 나왔습니다.** 같은 17개 조건에서는 적응형이 균등 간격보다 7.46분 먼저 95%를 관측했습니다. 대신 흘수 오차는 1.25 cm 증가했고 복귀 시 미관측률은 0.18%p 높았습니다. 30 cm는 이 실험의 잠정 비교 기준입니다. 한 날짜의 공개 지도를 환경과 평가에 함께 썼으므로 실제 해빙에서의 절대 정확도와 운항 시간 절감은 현장 검증이 더 필요합니다.

## 막히는 지점과 추가 실험

| 증상 | 확인 방법 |
|---|---|
| `No such container` | 호스트에서 `docker ps`로 `ice-demo`를 확인합니다. 터미널 1에서 `exit`하면 컨테이너가 닫힙니다. |
| 터미널 1이 멈춘 것 같음 | 3번 창에서 서비스가 보이는지와 `sim.log`를 확인합니다. 시작 전에는 정지 상태가 정상입니다. |
| `Pilot ready` 뒤에 한동안 출력이 없음 | 첫 측선 끝까지 기다립니다. 두 창의 `pwd`가 같고 `echo "$ICE_PILOT_SOCKET"`이 모두 `/tmp/ice-pilot.sock`이어야 합니다. |
| `FileExistsError` | 이전 결과를 보존하고 세 터미널의 출력 경로를 새 이름으로 맞춥니다. 중단한 장면을 그대로 다시 실행하면 경로 파일이 섞일 수 있습니다. |
| `KeyError: H` 또는 `No module named field_replay` | 4절 또는 5.2의 `export` 줄을 저장소 최상위에서 다시 실행합니다. |
| 한국어 글꼴을 찾지 못함 | 1절의 글꼴 설치 후 `export MPLCONFIGDIR="$PWD/runs/new-font-cache"`로 새 캐시를 사용합니다. |
| 원자료의 SHA-256 불일치 | 기존 자료를 덮어쓰지 말고 2절의 검증된 입력으로 재현합니다. 새 원자료의 버전과 출처는 따로 확인합니다. |

[연구노트](RESEARCH_NOTES.md) · [초록과 체크리스트](ABSTRACT_PLAN.md) · [기존 시험과 자동 실행 예제](EXPERIMENTS.md) · [체크포인트 8의 중앙 구역 그림](results/checkpoint8.png) · [이전 시험 수치와 그림 ZIP](https://github.com/woensug-choi/posim-sea-ice-sonar/releases/download/fig5b-v3/checkpoints.zip)

수치 자료는 원저자와 DOI를 표시한 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 가공 자료입니다. 각 ZIP의 `CREDITS.md`와 [발표 참고문헌](presentation/MOSAiC-References.md)에 원자료 및 변경 사항을 기록했습니다.
