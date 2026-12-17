"""Check published and recomputed table values, including every decimal shown."""
import csv
import sys
from math import isclose
from pathlib import Path

name = "MOSAiC-Fig5b-Comparison.csv"
reference = Path(__file__).resolve().parents[1] / "results" / "fig5b"


def table(folder):
    with (folder / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.reader(stream))


def verify(folder):
    expected = table(reference)
    actual = table(folder)
    if len(expected) != len(actual) or expected[0] != actual[0]:
        raise SystemExit("결과표의 행 수 또는 열 제목이 기준과 다릅니다.")
    diff = []
    for row, ref in zip(actual[1:], expected[1:]):
        if len(row) != len(ref) or row[0] != ref[0]:
            raise SystemExit(f"경로 이름 또는 열 수 확인 필요  {row}")
        for title, value, target in zip(expected[0][1:], row[1:], ref[1:]):
            if value == target or (value and target and
                                   isclose(float(value), float(target), rel_tol=0, abs_tol=0)):
                continue
            diff.append(f"{ref[0]} / {title}  기준 {target}, 계산 {value}")
    if diff:
        raise SystemExit("\n".join(diff))
    print(f"발표 비교표 {len(actual)-1}행 일치 (표에 표시한 자릿수 기준)")
    for file in sorted((reference / "figures").glob("*.png")):
        path = folder / file.name
        if not path.is_file() or not path.stat().st_size:
            raise SystemExit(f"생성되지 않은 그림  {path}")
    print("지도, 단면도, 시간 비교 그래프 파일 확인 완료")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
