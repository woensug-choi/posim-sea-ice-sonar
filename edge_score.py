"""Score the two hidden floes after flight. The controller never loads this module."""
import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from current_score import telemetry
from edge_policy import decide
from plot import BLUE, CREDIT, hole_ring, track
from reconstruct import project
from scene import EDGE_BOUNDS
from slam import solve
from sonar import check_route, native, pose
from timing import score


def evaluate(folder, ax):
    decisions = [json.loads(s) for s in (folder / "decisions.jsonl").read_text().splitlines()]
    reasons = [row["reason"] for row in decisions if row["reason"] != "advance"]
    if reasons != ["turn", "reverse", "second_edge"] or decisions[-1]["goal"] is not None:
        raise ValueError("Expected one transfer and both edge observations")
    plan = [[0, 0, -20.19, -1], [4, 0, -20.19, 0]]
    for action in decisions[:-1]:
        x, y, line = action["goal"]
        plan.append([x, y, -20.19, line])
    nav, end = check_route(folder, "20200505", np.array(plan))
    obs = np.loadtxt(folder / "observations.txt")
    np.testing.assert_array_equal(obs, nav[:, :9])
    np.testing.assert_array_equal(nav[:, 7], np.array(plan)[nav[:, 8].astype(int), 3])
    np.testing.assert_allclose(nav[0, 9:12], plan[0][:3], atol=.01)
    stamps, ranges = native(folder)
    # Repeat every decision without access to later pings or true poses.
    observed, stopped, detected = [], [], []
    for i, row in enumerate(decisions, 1):
        history = obs[obs[:, 8] <= i]
        n = row["pings"]
        replay = decide(history, stamps[:n], ranges[:n])
        if replay["reason"] != row["reason"]:
            raise ValueError("Inconsistent decision")
        if row["goal"] is not None:
            np.testing.assert_allclose(replay["goal"], row["goal"], atol=1e-4, rtol=0)
        np.testing.assert_allclose(replay["shift_m"], row["shift_m"], atol=1e-4, rtol=0)
        if "edge_x_m" in row:
            np.testing.assert_allclose(replay["edge_x_m"], row["edge_x_m"], atol=1e-4)
            observed.append(row["edge_x_m"])
            stopped.append(float(nav[len(history)-1, 9]))
            detected.append([row["edge_x_m"], row["xy_m"][1]])
    timing = score(folder)
    current = telemetry(folder / "current.csv", nav, True)
    if timing["sequence_holes"] != 0 or timing["raySkips"] != 1:
        raise ValueError("Invalid sonar sequence")
    xmin, xmax, ymin, ymax = EDGE_BOUNDS[folder.name]
    err = np.array(observed) - [xmax, xmin]
    lateral = float(np.median(nav[nav[:, 7] == 1, 10]))
    if abs(err).max() > 1 or np.sign(lateral) != np.sign(ymax+ymin) or abs(lateral) < 4:
        raise ValueError("Wrong edge or lateral direction")
    if not (stopped[0] > xmax and stopped[1] < xmin):
        raise ValueError("Missing crossing")

    count = decisions[-1]["pings"]
    t = stamps[1:count:3]
    line = obs[np.searchsorted(obs[:, 0]-.01, t), 7].astype(int)
    xy, offsets, draft = project(pose(obs, t, False), ranges[:count].reshape(-1, 3, 480).mean(1),
                                 "20200505")
    ice = (draft >= .65) & (draft <= 18)
    corrected, matches = solve(xy, line, offsets, np.where(ice, draft, np.nan))
    pts = (corrected[:, None]+offsets)[ice]
    bins = np.arange(-32, 32.1, .5)
    hits = np.histogram2d(*pts.T, bins=bins)[0]
    total = np.histogram2d(*pts.T, bins=bins, weights=draft[ice])[0]
    grid = np.divide(total, hits, out=np.full_like(hits, np.nan), where=hits >= 2)
    image = ax.pcolormesh(bins, bins, grid.T, cmap=BLUE, vmin=0, vmax=4)
    ax.add_patch(Rectangle((xmin, ymin), xmax-xmin, ymax-ymin, fill=False,
                           edgecolor="#203953", linestyle="--", linewidth=1.5))
    track(ax, nav[:, 9:11])
    hole_ring(ax)
    ax.scatter(*np.array(detected).T, s=64, color="#ffda37", edgecolor="#291a16", marker="D", zorder=6)
    for k, sign in [(0, 1), (1, -1)]:
        path = nav[nav[:, 7] == k, 9:11]
        a = path[len(path)//2]
        ax.annotate("", xy=a+[sign*2, 0], xytext=a-[sign*2, 0],
                    arrowprops=dict(arrowstyle="-|>", color="#bc3909", lw=2), zorder=6)
    ax.set(title=f"First edge X = {observed[0]:.2f} m    /    Return Y = {lateral:+.2f} m",
           xlim=(-32, 32), ylim=(-32, 32), aspect="equal", facecolor="#edf2f6", xlabel="X [m]")
    ax.grid(alpha=.15)
    result = dict(nominal_edges_x_m=[xmax, xmin], estimated_edges_x_m=observed,
                  decision_true_x_m=stopped, signed_edge_errors_m=err.tolist(),
                  distance_past_edge_m=[stopped[0]-xmax, xmin-stopped[1]],
                  return_y_m=lateral, verified_decisions=len(decisions), matches=len(matches),
                  duration_s=end-(nav[0, 0]-.01), timing=timing, current=current)
    return image, result


def compare(folder):
    for name in ("policy.txt", "current.txt", "world.sdf"):
        if (folder / "near" / name).read_bytes() != (folder / "far" / name).read_bytes():
            raise ValueError("Non-mesh inputs differ")
    fig = Figure(figsize=(12, 7.5), layout="constrained")
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 2)
    fig.suptitle("Autonomous turn test    /    Two hidden ice boundaries", fontsize=17, weight="bold")
    result = {}
    for ax, variant in zip(axes, ("near", "far")):
        image, result[variant] = evaluate(folder / variant, ax)
    axes[0].set_ylabel("Y [m]")
    fig.colorbar(image, ax=axes, orientation="horizontal", shrink=.72, pad=.07,
                 label="Estimated draft [m]    •    Grey = no mapped ice")
    fig.supxlabel("Orange = actual path   •   Diamonds = inferred edge   •   Dashed = synthetic ice limit"
                  "   •   Square = stop\n"+CREDIT, fontsize=10)
    fig.savefig(folder / "edge.png", dpi=170)
    (folder / "edge.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    compare(parser.parse_args().folder)
