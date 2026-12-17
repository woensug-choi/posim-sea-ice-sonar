"""Replot the editable chart from slide 15 using unrounded times."""
from maps import D, Figure, FigureCanvasAgg, json, np

report = json.loads((D / "summary.json").read_text())
fig = Figure(figsize=(10, 5.5), dpi=155, layout="constrained")
FigureCanvasAgg(fig)
ax = fig.subplots()
groups = np.arange(3)
series = [
    ("constant", "기록 경로 재생 (등속)", "#476781"),
    ("constant-300", "고정형", "#ae4d22"),
    ("adaptive-300", "적응형", "#007876"),
]
for i, (key, label, color) in enumerate(series):
    row = report[key].get("mean", report[key])
    values = [row["t" + p] / 60 for p in ("90", "95", "97")]
    bars = ax.bar(groups + (i-1)*.25, values, .22, color=color, label=label)
    ax.bar_label(bars, fmt="%.1f", padding=4, fontsize=13)
ax.set(xticks=groups, xticklabels=["90%", "95%", "97%"], ylim=(0, 360),
       yticks=np.arange(0, 361, 60), ylabel="경과 시간 (분)", xlabel="공개 지도에서 관측한 면적의 비율")
ax.set_axisbelow(True)
ax.grid(axis="y", color="#d4e1e6")
ax.spines[["top", "right"]].set_visible(False)
ax.tick_params(labelsize=13, length=0)
ax.legend(ncols=3, frameon=False, loc="upper center", fontsize=13)
ax.set_title("같은 면적을 관측하기까지 걸린 시간", fontsize=18, pad=14)
fig.savefig(D / "time-comparison.png")
