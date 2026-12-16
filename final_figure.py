"""Draw the integrated outer-first T90 comparison and the full Fig. 5b reference."""
import argparse
import json
from pathlib import Path

import matplotlib as mpl
import numpy as np
from matplotlib import font_manager, patheffects
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.image import imread

from pilot_score import DATE, from_hole
from plot import BLUE, CREDIT

INK, MUTED = "#102e44", "#415d70"
POLICIES = (("fixed", "고정 간격", "#124b8a"), ("adaptive", "적응 간격", "#bd430a"))


def page(title, description):
    fig = Figure(figsize=(15, 9))
    fig.text(.045, .927, title, size=23, weight="bold")
    fig.text(.045, .874, description, size=13, color=MUTED)
    fig.text(.955, .94, "MOSAiC    /    05 MAY 2020      +      POSIM    /    BlueROV2 Heavy",
             size=10, color=MUTED, ha="right")
    return fig


def integrated(data, folder):
    report = json.loads((folder / "pilot.json").read_text())
    coverage = json.loads((folder / "coverage.json").read_text())
    with np.load(data / f"{DATE}.npz") as grid:
        x, y = grid["x"], grid["y"]
    ix, iy = abs(x) <= 60, abs(y) <= 60
    fig = page("측선 간격에 따른 탐사 시간과 해빙 흘수 오차",
               "중앙 120 m × 120 m   /   투입구에서 외곽 측선으로 이동   /   공통 수심 제어와 해류 보상   /   각 지도를 90% 관측 시점까지 재구성")
    curve = fig.add_axes([.69, .397, .27, .382])
    curve.set(xlim=(0, report["budget_s"]), ylim=(0, 103), yticks=[0, 20, 40, 60, 80, 90, 100],
              xlabel="시뮬레이션 경과 시간 (초)")
    curve.set_title("실제 관측 면적 (%)", loc="left", pad=12, weight="bold", size=15)
    curve.grid(color="#dee6ec", lw=.7)
    curve.axhline(90, color=MUTED, ls="--", lw=1)
    curve.spines[["top", "right"]].set_visible(False)
    values = []
    for i, (policy, label, color) in enumerate(POLICIES):
        run = folder / policy
        if not from_hole(run) or not (run / "adjust-depth").exists() or (run / "center-first").exists():
            raise ValueError("Expected integrated outer-first survey")
        stats = report[policy]
        end = coverage[policy]["overall"]
        with np.load(run / "pilot.npz") as survey, np.load(run / "target.npz") as target:
            time, area = survey["t"], survey["fraction"]
            first = np.flatnonzero(area >= .90)[0]
            t90 = time[first]
            np.testing.assert_allclose(t90, stats["t90_s"])
            np.testing.assert_array_equal(target["t"], time[:first+1])
            np.testing.assert_allclose(end["gap_m2"], (1-area[-1])*report["eligible_m2"])
            draft = target["draft"][np.ix_(iy, ix)]
            path = target["corrected"]
        values.append([t90, stats["target"]["common"]["rmse_m"]*100, end["gap_m2"],
                       end["multi_lane_fraction"]*100])
        ax = fig.add_axes([.055 + i*.298, .385, .242, .406])
        ax.set_title(f"{label}    /    {t90:.2f}초", loc="left", size=15, weight="bold", pad=10,
                     color=color)
        ticks = [-60, -30, 0, 30, 60]
        ax.set(aspect="equal", xticks=ticks, yticks=ticks, xlim=(-62, 62), ylim=(-62, 62),
               facecolor="white", xlabel="X (m)")
        if not i:
            ax.set_ylabel("Y (m)")
        layer = ax.pcolormesh(x[ix], y[iy], draft, cmap=BLUE.with_extremes(bad="#bdc3c8"), vmin=0, vmax=4, rasterized=True)
        ax.plot(*path.T, color=color, lw=1.8,
                path_effects=[patheffects.withStroke(linewidth=3.4, foreground="white")])
        ax.plot(0, 0, "o", mec="#b31641", mew=2, mfc="white", ms=8)
        ax.plot(*path[-1], "s", color=color, mec="white", ms=7)
        curve.step(np.r_[0, time], np.r_[0, 100*area], where="post", lw=2.2,
                   ls=("-", "--")[i], color=color, label=label)
        curve.vlines(t90, 0, 90, color=color, lw=1, ls=":")
        curve.plot(t90, area[first]*100, "o", ms=8, color=color, mec="white", zorder=5)
    curve.legend(loc="lower right", frameon=False, fontsize=12)
    bar = fig.colorbar(layer, cax=fig.add_axes([.056, .295, .16, .013]), orientation="horizontal",
                       ticks=range(5), extend="max")
    bar.outline.set_visible(False)
    fig.text(.055, .318, "해빙 흘수 (m)", size=10)
    fig.text(.251, .291, "선은 SLAM 추정 경로     ○ 투입구     ■ 90% 도달 위치     회색은 추정값이 없는 곳",
             size=11, color=MUTED)
    fig.text(.69, .291, "두 점은 각 경로가 처음 90%에 도달한 시각", size=11, color=MUTED)

    table = fig.add_axes([.045, .074, .91, .17])
    table.set_axis_off()
    a, b = np.array(values)
    headers = ["측선 간격", "90% 도달 시간", "90% 시점 흘수 RMSE", "종료 시 미관측 면적", "종료 시 여러 측선이 본 비율"]
    rows = [headers]
    for (_, label, _), v in zip(POLICIES, values):
        rows.append([label, f"{v[0]:.2f}초", f"{v[1]:.3f} cm", f"{v[2]:.2f} m²", f"{v[3]:.2f}%"])
    dt, error, gap, overlap = b-a
    rows.append(["적응 − 고정", f"{dt:+.2f}초  ({100*dt/a[0]:+.2f}%)", f"{error:+.3f} cm",
                 f"{gap:+.2f} m²", f"{overlap:+.2f}%p"])
    grid = table.table(cellText=rows, cellLoc="center", colWidths=[.14, .21, .22, .20, .23],
                       bbox=[0, 0, 1, 1])
    grid.auto_set_font_size(False)
    for (i, j), cell in grid.get_celld().items():
        cell.set(linewidth=0, facecolor=[INK, "#f0f5f7", "#ffffff", "#e2eff0"][i])
        cell.set_text_props(size=12, weight="bold" if i in (0, 3) else "normal",
                            color="white" if i == 0 else INK)
    cells = report["fixed"]["target"]["common"]["n"]
    fig.text(.045, .031, f"흘수 오차는 두 지도의 공통 격자 {cells:,}칸 기준   ·   1일 자료, 시드 1개",
             size=10, color=MUTED)
    fig.text(.955, .031, CREDIT, ha="right", size=9, color=MUTED)
    return fig


def reference(folder):
    score = json.loads((folder / "score.json").read_text())
    if (score["date"] != DATE or score["source"] != "embree" or score["legs"] != 25
            or (folder / "from-hole.txt").read_text().strip() != DATE):
        raise ValueError("Expected Fig. 5b survey from the hole with Embree replay")
    fig = page("그림 5b 전체 구역의 위치와 흘수 복원",
               "실측 그림과 현장 항적   /   같은 축척에서 원본 위에 겹친 SLAM 지도와 경로   /   추정 흘수에서 실측 흘수를 뺀 오차와 경로")
    ax = fig.add_axes([.018, .17, .964, .66])
    ax.imshow(imread(folder / "comparison.png"))
    ax.set_axis_off()
    dr, slam = score["dr"], score["slam"]
    fig.text(.045, .113, f"추측항법 → SLAM     수평 위치 RMSE   {dr['xy_rmse_m']*100:.2f} → {slam['xy_rmse_m']*100:.2f} cm"
             f"         공통 격자 흘수 RMSE   {dr['common']['rmse_m']*100:.2f} → {slam['common']['rmse_m']*100:.2f} cm",
             weight="bold", size=16)
    fig.text(.045, .052, f"투입구 출발, 고정 측선 25개   ·   POSIM 물리 주행과 Embree 광선 재생   ·   공통 격자 {score['common']:,}칸   ·   원형 외곽은 ROV의 운용 범위를 반영한다.",
             color=MUTED, size=12)
    return fig


def plot(data, folder, full, output):
    output.mkdir(parents=True, exist_ok=True)
    korean = next(name for name in ("NanumGothic", "Apple SD Gothic Neo", "Noto Sans CJK KR", "Malgun Gothic")
                  if name in font_manager.fontManager.get_font_names())
    with mpl.rc_context({"font.family": ["DejaVu Sans", korean], "text.color": INK,
                         "axes.labelcolor": INK, "axes.edgecolor": MUTED, "axes.labelsize": 11,
                         "xtick.color": MUTED, "ytick.color": MUTED, "pdf.fonttype": 42}):
        main = integrated(data, folder)
        second = reference(full)
        main.savefig(output / "final.png", dpi=200)
        with PdfPages(output / "final.pdf") as pdf:
            pdf.savefig(main, dpi=200)
            pdf.savefig(second, dpi=250)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("data", "folder", "full", "output"):
        parser.add_argument(arg, type=Path)
    plot(**vars(parser.parse_args()))
