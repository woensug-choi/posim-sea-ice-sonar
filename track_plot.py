"""Compare recorded field and simulated tracks on MOSAiC Fig. 5b."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.image import imread

from fetch import paper_figure
from field_track import SURVEYS
from reconstruct import FIG5_EXTENT


def field_track(data):
    child, day, start, end, expected = next(s for s in SURVEYS if s[0] == "952745")
    raw = (data / f"{child}.tab").read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for PANGAEA.{child}")
    rows = raw.decode().split("*/\n")[1].splitlines()[1:]
    table = np.loadtxt(rows, dtype=str, delimiter="\t", usecols=(0, 2, 3, 4, 6))
    times = table[:, 0].astype("datetime64[s]")
    if np.any(times[1:] < times[:-1]):
        raise ValueError("Unordered telemetry")
    window = (times >= np.datetime64(day + "T" + start)) & (times <= np.datetime64(day + "T" + end))
    t, idx, count = np.unique(times[window], return_index=True, return_counts=True)
    x, y, q, depth = table[window, 1:].astype(float).T
    flags = np.maximum.reduceat(q, idx)
    values, counts = np.unique(flags, return_counts=True)
    print("Field seconds by worst flag", dict(zip(values.tolist(), counts.tolist())))
    print("Field first and last UTC", t[0], t[-1])
    means = [np.add.reduceat(a, idx) / count for a in (x, y, depth)]
    return (t - t[0]).astype(float), *means, flags <= 2


def simulated_track(results):
    # Ignore an unfinished last line while the guide is still logging.
    with (results / "nav.txt").open() as log:
        t, x, y, z = np.loadtxt((line for line in log if line.endswith("\n")),
                                usecols=(0, 9, 10, 11), unpack=True, ndmin=2)
    if len(t) < 2 or np.any(np.diff(t) <= 0):
        raise ValueError("Need at least two ordered navigation samples")
    return t - t[0], x, y, -z - .19, np.ones(len(t), dtype=bool)


def draw_track(ax, profile, name, track):
    t, x, y, depth, good = track
    print(name, "first X/Y/depth [m]", x[0], y[0], depth[0],
          "depth p10/50/90 [m]", np.percentile(depth, [10, 50, 90]))
    gaps = np.flatnonzero(np.diff(t) > 1) + 1
    profile.plot(np.insert(t / 60, gaps, np.nan), np.insert(depth, gaps, np.nan),
                 color="#15566e", lw=.95)
    profile.set(xlim=(0, t[-1] / 60), xlabel="Elapsed time from first position [min]")
    profile.grid(alpha=.22)
    ax.set_title(name, pad=9, fontsize=13)
    ax.set(xlabel="X [m]", ylabel="Y [m]", aspect="equal",
           xlim=FIG5_EXTENT[:2], ylim=FIG5_EXTENT[2:])
    ax.grid(alpha=.15)

    # Keep one actual position per quarter second plus the final sample.
    keep = np.r_[True, np.diff(np.floor(t * 4)) > 0]
    keep[-1] = True
    t, good = t[keep], good[keep]
    xy = np.column_stack((x[keep], y[keep]))
    segments = np.stack((xy[:-1], xy[1:]), axis=1)
    continuous = np.diff(t) <= 1
    valid = good[:-1] & good[1:]
    ax.add_collection(LineCollection(segments[continuous & ~valid], colors="#777", linewidths=.55))
    mask = continuous & valid
    line = LineCollection(segments[mask], cmap="plasma", linewidths=1.5, capstyle="round")
    line.set_array(100 * t[1:][mask] / t[-1])
    line.set_clim(0, 100)
    ax.add_collection(line)
    # Show direction over 20 m chords without crossing a gap or a rejected fix.
    i = 0
    for j in range(1, len(t)):
        if not mask[j - 1]:
            i = j
        elif np.linalg.norm(xy[j] - xy[i]) >= 20:
            ax.annotate("", xy[j], xy[i], arrowprops=dict(arrowstyle="-|>", color="#172536",
                        lw=1.5, mutation_scale=15, shrinkA=0, shrinkB=0))
            break
    ax.scatter(*xy[0], marker="*", s=220, color="#ff8032", edgecolors="black", zorder=5)
    ax.scatter(0, 0, s=260, facecolors="none", edgecolors="#bf263d", lw=2, zorder=6)
    return line


def comparison(data, results):
    field, sim = field_track(data), simulated_track(results)
    # Same tick-centre calibration and crop as plot.comparison.
    original = imread(paper_figure(data))[13:667, 815:1512]
    bounds = ((814.5-1152.417)/1.025657, (1511.5-1152.417)/1.025657,
              (339.364-666.5)/1.025736, (339.364-12.5)/1.025736)
    fig = Figure(figsize=(14, 11))
    FigureCanvasAgg(fig)
    maps, profiles = fig.subplots(2, 2, height_ratios=(4, 1), sharey="row")
    fig.subplots_adjust(left=.075, right=.97, top=.90, bottom=.17, hspace=.27, wspace=.14)
    fig.suptitle("MOSAiC   /   5 May 2020     •     Survey tracks and depth", y=.985,
                 fontsize=17, weight="bold")
    fig.text(.5, .945, "Orange star = first position     •     Red ring = access hole (0, 0)"
             "     •     Arrow = early travel direction     •     Grey = field flag > 2", ha="center")
    names = ("Field ROV   /   07:35–12:58 UTC", "BlueROV2 Heavy   /   simulated, nominal depth 20 m")
    for ax, profile, name, track in zip(maps, profiles, names, (field, sim)):
        ax.imshow(original, extent=bounds, origin="upper", alpha=.44)
        line = draw_track(ax, profile, name, track)
    profiles[0].set_ylabel("Pressure depth [m]")
    profiles[0].invert_yaxis()
    bar = fig.colorbar(line, cax=fig.add_axes([.28, .098, .44, .012]), orientation="horizontal")
    bar.set_label("Elapsed time [% of each recorded interval]")
    fig.text(.5, .016, "Anhaus et al.   •   Field telemetry (2023) doi.org/10.1594/PANGAEA.952745"
             "   •   Fig. 5b cropped and overlaid (2025) doi.org/10.1038/s41597-025-05223-1"
             "   •   CC BY 4.0", ha="center", fontsize=9)
    fig.savefig(results / "tracks.png", dpi=200)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    comparison(args.data, args.results)
