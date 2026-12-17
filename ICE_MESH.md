# MOSAiC 원자료로 해빙 밑면 3D 모델 만들기

[설치와 실험 안내로 돌아가기](README.md) · [완성한 OBJ와 SDF 내려받기](https://github.com/woensug-choi/posim-sea-ice-sonar/releases/download/fig5b-v3/fig5b-ice.zip) · [생성 코드](ice_mesh.py)

처음에는 얼음 아래에서 올려다보는 **밑면**만 만듭니다. MOSAiC가 공개한 흘수는 수면에서 얼음의 아래쪽 경계까지 잰 깊이입니다. 얼음 윗면 높이는 이 파일에 없으므로 전체 두께나 부피를 결정할 수 없습니다. 결과물은 수많은 작은 삼각형으로 이은 열린 표면입니다. 닫힌 STEP 솔리드, 부력·충돌용 체적, 얼음 강도 모형은 포함하지 않습니다.

## 어떤 파일을 열어야 하나요?

| 목적 | ZIP 안의 파일 | 빈 영역을 다루는 방식 |
|---|---|---|
| 측량한 모습만 CAD나 3D 뷰어에서 보기 | `cad/ice-measured.obj` 1개 | 꼭짓점 세 개 모두 관측된 삼각형만 남겨 공백을 보존 |
| POSIM이 가상 소나로 보는 연속 표면 확인 | `tiles/model.sdf`와 같은 폴더의 `ice_*.obj` 156개 | 주변에서 가장 가까운 유효값으로 측량하지 않은 영역까지 임시 연장 |

OBJ를 가져올 때 **길이 단위는 m, 위쪽은 +Z, 배율은 1**로 설정합니다. 기본 단위가 mm인 CAD에서 m 단위 지정을 지원하지 않으면 가져오기 배율을 1,000으로 지정합니다. 아래에서 위를 바라보는 방향으로 회전하세요. 삼각형의 앞면은 물속의 로봇을 향합니다. 형상의 전체 폭은 약 647 m입니다. 투입구 좌표 `(0, 0)` 부근의 높이는 −2.02 m입니다.

## 1. 논문에 사용한 수치 자료 내려받기

[기본 설치 1절](README.md)을 마친 뒤 호스트 터미널에서 실행하세요. 이 단계에는 POSIM이나 Docker가 필요하지 않습니다. 아래 명령은 한 번만 실행합니다. 이미 5.1절에서 준비했다면 2단계로 이동하세요.

```bash
cd ~/posim-sea-ice-sonar
source .venv/bin/activate
python fetch.py runs/data
```

[fetch.py](fetch.py)의 `export()`가 [Anhaus 외의 MOSAiC 흘수 자료 v2.0](https://doi.org/10.1594/PANGAEA.971872)에서 1월과 5월 수치표를 받고 SHA-256을 확인합니다. 그림 5(b)에 대응하는 파일은 `PS122_3_39_20_20200505_ROV_MULTIBEAM_v1_new.tab`입니다. 첫 행 다음부터 X 좌표, Y 좌표와 흘수를 읽습니다. 같은 X와 Y를 모아 정렬하고, 각 위치의 흘수를 2차원 배열에 넣어 `runs/data/20200505.npz`를 만듭니다. 논문 그림의 색상에서 높이를 역산하는 과정은 없습니다.

원자료 사이트를 이용하기 어렵다면 [기본 안내 2절](README.md)에서 받은 `runs/input/20200505.npz`로 충분합니다. 이후 명령의 `runs/data`를 모두 `runs/input`으로 바꿔 실행하세요.

```bash
python - <<'PY'
import numpy as np
data = np.load("runs/data/20200505.npz")
x, y, d = data["x"], data["y"], data["draft"]
print("행과 열", d.shape)
print("원자료에 값이 있는 위치", np.isfinite(d).sum())
print("0~18 m인 위치", ((0 <= d) & (d <= 18)).sum())
print("중앙 흘수", d[abs(y).argmin(), abs(x).argmin()], "m")
PY
```

| 검사 | 2020년 5월 5일 |
|---|---:|
| 배열 크기, Y행 × X열 | 1,149 × 1,297 |
| 원자료에 값이 있는 위치 | 1,083,292 |
| 0~18 m 조건을 통과한 위치 | 1,083,038 |
| 자료가 없는 위치 / 음수인 위치 | 406,961 / 254 |
| X 범위 | −320.46~326.46 m |
| Y 범위 | −313.95~262.83 m |

## 2. 얼음만 꺼내서 파일로 만들기

기존에는 [scene.py](scene.py)가 로봇과 얼음을 함께 만들었습니다. 이번에 추가한 [ice_mesh.py](ice_mesh.py)는 그 함수를 호출해 로봇 없이 얼음만 저장하고, 관측한 부분만 내보내는 선택지도 제공합니다. 두 명령은 각각 새 폴더를 만듭니다.

```bash
python ice_mesh.py runs/data 20200505 runs/tiles
python ice_mesh.py runs/data 20200505 runs/cad --measured-only
ls runs/tiles/ice_*.obj | wc -l
head -3 runs/cad/ice-measured.obj
```

첫 명령은 `model.sdf  156 tiles  2975616 triangles`, 두 번째 명령은 `ice-measured.obj  2115204 triangles`를 출력합니다. 단일 OBJ의 `v`는 점 하나의 XYZ 좌표, `f`는 그중 어떤 세 점을 이어 면을 만들지 나타내는 번호입니다. 독립적으로 생성한 `model.sdf`는 정적 얼음 모델입니다. 로봇과 바다, 소나까지 넣어 운항하려면 [README 3절](README.md)의 장면 생성 명령으로 `world.sdf`를 만듭니다.

## 3. 흘수에서 삼각형으로 바꾸는 원리

1. **수면을 0 m로 둡니다.** 흘수가 양수인 곳은 수면 아래에 있으므로 점 `(x, y, 흘수)`를 `(x, y, −흘수)`로 바꿉니다. 흘수 4 m인 능선은 흘수 2 m인 평탄부보다 로봇에 2 m 더 가깝습니다.
2. **관측 여부를 보관합니다.** 원표의 음수를 제외하고, 수심 20 m에서 2 m를 남기기 위해 흘수 18 m를 상한으로 정했습니다. 이 날짜에는 상한을 넘은 값이 없습니다. [scene.grid](scene.py)는 모의 장면에만 격자상 가장 가까운 유효 흘수를 복사합니다. 이 처리는 해빙이 실제로 끝나는 위치를 찾는 방법이 아닙니다.
3. **이웃한 네 점을 연결합니다.** 왼쪽 아래를 A, 왼쪽 위를 B, 오른쪽 아래를 C, 오른쪽 위를 D라고 하면 B와 C 사이에 대각선을 긋습니다. A-B-C와 B-D-C 순서로 묶으면 두 면이 모두 아래를 향합니다. 원래의 X·Y 좌표 간격을 그대로 쓰며, OBJ에는 m 단위로 소수 셋째 자리까지 씁니다.
4. **타일로 나눕니다.** [scene.mesh](scene.py)는 가로·세로 최대 100개 구간씩 나누고 경계점은 공유합니다. 가로 구간 1,296개 × 세로 구간 1,148개 × 삼각형 2개로 총 2,975,616개입니다. 삼각형이 촘촘해 보여도 원 관측보다 해상도가 높아지는 것은 아닙니다.

### 투입구에서 실제 점 네 개를 따라가 보기

아래는 투입구와 그 옆의 관측점 세 개를 위에서 본 모습입니다. 숫자는 OBJ에 기록한 높이 Z입니다. A에서 흘수 2.02 m를 측정했으므로 Z는 −2.02 m가 됩니다. B와 C를 연결한 대각선을 기준으로 삼각형 두 개가 생깁니다.

```text
 Y (m)
 0.56   B (−1.91) ─────────── D (−1.90)
        │  ╲                  │
        │       ╲             │
        │            ╲        │
        │                 ╲   │
 0.00   A (−2.02) ─────────── C (−1.95)
        0.00                 0.56       X (m)
```

실측용 OBJ에서 A, B, C, D의 정점 번호는 각각 580328, 581540, 580329, 581541입니다. 다음 명령으로 파일의 해당 줄만 꺼낼 수 있습니다. `v` 뒤의 세 수는 좌표이고 `f` 뒤의 세 수는 정점 번호입니다. 두 면이 B와 C를 공유하는지 확인하세요.

```bash
sed -n '580328p;580329p;581540p;581541p;1654457p;2712347p' runs/cad/ice-measured.obj
```

```text
v 0.000 0.000 -2.020
v 0.560 0.000 -1.950
v 0.000 0.560 -1.910
v 0.560 0.560 -1.900
f 580328 581540 580329
f 581540 581541 580329
```

## 4. 직사각형 모양과 실제 관측 면적 구별하기

![왼쪽은 관측한 흘수, 오른쪽은 가장 가까운 흘수를 복사해 공백을 연장한 결과](results/fig5b/ice-grid.png)

왼쪽과 오른쪽은 같은 위치를 같은 축척으로 그린 그림입니다. 색은 흘수(m)이고 흰색은 관측값이 없는 위치입니다. 오른쪽 가장자리에서 길게 늘어진 색 띠는 공백을 채울 때 만들어진 형상입니다. 이 부분에서 실제로 얼음이 어디까지 이어졌는지는 알 수 없습니다.

<details>
<summary>두 지도를 직접 그리는 방법</summary>

아래 명령은 1단계에서 만든 원자료 배열을 읽어 OBJ를 만들기 직전의 흘수를 비교합니다. 준비된 입력을 내려받았다면 `runs/data`를 `runs/input`으로 바꾸세요.

```bash
python - <<'PY'
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from scene import grid, source

folder = Path("runs/data")
x, y, draft = source(folder, "20200505")
measured = np.where((draft >= 0) & (draft <= 18), draft, np.nan)
_, _, extended = grid(folder, "20200505")
fig, axes = plt.subplots(1, 2, figsize=(11, 5.7), layout="constrained")
for ax, values, title in zip(axes, [measured, extended], ["MOSAiC", "POSIM"]):
    m = ax.pcolormesh(x, y, values, shading="nearest", cmap="viridis_r", vmin=0, vmax=5)
    ax.set(aspect="equal", title=title, xlabel="X (m)", ylabel="Y (m)")
fig.colorbar(m, ax=axes, orientation="horizontal", shrink=0.6, aspect=45,
             label="Ice draft (m)", extend="max")
fig.savefig("runs/ice-grid.png", dpi=160)
PY
```

</details>

시뮬레이터의 연장 표면은 직사각형입니다. 실제로 측량한 영역을 보려면 단일 OBJ를 열어야 합니다. [제어 실습](README.md)의 중앙 120 m 구역은 소나가 옆으로 더 멀리 볼 수 있어서 `|x| < 131 m`, `|y| < 131 m`까지의 형상을 사용합니다. 따라서 이 실습의 `world.sdf`에는 36개 타일이 들어갑니다. 전체 구역의 156개와 다른 이유입니다.

발표 계산은 [fig5b/grid.py](fig5b/grid.py)의 `scene()`과 [sonar.mesh](sonar.py)가 같은 삼각형을 메모리에 만들어 첫 반사 거리를 구합니다. 직접 관측 면적을 계산할 때 [measured_surface](reconstruct.py)가 삼각형의 세 꼭짓점 모두 원자료에서 유효한지 확인합니다. 임시 연장 표면에 닿은 값은 직접 관측으로 인정하지 않습니다. 단, 이 표면도 뒤쪽을 가릴 수 있어 공백 부근의 관측 가능성에는 영향을 줍니다. [연구노트](RESEARCH_NOTES.md)의 가림 진단에서 이 영향을 따로 다뤘습니다.

원자료는 Anhaus 외(2024), [PANGAEA.971872](https://doi.org/10.1594/PANGAEA.971872), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)입니다. 위 절차로 좌표 변환, 유효값 선택과 삼각형 생성을 수행했습니다.
