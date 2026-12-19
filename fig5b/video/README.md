# 3판의 7쪽과 17쪽 영상 만들기

**최신 발표 10판**의 7쪽은 [POSIM 카메라와 소나를 직접 녹화하는 실습](../../SENSORS.md)을 따라 하세요. 아래는 3판 영상 제작 기록입니다.

7쪽에서는 로봇과 같은 시각의 소나 관측점을 함께 보여 주고, 17쪽에서는 로봇이 투입구로 돌아오는 모습을 보여 줍니다. 전체 지도에서 계산한 첫 적응형의 항적을 따라 POSIM의 기체와 해빙 밑면을 별도로 렌더링합니다. 소나 그림은 가상 광선의 첫 반사점을 나타냅니다. 현장 카메라나 소나 강도 영상으로 해석하면 안 됩니다.

아래는 발표 영상을 제작한 macOS와 Python 3.13 기준입니다. [기본 안내](../../README.md)의 1~4절을 먼저 완료하세요. 컴파일러는 `clang++ --version`으로 확인합니다. 설치가 필요하면 `xcode-select --install`로 Apple 명령줄 개발 도구를 설치합니다. 두 장면의 임시 RGB 파일은 합계 약 1.17 GB입니다.

## 1. POSIM 모델 준비

3절의 적응형 장면인 `runs/demo/adaptive/world.sdf`를 사용합니다. 아래 명령은 POSIM 이미지의 모델 파일 네 개만 읽어 옵니다. 영상 출력은 4절의 `runs/redraw`에 기록합니다.

```bash
cd ~/posim-sea-ice-sonar
source .venv/bin/activate
python -m pip install -r fig5b/video/film.lock
export D="$PWD/runs/redraw" H="$PWD/runs/input/2020-05-05.npz"
export R="$D/work" M="$PWD/runs/models" WORLD="$PWD/runs/demo/adaptive/world.sdf"
export PYTHONPATH="$PWD:$PWD/fig5b" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p "$M" "$R"
image=ioeslab/posim@sha256:43e5d459a8d20677c8547d6a9d46b3e8dcf034308da206681552b65a0da29d30
docker run --rm --platform linux/amd64 --network none --entrypoint tar "$image" \
  -C /opt/posim_ws/src/posim/models -cf - \
  posim_robot_models/meshes/bluerov2_heavy/bluerov2_heavy.dae \
  posim_robot_models/meshes/t200/ccw_prop.dae posim_robot_models/meshes/t200/cw_prop.dae \
  posim_sensor_models/meshes/blueview_p900/p900.dae | tar -xf - -C "$M"
python fig5b/video/assets.py
```

`assets.py`가 기체 외형 198,566개 삼각형과 장면별 얼음 표면을 준비합니다. `clip.json`에는 각 영상의 시작 시각과 재생 속도가 저장됩니다. 모의시험에서 230초부터 3배속으로 12초, 복귀 직전 17초를 1.7배속으로 10초 보여 줍니다.

## 2. 물속 장면을 계산하고 소나를 붙이기

이전 단계와 같은 호스트 터미널에서 실행합니다. 아래 Embree 동적 라이브러리 경로는 macOS용입니다.

```bash
clang++ -std=c++17 -O3 -ffast-math fig5b/video/render.cc -o "$R/under"
lib="$PWD/.venv/lib/python3.13/site-packages/embreex/.dylibs/libembree4.4.dylib"
(
  set -e
  cd "$R"
  ./under "$lib" 0 960 768 -1 > cam0.rgb
  ./under "$lib" 1 960 768 -1 > cam1.rgb
)
python fig5b/video/movie.py
ls -lh "$D"/MOSAiC-*.mp4
```

`MOSAiC-Sonar.mp4`는 288프레임, `MOSAiC-Return.mp4`는 240프레임입니다. 둘 다 초당 24프레임입니다. `Sonar.png`와 `Return.png`는 대표 장면입니다. 영상 부호화와 그림 글꼴은 플랫폼에 따라 달라질 수 있습니다. PDF는 정지 화면을 담고, PPTX에는 동영상 두 편이 들어 있습니다.
