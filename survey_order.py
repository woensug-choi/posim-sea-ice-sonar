"""Compare two survey orders on a common draft mask at T90 and the time limit."""
import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from pilot_score import BUDGET, DATE, check_starts
from plot import BLUE, CREDIT, hole_ring, track
from reconstruct import errors

POLICIES = ("fixed", "adaptive")


def common_stats(ref, area, west, snapshots):
    common = area > 0
    for result in snapshots.values():
        common &= np.isfinite(result["draft"])
    if not common.any():
        raise ValueError("No four-way common draft cells")
    rows = {}
    for key, result in snapshots.items():
        gap = ~result["coverage"]
        rows[key] = dict(common=errors((result["draft"] - ref)[common]),
                         gap_m2=float(area[gap].sum()), west_gap_m2=float(area[gap & west].sum()))
    return rows


def compare(data, outer, center, output):
    runs = {}
    for name, parent in (("outer", outer), ("center", center)):
        check_starts(parent / "fixed", parent / "adaptive")
        for policy in POLICIES:
            folder = parent / policy
            if (not (folder / "adjust-depth").is_file()
                    or (folder / "center-first").exists() != (name == "center")
                    or (folder / "policy.txt").read_text().strip() != policy):
                raise ValueError("Wrong survey order or policy")
            runs[name+"_"+policy] = folder
    for file in ("world.sdf", "current.txt"):
        if (outer / "fixed" / file).read_bytes() != (center / "fixed" / file).read_bytes():
            raise ValueError("Different "+file)

    with np.load(data / (DATE+".npz")) as field:
        x, y, ref = field["x"], field["y"], field["draft"]
    roi = (abs(x) <= 60) & (abs(y[:, None]) <= 60) & (ref >= 0) & (ref <= 18)
    area = np.outer(np.gradient(y), np.gradient(x)) * roi
    west = (x < 0) & (abs(y[:, None]) <= 11.5)
    report = dict(west_m2=float(area[west].sum()))
    for label, file in (("budget", "pilot.npz"), ("target", "target.npz")):
        snapshots = {}
        for key, folder in runs.items():
            summary = json.loads((folder.parent / "pilot.json").read_text())[folder.name]
            if label not in summary:
                raise ValueError("Cannot score four-way T90 if any run missed the target")
            with np.load(folder / file) as snapshot:
                if (summary[label]["steps"] != len(snapshot["t"])
                        or (label == "target" and summary["t90_s"] != snapshot["t"][-1])):
                    raise ValueError("Snapshot does not match score")
                snapshots[key] = dict(snapshot)
        report[label] = common_stats(ref, area, west, snapshots)
    output.mkdir(parents=True, exist_ok=True)
    (output / "order.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    plot(output / "order.png", x, y, runs, snapshots)


def plot(path, x, y, runs, targets):
    fig = Figure(figsize=(14, 9), layout="constrained")
    FigureCanvasAgg(fig)
    axes = fig.subplots(2, 3, width_ratios=[1, 1, 1.4])
    fig.suptitle("5 May 2020    /    SLAM at 90% physical coverage    /    Depth and current control",
                 fontsize=16, weight="bold")
    for row, order in enumerate(("outer", "center")):
        title = ("Outer line first", "Centre line first")[row]
        ax = axes[row, 2]
        ax.set(title=title, xlim=(0, BUDGET), ylim=(0, 102), ylabel="Observed area [%]")
        ax.grid(alpha=.2)
        ax.axhline(90, color="#445567", lw=1, ls="--")
        for col, policy in enumerate(POLICIES):
            key = order+"_"+policy
            target = targets[key]
            t90 = target["t"][-1]
            panel = axes[row, col]
            layer = panel.pcolormesh(x, y, target["draft"], cmap=BLUE, vmin=0, vmax=4)
            panel.set(title=f"{policy.capitalize()}   /   {t90:.1f} s", aspect="equal", facecolor="#d6dce2",
                      xlim=(-60, 60), ylim=(-60, 60), xticks=range(-60, 61, 30), yticks=range(-60, 61, 30))
            if not col:
                panel.set_ylabel(title+"   •   Y [m]")
            if row:
                panel.set_xlabel("X [m]")
            route = target["corrected"]
            track(panel, route)
            hole_ring(panel)
            arrow = np.searchsorted(target["t"], [35, 55]).clip(max=len(route)-1)
            panel.annotate("", xy=route[arrow[1]], xytext=route[arrow[0]],
                           arrowprops=dict(arrowstyle="-|>", color="#812d06", lw=1.7), zorder=6)
            color = ("#3454a1", "#bd4b13")[col]
            with np.load(runs[key] / "pilot.npz") as survey:
                curve = survey["fraction"] * 100
                ax.step(np.r_[0, survey["t"], BUDGET], np.r_[0, curve, curve[-1]],
                        where="post", color=color, ls=("-", "--")[col],
                        label=f"{policy.capitalize()}   {t90:.1f} s")
            ax.scatter(t90, target["fraction"][-1]*100, s=(58, 18)[col], color=color, zorder=5)
        ax.set_xlabel("Simulated time from the hole [s]")
        ax.legend(loc="lower right")
    fig.colorbar(layer, ax=axes[:, :2], orientation="horizontal", shrink=.8,
                 label="SLAM draft [m]   •   Grey = insufficient returns   •   Square = position at 90%")
    fig.supxlabel(CREDIT, fontsize=9)
    fig.savefig(path, dpi=160)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "outer", "center", "output"):
        parser.add_argument(name, type=Path)
    compare(**vars(parser.parse_args()))
