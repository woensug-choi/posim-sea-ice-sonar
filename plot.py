"""Plot simulated survey maps against the MOSAiC field grids."""
import argparse
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure

DATES = {"20200107": "7 January 2020", "20200505": "5 May 2020"}
BLUE = LinearSegmentedColormap.from_list(
    "draft", ["#effffa", "#8bd4cf", "#548bbe", "#414184", "#020312"]
)
CREDIT = ("Field grids adapted from Anhaus et al. (2024)  •  "
          "doi.org/10.1594/PANGAEA.971872  •  CC BY 4.0")


def panels(rows, cols, size, title):
    fig = Figure(figsize=size, layout="compressed")
    FigureCanvasAgg(fig)
    axes = fig.subplots(rows, cols, sharex=True, sharey=True, squeeze=False)
    fig.suptitle(title + "\n", fontsize=15, weight="bold")
    fig.supxlabel("X-position [m]\n" + CREDIT, fontsize=10)
    for ax in axes.flat:
        ax.set(aspect="equal", xlim=(-335, 355), ylim=(-320, 320))
        ax.tick_params(direction="in", top=True, right=True, labelsize=9)
    return fig, axes


def plot(data, results):
    fig, pair = panels(1, 2, (13, 7.1), "Simulated survey  •  Offline SLAM reconstruction")
    comp, grid = panels(2, 5, (18, 8.7), "Field reference and simulated survey  •  Offline SLAM")
    for i, (date, label) in enumerate(DATES.items()):
        field = np.load(data / f"{date}.npz")
        maps = np.load(results / date / "map.npz")
        x, y, ref = field["x"], field["y"], field["draft"]
        valid = (ref >= 0) & (ref <= 18)
        dr, slam = maps["dr"], maps["slam"]
        ax = pair[0, i]
        row = grid[i]
        row[0].set_ylabel(label + "\nY-position [m]")
        for panel, values, name in zip(
            [ax, *row[:3]], [slam, ref, dr, slam],
            [label, "Field reference", "Dead reckoning", "Offline SLAM"]
        ):
            missing = valid & ~np.isfinite(values)
            layer = np.where(missing, -1, np.where(valid, np.maximum(values, 0), np.nan))
            draft = panel.pcolormesh(x, y, layer, cmap=BLUE.with_extremes(under="#ddd"),
                                     vmin=0, vmax=4)
            if panel is ax:
                pair_draft = draft
            if panel is ax or i == 0:
                panel.set_title(name)
        error = row[3].pcolormesh(x, y, np.where(valid, slam - ref, np.nan),
                                  cmap="RdBu_r", vmin=-1, vmax=1)
        for key, name, color in [("actual", "True", "black"), ("xy", "DR", "#ce5700"),
                                 ("corrected", "SLAM", "#008d87")]:
            row[4].plot(*maps[key].T, color=color, lw=0.8, label=name)
        ax.grid(alpha=0.18)
        ax.scatter(0, 0, facecolors="none", edgecolors="red", s=60)
        ax.text(25, 0, "ROV site 3.0", color="red", va="center")
        ax.text(.03, .92, ("(a)", "(b)")[i], transform=ax.transAxes, weight="bold")

    pair[0, 0].set_ylabel("Y-position [m]")
    fig.colorbar(pair_draft, ax=pair, label="Sea-ice draft [m]", extend="max")
    fig.supxlabel("X-position [m]   •   Grey indicates missing coverage within the field mask.\n" + CREDIT, fontsize=10)
    grid[0, 3].set_title("SLAM − field")
    grid[0, 4].set_title("Tracks")
    grid[0, 4].legend(fontsize=8, ncols=3, loc="upper center", handlelength=1)
    comp.colorbar(draft, shrink=.85, ax=grid[:, :3], orientation="horizontal", extend="max",
                  label="Sea-ice draft [m]   •   Grey indicates missing coverage")
    comp.colorbar(error, ax=grid[:, 3], orientation="horizontal", extend="both",
                  label="Draft error [m]")
    fig.savefig(results / "fig5.png", dpi=200, bbox_inches="tight")
    comp.savefig(results / "comparison.png", dpi=180, bbox_inches="tight")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    plot(args.data, args.results)
