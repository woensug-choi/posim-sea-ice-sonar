"""Compare one BlueROV survey with the corresponding MOSAiC Figure 5 panel."""
import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib import patheffects
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.ticker import MultipleLocator

from reconstruct import field_frame

DATES = {"20200107": "5a  •  7 January 2020", "20200505": "5b  •  5 May 2020"}
BLUE = LinearSegmentedColormap.from_list("draft", [
    "#faffff", "#c8eeea", "#a3dddb", "#85c6d0", "#6fb0c6", "#5f9ac0", "#5181ba",
    "#4969af", "#43509b", "#3a3a76", "#282853", "#151832", "#030711",
]).with_extremes(under="#d8d8d8")
CREDIT = "Field grid adapted from Anhaus et al. (2024)  •  doi.org/10.1594/PANGAEA.971872  •  CC BY 4.0"


def panels(n, title):
    fig = Figure(figsize=(6.2*n + 1.1, 6.95), layout="compressed")
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, n, sharex=True, sharey=True)
    fig.suptitle(title, fontsize=16, weight="bold")
    axes[0].set_ylabel("Y-position [m]")
    for ax in axes:
        ax.set(aspect="equal", xlim=(-330, 350), ylim=(-320, 320))
        ax.tick_params(which="both", direction="in", top=True, right=True, labelsize=10)
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_locator(MultipleLocator(100))
            axis.set_minor_locator(MultipleLocator(20))
        ax.grid(alpha=.22, color="#28324c", linewidth=.45)
    return fig, axes


def track(ax, path):
    # All logged vehicle positions, including the turns. Never draw the planned path.
    x, y = path.T
    line, = ax.plot(x, y, color="#e95413", linewidth=.83, zorder=4)
    line.set_path_effects([patheffects.withStroke(linewidth=1.55, foreground="#fff6dc")])
    for i, marker, color in [(0, "o", "#0b8457"), (-1, "s", "#c00045")]:
        ax.scatter(x[i], y[i], s=52, marker=marker, color=color, edgecolor="white", zorder=5)


def draft_pair(results, date, field, values, path, label, partial=False):
    x, y, ref = field["x"], field["y"], field["draft"]
    valid = (ref >= 0) & (ref <= 18)
    title = f"MOSAiC   /   Fig. {DATES[date]}"
    if partial:
        title += "   /   IN PROGRESS"
    fig, axes = panels(2, title)
    for ax, image, name in zip(axes, [ref, values], ["Field reference", label]):
        layer = np.where(valid, np.where(np.isfinite(image), np.maximum(0, image), -1), np.nan)
        draft = ax.pcolormesh(x, y, layer, cmap=BLUE, vmin=0, vmax=4)
        ax.set_title(name, fontsize=13, pad=9)
        ax.scatter(0, 0, facecolors="none", edgecolors="red", s=70)
        ax.text(22, 0, "ROV site 3.0", color="red", va="center", fontsize=10)
    fig.colorbar(draft, ax=axes, ticks=np.arange(0, 4.1, .5), label="Sea-ice draft [m]")
    note = "X-position [m]     •     Grey = insufficient observations"
    fig.supxlabel(note + "\n" + CREDIT, fontsize=10)
    if not partial:
        fig.savefig(results / "fig5.png", dpi=200, bbox_inches="tight")
    track(axes[1], path)
    end = "latest" if partial else "finish"
    fig.supxlabel(note + f"     •     Orange = simulated track    ● start    ■ {end}\n" + CREDIT,
                  fontsize=10)
    fig.savefig(results / ("preview.png" if partial else "fig5_tracks.png"),
                dpi=200, bbox_inches="tight")


def profiles(results, date, field, maps):
    fig = Figure(figsize=(12, 4.5), layout="constrained")
    FigureCanvasAgg(fig)
    error, profile = fig.subplots(1, 2)
    fig.suptitle(f"Fig. {DATES[date]}   /   Position error and sea-ice draft", fontsize=15, weight="bold")
    fig.supxlabel(CREDIT, fontsize=10)
    x0, low, high = {"20200107": (-100, 70, 160), "20200505": (50, -65, 130)}[date]
    x, y, ref = field["x"], field["y"], field["draft"]
    rows = (y >= low) & (y <= high)
    strip = np.ix_(rows, np.abs(x - x0) <= 1)
    valid = (ref[strip] >= 0) & (ref[strip] <= 18)
    t, actual = maps["t"], maps["actual"]
    hours = (t - t[0]) / 3600
    for values, key, name, color, style in [
        (ref, None, "Field", "black", "-"),
        (maps["dr"], "xy", "DR", "#ce5700", "--"),
        (maps["slam"], "corrected", "SLAM", "#008d87", "-."),
    ]:
        if key:
            distance = np.linalg.norm(maps[key] - actual, axis=1)
            error.plot(hours, distance, style, color=color, label=name)
        samples = np.ma.masked_invalid(np.where(valid, values[strip], np.nan))
        profile.plot(y[rows], np.ma.median(samples, axis=1), style, color=color, label=name)
    error.set(xlabel="Elapsed time [h]", ylabel="Horizontal error [m]", ylim=(0, None))
    profile.set(title=f"X = {x0} ± 1 m", xlabel="Y-position [m]",
                ylabel="Median draft [m]", xlim=(low, high))
    profile.invert_yaxis()
    for ax in (error, profile):
        ax.grid(alpha=.18)
        ax.legend(ncols=3, fontsize=9)
    fig.savefig(results / "profiles.png", dpi=200, bbox_inches="tight")


def plot(data, results):
    score = json.loads((results / "score.json").read_text())
    date = score["date"]
    field = np.load(data / f"{date}.npz")
    maps = np.load(results / "map.npz")
    path = field_frame(np.loadtxt(results / "nav.txt", usecols=(9, 10)), date)
    label = "BlueROV2 Heavy   /   " + ("POSIM sonar" if score["source"] == "native" else "Ray replay")
    draft_pair(results, date, field, maps["slam"], path, label + " + SLAM")
    profiles(results, date, field, maps)
    fig, axes = panels(2, f"Fig. {DATES[date]}   /   Draft residuals")
    for ax, key, name in zip(axes, ["dr", "slam"], ["Dead reckoning", "Offline SLAM"]):
        ax.set_title(name)
        error = ax.pcolormesh(field["x"], field["y"], maps[key] - field["draft"],
                              cmap="RdBu_r", vmin=-1, vmax=1)
    fig.colorbar(error, ax=axes, label="Estimate − field [m]", extend="both")
    fig.supxlabel("X-position [m]\n" + CREDIT, fontsize=10)
    fig.savefig(results / "comparison.png", dpi=180, bbox_inches="tight")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("results", type=Path)
    plot(**vars(parser.parse_args()))
