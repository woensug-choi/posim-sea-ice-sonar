"""Plot paired budget-limited SLAM reconstructions and physical survey coverage."""
import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from plot import BLUE, CREDIT, hole_ring, track


def plot(data, folder):
    report = json.loads((folder / "pilot.json").read_text())
    budget = report["budget_s"]
    policies = ["fixed", "depth" if "depth" in report else "adaptive"]
    with np.load(data / "20200505.npz") as grid:
        x, y = grid["x"], grid["y"]

    fig = Figure(figsize=(16, 6.4))
    FigureCanvasAgg(fig)
    fig.suptitle(f"BlueROV2 Heavy   /   5 May 2020   /   {budget:g} s survey budget",
                 fontsize=16, weight="bold")
    depth = None
    if "depth" in policies or any((folder / policy / "adjust-depth").is_file() for policy in policies):
        coverage = fig.add_axes([.69, .49, .29, .35])
        depth = fig.add_axes([.69, .19, .29, .20], sharex=coverage)
        coverage.tick_params(labelbottom=False)
        depth.set_ylabel("Bumper depth [m]")
        depth.invert_yaxis()
        depth.grid(alpha=.2)
    else:
        coverage = fig.add_axes([.69, .19, .29, .65])
    coverage.set(title="Physical survey coverage", ylabel="Observed area [%]",
                 ylim=(0, 103), xlim=(0, budget))
    coverage.axhline(90, color="#505867", linestyle="--", linewidth=1)
    coverage.grid(alpha=.2)
    (depth if depth is not None else coverage).set_xlabel("Simulated elapsed time [s]")

    for i, policy in enumerate(policies):
        run = folder / policy
        ax = fig.add_axes([.05 + .298*i, .21, .26, .65])
        ax.set(title=f"{policy.capitalize()}   /   SLAM draft", aspect="equal",
               xlim=(-60, 60), ylim=(-60, 60), facecolor="#d8d8d8")
        if i == 0:
            ax.set_ylabel("Y [m]")
        t90 = report[policy]["t90_s"]
        target = "not reached" if t90 is None else f"{t90:.1f} s"
        color = ("#3454a1", "#bd4b13")[i]
        style = ("-", "-.")[i]
        with np.load(run / "pilot.npz") as survey:
            layer = ax.pcolormesh(x, y, survey["draft"], cmap=BLUE, vmin=0, vmax=4)
            path = survey["corrected"]
            track(ax, path)
            label = f"{policy.capitalize()}   •   t90 {target}"
            approach = report[policy].get("approach_s", 0)
            if (run / "from-hole.txt").is_file():
                hole_ring(ax)
            if approach > 0:
                segment = path[survey["t"] <= approach]
                if len(segment) >= 3:
                    ax.annotate("", xy=segment[2*len(segment)//3], xytext=segment[len(segment)//3],
                                arrowprops=dict(arrowstyle="-|>", color="#812d06", lw=1.6), zorder=6)
                coverage.axvspan(0, approach, color=color, alpha=.08)
                fraction = report[policy]["approach_coverage"]
                label += f"\nApproach {approach:.1f} s · {fraction:.1%} coverage"
            area = survey["fraction"] * 100
            coverage.step(np.r_[0, survey["t"], budget], np.r_[0, area, area[-1]],
                          where="post", color=color, linestyle=style,
                          label=label)
        if depth is not None:
            t, z = np.loadtxt(run / "nav.txt", usecols=(0, 11), unpack=True)
            depth.plot(t - t[0] + .01, -z - .19, color=color, linestyle=style)

    coverage.legend(loc="lower right", fontsize=9)
    fig.colorbar(layer, cax=fig.add_axes([.145, .108, .37, .018]), orientation="horizontal",
                 label="Sea-ice draft [m]", extend="max")
    fig.text(.33, .145, "X [m]   •   Orange = SLAM track   •   Grey = insufficient observations",
             ha="center", fontsize=10)
    fig.text(.5, .012, CREDIT, ha="center", fontsize=9, color="#46576a")
    fig.savefig(folder / "pilot.png", dpi=200)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    plot(**vars(parser.parse_args()))
