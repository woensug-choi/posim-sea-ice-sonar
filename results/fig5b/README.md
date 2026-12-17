# 발표 3판의 계산 결과

[발표를 처음부터 재현하는 방법](../../README.md) · [발표 PDF](../../presentation/MOSAiC-Fig5b-Film-v3.pdf) · [최종 비교표](MOSAiC-Fig5b-Comparison.csv) · [입력과 지도 배열](https://github.com/woensug-choi/posim-sea-ice-sonar/releases/tag/fig5b-v3)

## 현장 경로를 따라가면 어떤 지도가 나오는가

| 공개 수치 지도와 현장 항적 | 가상 소나로 복원한 흘수 | 복원 흘수 − 공개 흘수 |
|---|---|---|
| ![기준 지도와 기록 경로](figures/record-track.png) | ![기록 경로의 복원 지도](figures/record-remap.png) | ![기록 경로의 흘수 오차](figures/record-res.png) |

2020년 5월 5일에 측량된 지도 중 유효 면적 271,585.29 m²를 평가했습니다. 상향 소나가 같은 위치에서 유효한 관측을 두 번 이상 확보한 면적은 266,521.89 m²(98.14%)입니다. 이곳에서 흘수 차이의 RMSE는 17.77 cm였습니다. 공개 지도로 환경을 구성하고 그 지도와 대조한 결과입니다. 이것만으로 현장 흘수 오차, 항법 정확도 또는 실물의 운동 특성을 입증할 수는 없습니다.

[미복원 원인](diagnosis.json)은 한 번만 관측된 1,209.91 m², 광선 도달 기록이 없는 2,715.50 m², 격자에는 닿았지만 주변에 유효한 지형이 부족한 1,137.98 m²로 나뉩니다. 합계는 5,063.40 m²입니다. [주황색 부분](figures/record-gap.png)을 [이웃값으로 채운 그림](figures/record-filled.png)은 참고용입니다. 추정해서 채운 영역은 관측률에 더하지 않았습니다.

이전 [세 핑 동시 유효 조건의 표](MOSAiC-Fig5b-Results.csv)에서는 묶음 안의 광선 하나가 경계에서 벗어나면 나머지도 제외했습니다. 발표 3판에서는 각각의 송신 위치에서 유효한 점을 골라, 같은 방향과 같은 격자에 들어온 점을 묶음당 한 번만 셉니다. 유효한 반사점을 되살린 면적은 2,049.36 m²입니다. [연구노트](../../RESEARCH_NOTES.md) 속 97.38%는 변경 전 수치입니다.

## 지형에 맞춰 바꾼 항로

| 23 m 간격과 수심 20 m 고정 | 간격과 수심을 함께 조절 |
|---|---|
| ![고정형 경로](figures/constant-300-0-route.png) | ![적응형 경로](figures/adaptive-300-0-route.png) |
| ![고정형 관측 폭](figures/constant-300-0-section.png) | ![적응형 관측 폭](figures/adaptive-300-0-section.png) |

두 단면은 첫 번째 반복의 X = 100 m 부근입니다. 청록색과 주황색은 두 번째와 세 번째 측선에서 쏜 광선입니다. 적응형의 두 측선은 40 m 떨어졌지만 실제로 본 구간은 [28.70 m 겹쳤습니다](section.json). 다른 위치에서는 겹침 폭이 다릅니다.

| 주행 결과를 확인할 때 | 읽을 파일 |
|---|---|
| 20개 사례 각각의 거리·시간·누락·오차 | [runs.csv](runs.csv)와 [개별 경로 결정](outputs/) |
| 현장 시각, 유효 구간과 등속 연결 시간 | [clock_audit.json](clock_audit.json) |
| 3회 평균과 보정 전후 위치 오차 | [summary.json](summary.json) |
| 도달 시점별 지도 오차와 반복별 기준 통과 | [quality.csv](quality.csv)와 [quality.json](quality.json) |
| 첫 적응형의 측선 위치, 폭, 정합 수, 간격 | [adaptive-300-0.json](outputs/adaptive-300-0.json)의 `commands` |
| 300 m와 310 m의 미관측 위치 | [300 m](figures/adaptive-300-0-gap.png)와 [310 m](figures/adaptive-310-0-gap.png) |

`q-*.json`은 특정 면적에 처음 도달했을 때 본 자료만 쓴 결과입니다. 310 m는 반경을 바꾼 보조 실험이어서 해당 시점의 오차를 채점하지 않았습니다. 표의 빈칸은 측정하지 않은 값입니다. `gap_m2`는 실제 모의 위치로 계산한 미관측 면적, `empty_m2`는 추정한 위치로 그린 지도에 값이 없는 면적입니다. `t95`는 95%까지의 초, `end_s`는 새 경로에서 복귀까지의 초입니다. 기록 경로의 끝은 실제 투입구 복귀를 뜻하지 않습니다.

[검증용 SHA-256](archives.sha256)에는 네 ZIP의 해시가 있습니다. 발표 결과에는 `fig5b-input.zip`과 `fig5b-maps.zip`을 사용하세요. `checkpoints.zip`은 앞서 진행한 중앙 구역과 진단 실험의 수치와 그림을 담습니다. [해빙 모델](../../ICE_MESH.md)은 `fig5b-ice.zip`에 있습니다. 각 압축 파일의 CREDITS.md에 [원자료와 출처](../../presentation/MOSAiC-References.md)를 표기했습니다.
