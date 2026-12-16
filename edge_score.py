"""Score the three hidden floes after flight. The controller never loads this module."""
import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from current_score import telemetry
from edge_policy import decide, leg_ids
from plot import BLUE, CREDIT, hole_ring, track
from reconstruct import project
from scene import EDGE_BOUNDS
from slam import solve
from sonar import check_route, native, pose
from timing import score


def replay_flight(folder, interval=None):
    decisions = [json.loads(s) for s in (folder / "decisions.jsonl").read_text().splitlines()]
    reasons = [row["reason"] for row in decisions if row["reason"] != "advance"]
    wide = folder.name == "wide"
    expected = ["turn", "reverse"] * (2 if wide else 1) + ["surveyed"]
    if reasons != expected or decisions[-1]["goal"] is not None:
        raise ValueError("Unexpected edge survey sequence")
    sides = [row["sides"] for row in decisions if row["reason"] in ("turn", "surveyed")]
    if sides[-1] != [True, True] or (wide and sides[1] != [True, False]):
        raise ValueError("Unexpected lateral support")
    plan = [[0, 0, -20.19, -1], [interval or 4, 0, -20.19, 0]]
    for action in decisions[:-1]:
        x, y, line = action["goal"]
        plan.append([x, y, -20.19, line])
    nav, end = check_route(folder, "20200505", np.array(plan))
    obs = np.loadtxt(folder / "observations.txt")
    np.testing.assert_array_equal(obs, nav[:, :9])
    np.testing.assert_array_equal(nav[:, 7], np.array(plan)[nav[:, 8].astype(int), 3])
    np.testing.assert_allclose(nav[0, 9:12], plan[0][:3], atol=.01)
    stamps, ranges = native(folder)
    receipts = np.loadtxt(folder / "timing.txt")[:, 1]
    # Repeat every decision without access to later pings or true poses.
    observed, stopped = [], []
    for i, row in enumerate(decisions, 1):
        history = obs[obs[:, 0]-.01 <= row["decision_s"] + 1e-8]
        if history[-1, 8] != i or abs(history[-1, 0]-.01-row["decision_s"]) > 1e-8:
            raise ValueError("Decision time does not match target")
        n = row["pings"]
        if (n % 3 or not 0 < n <= len(stamps) or stamps[n-1] != row["last_ping_s"]
                or receipts[n-1] > history[-1, 0] + 1e-8):
            raise ValueError("Sonar evidence was not available at the checkpoint")
        inputs = history, stamps[:n], ranges[:n]
        replay = decide(*inputs) if interval is None else decide(*inputs, interval)
        if (replay["reason"] != row["reason"] or replay["pings"] != n
                or replay.get("sides") != row.get("sides")):
            raise ValueError("Inconsistent decision")
        if row["goal"] is not None:
            np.testing.assert_allclose(replay["goal"], row["goal"], atol=1e-4, rtol=0)
        np.testing.assert_allclose(replay["shift_m"], row["shift_m"], atol=1e-4, rtol=0)
        if row["reason"] in ("turn", "surveyed"):
            np.testing.assert_allclose(replay["edge_x_m"], row["edge_x_m"], atol=1e-4)
            observed.append(row["edge_x_m"])
            stopped.append(float(nav[len(history)-1, 9]))
    timing = score(folder)
    current = telemetry(folder / "current.csv", nav, True)
    if timing["sequence_holes"] != 0 or timing["raySkips"] != 1:
        raise ValueError("Invalid sonar sequence")
    xmin, xmax, ymin, ymax = EDGE_BOUNDS[folder.name]
    nominal = [xmax, xmin, xmax] if wide else [xmax, xmin]
    err = np.array(observed) - nominal
    legs = leg_ids(obs[:, 7])
    np.testing.assert_array_equal(np.unique(legs[legs >= 0]), np.arange(len(nominal)))
    paths = [nav[legs == k, 9:11] for k in range(len(nominal))]
    medians = [float(np.median(path[:, 1])) for path in paths]
    lateral = medians[1]
    if abs(err).max() > 1 or np.sign(lateral) != np.sign(ymax+ymin) or abs(lateral) < 4:
        raise ValueError("Wrong edge or lateral direction")
    past = (np.array(stopped) - nominal) * np.array([1, -1, 1][:len(nominal)])
    if not (past > 0).all():
        raise ValueError("Missing crossing")
    if wide and medians[2] <= lateral:
        raise ValueError("Missing northward transfer after west crossing")

    count = decisions[-1]["pings"]
    t = stamps[1:count:3]
    line = legs[np.searchsorted(obs[:, 0]-.01, t)]
    xy, offsets, draft = project(pose(obs, t, False), ranges[:count].reshape(-1, 3, 480).mean(1),
                                 "20200505")
    result = dict(nominal_edges_x_m=nominal, estimated_edges_x_m=observed,
                  decision_true_x_m=stopped, signed_edge_errors_m=err.tolist(),
                  distance_past_edge_m=past.tolist(), sides=sides,
                  return_y_m=lateral, leg_medians_y_m=medians,
                  verified_decisions=len(decisions),
                  duration_s=end-(nav[0, 0]-.01), timing=timing, current=current)
    return result, decisions, nav, line, xy, offsets, draft


def evaluate(folder, ax):
    result, decisions, nav, line, xy, offsets, draft = replay_flight(folder)
    xmin, xmax, ymin, ymax = EDGE_BOUNDS[folder.name]
    detected = [[row["edge_x_m"], row["xy_m"][1]] for row in decisions if "edge_x_m" in row]
    legs = leg_ids(nav[:, 7])
    lateral = result["return_y_m"]
    ice = (draft >= .65) & (draft <= 18)
    corrected, matches = solve(xy, line, offsets, np.where(ice, draft, np.nan))
    pts = (corrected[:, None]+offsets)[ice]
    bins = np.arange(-32, 54.1, .5)
    hits = np.histogram2d(*pts.T, bins=bins)[0]
    total = np.histogram2d(*pts.T, bins=bins, weights=draft[ice])[0]
    grid = np.divide(total, hits, out=np.full_like(hits, np.nan), where=hits >= 2)
    image = ax.pcolormesh(bins, bins, grid.T, cmap=BLUE, vmin=0, vmax=4)
    ax.add_patch(Rectangle((xmin, ymin), xmax-xmin, ymax-ymin, fill=False,
                           edgecolor="#203953", linestyle="--", linewidth=1.5))
    track(ax, nav[:, 9:11])
    hole_ring(ax)
    ax.scatter(*np.array(detected).T, s=64, color="#ffda37", edgecolor="#291a16", marker="D", zorder=6)
    for k in range(len(detected)):
        path = nav[legs == k, 9:11]
        mid = len(path)//2
        a = path[mid]
        delta = path[-1] - path[0]
        arrow = 2 * delta / np.linalg.norm(delta)
        ax.annotate("", xy=a+arrow, xytext=a-arrow,
                    arrowprops=dict(arrowstyle="-|>", color="#bc3909", lw=2), zorder=6)
    ax.set(title=f"{folder.name.title()}    /    First return Y = {lateral:+.2f} m",
           xlim=(-30, 30), ylim=(-32, 54), aspect="equal", facecolor="#edf2f6", xlabel="X [m]")
    ax.grid(alpha=.15)
    result["matches"] = len(matches)
    return image, result


def compare(folder):
    variants = ("near", "far", "wide")
    for name in ("policy.txt", "current.txt", "world.sdf"):
        if len({(folder / variant / name).read_bytes() for variant in variants}) != 1:
            raise ValueError("Non-mesh inputs differ")
    fig = Figure(figsize=(15, 9), layout="constrained")
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 3)
    result = {}
    for ax, variant in zip(axes, variants):
        image, result[variant] = evaluate(folder / variant, ax)
    axes[0].set_ylabel("Y [m]")
    fig.colorbar(image, ax=axes, orientation="horizontal", shrink=.72, pad=.07,
                 label="Estimated ice surface draft [m]    •    Grey = no mapped ice")
    fig.supxlabel("Orange = actual path   •   Diamonds = inferred edge   •   Dashed = nominal ice edge"
                  "   •   Square = stop\n"+CREDIT, fontsize=10)
    fig.savefig(folder / "edge.png", dpi=170)
    (folder / "edge.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    compare(parser.parse_args().folder)
