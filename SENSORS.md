# 발표 10판 7쪽을 직접 실행하기

이 실습에서는 2020년 5월 5일 MOSAiC 흘수 지도로 만든 얼음 아래를 BlueROV2 Heavy가 직선으로 움직입니다. POSIM에서 같은 주행을 두 카메라와 상향 멀티빔 소나로 촬영하고, 기체가 추정한 경로와 소나 관측점을 붙여 12초짜리 동영상을 만듭니다. 완성본과 비교하려면 [발표에 사용한 MP4](https://github.com/woensug-choi/posim-sea-ice-sonar/releases/download/film-v10/MOSAiC-v10-07-Sonar.mp4)를 여세요.

| 화면 | 어디서 오는가 | 무엇을 보면 되는가 |
|---|---|---|
| 왼쪽 | 로봇과 함께 이동하는 외부 가상 카메라 `/ice/observer` | 얼음 밑면에 대한 기체의 위치와 자세 |
| 오른쪽 위 | POSIM 멀티빔 소나의 ROS 2 영상 `/model/bluerov2_heavy_multibeam_sonar/multibeam_sonar/sonar_image` | 한 화면 안에서 반사 신호의 상대적 세기와 모양 |
| 오른쪽 아래 왼편 | 진행 방향에서 위로 25° 기울인 기체 카메라 `/ice/onboard` | 기체 앞쪽의 얼음 |
| 오른쪽 아래 오른편 | [제어기](guide.cc)가 `nav.txt`에 남긴 시각과 추정 위치 | 해빙에 고정한 X·Y 좌표, 화면에 보이는 구간의 이동과 수심 |

소나 위의 **중앙 빔 거리**는 가운데 두 빔의 중앙 광선에서 얻은 유효 거리의 평균입니다. 소나 영상과 거리 기록(`cloud.bin`)은 같은 시각의 핑끼리만 연결합니다. 수면에서 잰 흘수와 구분하세요. 오른쪽 아래의 노란 점은 추정 위치, 밝은 선은 이동 경로입니다. 파란 점은 같은 시점까지 소나가 관측한 위치입니다. [기록 플러그인](cloud.cc)이 빔마다 기록한 세 광선 중 중앙 광선의 거리와 그때까지 추정한 기체 자세·위치로 계산합니다. 화면 위가 진행 방향(+X), 왼쪽이 +Y입니다. 파란 점이 드문 곳은 화면 표시나 빔 간격의 영향도 받으므로 여기서 누락 면적을 판정하지 않습니다.

카메라 두 대의 영상은 Gazebo가 렌더링하고, 소나 플러그인은 반사 신호를 계산합니다. 둘 다 가상 센서 출력입니다. 호스트에서 화면 배치, 시각, 좌표와 경로 표시를 추가합니다. 시뮬레이터 자체는 그래픽 창 없이 실행됩니다. 카메라와 소나의 RGB 프레임은 `runs/sensors/frames` 아래 각 폴더에 PPM 형식으로 저장됩니다. 파일 이름은 시뮬레이션 시각을 나노초 단위로 나타냅니다. **센서 출력 파일을 먼저 저장하고 마지막 단계에서 발표와 같은 화면으로 합칩니다.**

## 준비하기

[README 1절과 2절](README.md#1-설치하고-작업-폴더-열기)을 따라 Git, Python 3.13, Docker를 설치하고 저장소와 `runs/input/20200505.npz`를 준비하세요. 이 실습은 `main` 또는 `film-v10` 태그를 사용합니다. 아래 명령은 macOS나 Linux의 Bash, Windows의 WSL2 Ubuntu에서 실행합니다. Linux와 WSL에서는 한글 글꼴을 `sudo apt install -y fonts-noto-cjk`로 설치하세요. 같은 컴퓨터에서 터미널 4개를 열어 둡니다.

## 터미널 1에서 시뮬레이터 준비하기

호스트에서 다음을 실행합니다. 최초 한 번 약 6 GB의 이미지를 내려받습니다. POSIM 1.2.0과 ROS 2는 이 Linux 이미지 안에 빌드되어 있습니다. 촬영 원본과 영상을 저장할 공간도 약 2 GB 남겨 두세요. 아래 명령으로 만든 컨테이너는 외부 네트워크에 연결되지 않습니다.

```bash
cd ~/posim-sea-ice-sonar
source .venv/bin/activate
python -m pip install -r fig5b/video/film.lock
python -m pip check
test -s runs/input/20200505.npz && echo "입력 준비 완료"
image=ioeslab/posim@sha256:43e5d459a8d20677c8547d6a9d46b3e8dcf034308da206681552b65a0da29d30
docker pull --platform linux/amd64 "$image"
docker run --rm -it --name ice-sensors --platform linux/amd64 --network none \
  --shm-size=512m --cpus 4 -e ROS_DOMAIN_ID=37 -e GZ_PARTITION=ice_v10 \
  -e OPENBLAS_NUM_THREADS=1 -e OMP_NUM_THREADS=1 -v "$PWD:/work" -w /work "$image" bash
```

이제 같은 터미널에서 컨테이너 안의 명령을 실행합니다. `source` 뒤에 기체 모델의 검사 결과가 `OK`여야 합니다. 저장소에서 제공하는 추진기 제어기와 기록 플러그인만 추가로 빌드합니다.

```bash
source ./posim_env.bash
ros2 pkg prefix ros_gz_bridge
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j2
python3 scene.py "$sdf" 20200505 runs/sensors --data runs/input --sensors
cd runs/sensors
gz sim -s --headless-rendering -v 3 "$PWD/world.sdf"
```

여기서는 시뮬레이션 시간이 멈춘 채 기다립니다. 출발 전에 카메라와 기록기를 먼저 연결하려고 합니다. 터미널 1을 계속 열어 두세요.

## 터미널 2에서 두 카메라를 ROS 2로 연결하기

호스트의 새 터미널에서 아래 명령을 실행합니다. `docker exec`는 터미널 1에서 만든 컨테이너에 들어갑니다. 소나는 POSIM이 ROS 2로 직접 내보냅니다.

```bash
docker exec -it ice-sensors bash
source ./posim_env.bash
ros2 run ros_gz_bridge parameter_bridge \
  '/ice/onboard@sensor_msgs/msg/Image[gz.msgs.Image' \
  '/ice/observer@sensor_msgs/msg/Image[gz.msgs.Image'
```

두 토픽 각각에 대해 `Creating GZ->ROS Bridge`가 나오면 이 터미널도 열어 둡니다.

## 터미널 3에서 세 영상을 기록하기

```bash
docker exec -it ice-sensors bash
source ./posim_env.bash
python3 -u sensor_record.py runs/sensors/frames --until 40
```

`READY`는 기록할 준비가 되었다는 뜻입니다. 아직 출발 전이므로 파일이 생기지 않아도 정상입니다.

## 터미널 4에서 출발시키기

```bash
docker exec -it ice-sensors bash
source ./posim_env.bash
gz service -l | grep /world/ice/control
for topic in /ice/observer /ice/onboard /model/bluerov2_heavy_multibeam_sonar/multibeam_sonar/sonar_image; do
  ros2 topic info "$topic"
done
```

`/world/ice/control`이 보이고 세 영상 모두 `Publisher count: 1`과 `Subscription count: 1`이 나오면 아래 명령을 같은 터미널에서 실행하세요. 숫자가 0이면 잠시 기다린 뒤 앞의 확인 명령을 다시 실행합니다.

```bash
gz service -s /world/ice/control --reqtype gz.msgs.WorldControl \
  --reptype gz.msgs.Boolean --timeout 5000 --req 'pause: false'
```

`data: true`가 출발 응답입니다. 미리 지정한 두 지점 사이를 `Guide`가 추진기로 주행합니다. 이 짧은 실습에서는 3절의 측선 선택 프로그램을 따로 켜지 않습니다. 실제 계산 속도는 CPU와 Docker 설정에 따라 달라집니다.

기록기는 큰 영상의 전송 중 누락을 줄이기 위해 ROS 2의 재전송 기능(`RELIABLE`)을 사용합니다. 터미널 3에서 세 영상이 각각 시뮬레이션 40초에 도달하면 `COMPLETE`와 프레임 수가 출력됩니다. **터미널 1에서 주행이 끝나 명령을 입력할 수 있을 때까지 기다리세요.** 터미널 4에서 아래 명령으로 종료 기록과 영상을 확인합니다.

```bash
cat runs/sensors/complete.txt
for d in observer onboard sonar; do echo "$d"; ls runs/sensors/frames/"$d"/*.ppm | wc -l; done
exit
```

터미널 2에서 Ctrl+C로 브리지를 종료하고 `exit`를 입력합니다. 터미널 3에서도 `exit`를 입력합니다. 마지막으로 터미널 1에 `exit`를 입력하면 임시 컨테이너가 지워집니다. 기록은 호스트의 `runs/sensors`에 남습니다.

## 호스트에서 영상 만들기

터미널 4의 호스트에서 아래를 실행합니다.

```bash
cd ~/posim-sea-ice-sonar
source .venv/bin/activate
python sensor_movie.py runs/sensors --start 4 --seconds 36 \
  --preview runs/sensors/preview.png --output runs/sensors/MOSAiC-v10-07-Sonar.mp4
```

`preview.png`에서 가운데 시점의 세 영상과 좌표를 확인합니다. MP4는 출발 직후 4초를 제외한 36초를 3배속으로 보여 줍니다. 0.125초마다 그 시각 또는 그 직전의 가장 최근 프레임을 골라 초당 24장으로 저장합니다. 소나 화면은 신호가 있는 구간을 고정 범위로 잘라 비율을 유지하며 확대합니다. 프레임 수와 영상의 잡음은 실행마다 달라질 수 있습니다.

### 실험 조건과 해석

[장면 설정](scene.py)의 `--sensors`가 5월 해빙 지도 중 능선 주변을 잘라 3차원 표면으로 만듭니다. 목표 압력 수심은 20 m(기체 중심은 20.19 m), X 좌표는 162.8 m에서 194 m, Y 좌표는 0 m입니다. 목표 속도 0.72 m/s는 시뮬레이션 설정입니다. 상향 소나는 수평 120°, 수직 3°, 480빔, 빔당 광선 3개, 최대 거리 70 m, 240 kHz, `raySkips=1`입니다.

경로는 모의 속도와 자세로 계산한 수평 이동량을 시작 위치에 누적한 값입니다. 표시 수심은 모의 기체 중심 깊이에서 압력 기준점 높이 0.19 m를 뺀 값입니다. 이 짧은 시연에는 수중 음향 기준점(LBL) 보정, 해류, 테더를 적용하지 않습니다. 전체 구역의 탐사 성능은 별도 실험에서 평가합니다.

### 실행이 멈추면

- `runs/sensors`가 이미 있으면 이전 결과를 보관하고 명령의 모든 `runs/sensors`를 `runs/sensors2` 등 새 이름으로 바꾸세요.
- 세 영상 중 하나가 없으면 터미널 2의 토픽 이름과 터미널 3의 `READY`를 확인하세요. 네 터미널 모두 같은 컨테이너에서 `source ./posim_env.bash`를 먼저 실행해야 합니다.
- `gap over 0.35 s`는 한 화면의 기록이 너무 오래 비었다는 뜻입니다. 해당 구간을 가상 이미지로 채우지 않습니다. CPU 부하를 줄인 뒤 새 폴더에서 다시 실행하세요.
