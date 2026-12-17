"""Compare one BlueROV survey with the corresponding MOSAiC Figure 5 panel."""
import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib import patheffects
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.ticker import MultipleLocator

from track_plot import field_track, panel_image
from reconstruct import FIG5_EXTENT, field_frame

DATES = {"20200107": "5a  •  7 January 2020", "20200505": "5b  •  5 May 2020"}
BLUE = LinearSegmentedColormap.from_list("draft", [
    "#faffff", "#c8eeea", "#a3dddb", "#85c6d0", "#6fb0c6", "#5f9ac0", "#5181ba",
    "#4969af", "#43509b", "#3a3a76", "#282853", "#151832", "#030711",
]).with_extremes(under="#d8d8d8")
CREDIT = "Field grid adapted from Anhaus et al. (2024)  •  doi.org/10.1594/PANGAEA.971872  •  CC BY 4.0"
ERROR = LinearSegmentedColormap.from_list("draft_error", [
    (0., "#120088"), (.25, "#0046ff"), (.4, "#18acff"), (.5, "#f1f3f5"),
    (.6, "#ff7751"), (.75, "#ff002a"), (1., "#96002d"),
], N=513).with_extremes(bad="white")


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


def hole_ring(ax):
    ax.scatter(0, 0, s=100, facecolors="none", edgecolors="#e30e25", linewidths=1.6, zorder=6)


def track(ax, path):
    # Draw a recorded or estimated track, never the planned waypoints.
    x, y = path.T
    line, = ax.plot(x, y, color="#e95413", linewidth=.83, zorder=4)
    line.set_path_effects([patheffects.withStroke(linewidth=1.55, foreground="#fff6dc")])
    for i, marker, color in [(0, "o", "#0b8457"), (-1, "s", "#c00045")]:
        ax.scatter(x[i], y[i], s=52, marker=marker, color=color, edgecolor="white", zorder=5)


def error_map(ax, x, y, delta, path):
    ax.grid(False)
    ax.set_facecolor("white")
    layer = ax.pcolormesh(x, y, delta, cmap=ERROR, vmin=-.5, vmax=.5, shading="nearest",
                          alpha=1, antialiased=False)
    ax.plot(*path.T, color="#162631", lw=.58,
            path_effects=[patheffects.withStroke(linewidth=1.18, foreground="white")])
    return layer


def comparison(data, results, field, estimate, survey, extended, path, progress="", source=None):
    """Use the paper only for display. Residuals use the published numeric grid."""
    original, bounds = panel_image(data)
    t, x, y, _, good = field_track(data)
    fig = Figure(figsize=(18.8, 7.6))
    FigureCanvasAgg(fig)
    left, middle, right = fig.subplots(1, 3, sharex=True, sharey=True)
    fig.subplots_adjust(left=.043, right=.986, bottom=.235, top=.869, wspace=.046)
    hole = (results / "from-hole.txt").exists()
    suffix = ""
    if hole and source in ("embree", "native"):
        suffix = "   /   Hole start · " + ("Embree" if source == "embree" else "POSIM sonar")
    fig.suptitle("MOSAiC   /   5 May 2020      •      BlueROV2 Heavy + upward sonar" + progress + suffix,
                 y=.983, fontsize=17, weight="bold")
    for ax, name in zip((left, middle, right), ("Fig. 5b   /   MOSAiC ROV track",
                         "SLAM reconstruction over Fig. 5b", "Draft error   /   SLAM − field")):
        ax.set_title(name, fontsize=13, pad=9)
        ax.set(aspect="equal", xlim=FIG5_EXTENT[:2], ylim=FIG5_EXTENT[2:])
        ax.tick_params(which="both", direction="in", top=True, right=True, labelsize=10)
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_locator(MultipleLocator(100))
            axis.set_minor_locator(MultipleLocator(20))
    left.set_ylabel("Y-position [m]")
    for ax, opacity in ((left, 1.), (middle, .44)):
        ax.imshow(original, extent=bounds, origin="upper", alpha=opacity)
    # The telemetry includes transits. Avoid interpolating missing fixes.
    xy = np.column_stack((x, y))
    segments = np.stack((xy[:-1], xy[1:]), axis=1)
    adjacent = np.diff(t) == 1
    reliable = good[1:] & good[:-1]
    left.add_collection(LineCollection(segments[adjacent], colors="#253449", linewidths=1.75,
                                       capstyle="round", zorder=3))
    for include, color in [(~reliable, "#b0b4be"), (reliable, "#ffda37")]:
        left.add_collection(LineCollection(segments[adjacent & include], colors=color,
                                           linewidths=1.05, capstyle="round", zorder=4))
    hole_ring(left)
    draft = middle.imshow(survey, extent=FIG5_EXTENT, origin="lower", vmin=0, vmax=4,
                          cmap=BLUE, alpha=.88, interpolation="nearest")
    # Retain the full footprint while distinguishing extrapolated ice.
    row, col = np.ogrid[:survey.shape[0], :survey.shape[1]]
    hatch = np.where(extended, ((row+col) % 16 < 4)*.45 + .12, np.nan)
    middle.imshow(hatch, extent=FIG5_EXTENT, origin="lower", cmap="Greys", vmin=0,
                  vmax=1, interpolation="nearest")
    diff = error_map(right, field["x"], field["y"], estimate-field["draft"], path)
    middle.grid(alpha=.17, linewidth=.45, color="#27354a")
    track(middle, path)
    if hole:
        hole_ring(middle)
    for layer, x, width, label, ticks, extend in [
        (draft, .10, .454, "Sea-ice draft [m]", np.arange(0, 4.1, .5), "neither"),
        (diff, .703, .255, "Draft error [m]    •    red = deeper", [-.5, -.25, 0, .25, .5], "both"),
    ]:
        bar = fig.colorbar(layer, cax=fig.add_axes([x, .152, width, .018]),
                           orientation="horizontal", ticks=ticks, extend=extend)
        bar.set_label(label, fontsize=10)
    fig.text(.51, .05, "X-position [m]    •    Yellow = field track (grey = low quality)    •    "
             "Orange / black = SLAM track    •    Hatching = extended terrain    •    White on right = no comparison",
             ha="center", fontsize=10)
    fig.text(.51, .012, "Anhaus et al.   /   Fig. 5b cropped and overlaid   /   "
             "doi.org/10.1038/s41597-025-05223-1    •    PANGAEA.971872 + 952745    •    "
             "creativecommons.org/licenses/by/4.0/", ha="center", fontsize=9, color="#46576a")
    fig.savefig(results / ("progress.png" if progress else "comparison.png"), dpi=200)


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
    if date == "20200505":
        extent = np.load(results / "extent.npz")
        comparison(data, results, field, maps["slam"], extent["survey"],
                   extent["extended"], maps["corrected"], source=score["source"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("results", type=Path)
    plot(**vars(parser.parse_args()))
