"""Evaluate paired closed-loop pilot logs. The planner never imports this module."""
import argparse
import json
from pathlib import Path

import numpy as np

from pilot import next_line
from reconstruct import cells, errors, maps, observe, project, rmse
from slam import solve
from sonar import PACKET, check_route, pose

DATE = "20200505"
BUDGET = 1100.


def route(folder):
    policy = (folder / "policy.txt").read_text().strip()
    if policy != folder.name or policy not in ("fixed", "adaptive"):
        raise ValueError("Wrong policy")
    decisions = [json.loads(row) for row in (folder / "decisions.jsonl").read_text().splitlines()]
    rows = []
    y = -46.
    for i, action in enumerate(decisions):
        x = 60*(-1)**i
        rows.extend([[-x, y, -20.19, -1], [x, y, -20.19, i]])
        if action["lane"] != i or action["y_m"] != y:
            raise ValueError("Inconsistent survey order")
        y = next_line(policy, y, action["width_p10_m"], action["sigma_m"], action["matches"])
        if y != action["next_y_m"]:
            raise ValueError("Inconsistent decision")
    if y != 99 or len(rows) > 14:
        raise ValueError("Missing termination")
    nav, finish = check_route(folder, DATE, np.array(rows))
    np.testing.assert_array_equal(nav[:, :9], np.loadtxt(folder / "observations.txt"))
    for i, action in enumerate(decisions):
        end = nav[nav[:, 8] == 2*i+1][-1, 0]-.01
        if not 0 <= end-action["last_ping_s"] < .5:
            raise ValueError("Decision contains stale or future information")
    return nav, finish, decisions


def crossing(indices, times, area):
    """Each cell first contributes on its second return, at triplet completion."""
    hits = indices.ravel()
    order = np.flatnonzero(hits >= 0)
    order = order[np.argsort(hits[order], kind="stable")]
    idx, start, count = np.unique(hits[order], return_index=True, return_counts=True)
    ok = count >= 2
    group = order[start[ok]+1] // indices.shape[1]
    increments = np.bincount(group, weights=area.ravel()[idx[ok]], minlength=len(times))
    fraction = np.cumsum(increments) / area.sum()
    reached = np.flatnonzero(fraction >= .90)
    return (int(reached[0]) if reached.size else None), fraction


def evaluate(data, folder, field, area):
    nav, finish, decisions = route(folder)
    start = nav[0, 0]-.01
    stamp = np.memmap(folder / "cloud.bin", dtype=PACKET, mode="r")["t"]
    completed = stamp[2::3]-start
    t, ranges, centers = observe(folder, data, DATE, nav, False)
    n = int(np.searchsorted(completed, BUDGET, side="right"))
    t, completed = t[:n], completed[:n]
    line = nav[np.searchsorted(nav[:, 0]-.01, t).clip(max=len(nav)-1), 7].astype(int)
    xy, offsets, draft = project(pose(nav, t, False), ranges[:n], DATE)
    actual, hits, depths = project(pose(nav, t, True), centers[:n], DATE)
    idx = cells(field["x"], field["y"], (actual[:, None]+hits).reshape(-1, 2))
    reached, fraction = crossing(idx.reshape(n, -1), completed, area)
    result = dict(duration_s=finish-start, coverage=float(fraction[-1]),
                  t90_s=float(completed[reached]) if reached is not None else None,
                  decisions=decisions)
    images = {}
    for label, end in (("budget", n), ("target", None if reached is None else reached+1)):
        if end is None:
            continue
        # Re-solve just the available prefix. Later closures cannot improve t90 scores.
        corrected, edges = solve(xy[:end], line[:end], offsets[:end], draft[:end])
        positions = actual[:end], xy[:end], corrected
        grids, _ = maps(field, positions, offsets[:end], draft[:end], hits[:end], depths[:end])
        valid = np.isfinite(grids[2]) & (area > 0)
        images[label] = grids[2]
        result[label] = dict(steps=end, edges=len(edges), xy_rmse_m=rmse(corrected-actual[:end]),
                             observed=errors((grids[2]-field["draft"])[valid]),
                             area_m2=float(area[valid].sum()))
        if label == "budget":
            np.savez(folder / "pilot.npz", t=completed, fraction=fraction, actual=actual,
                     corrected=corrected, draft=grids[2], coverage=np.isfinite(grids[0]))
            np.testing.assert_allclose(area[np.isfinite(grids[0])].sum()/area.sum(), fraction[-1])
    return result, images


def compare(data, folder):
    field = dict(np.load(data / (DATE + ".npz")))
    ref = field["draft"]
    mask = ((abs(field["x"]) <= 60) & (abs(field["y"][:, None]) <= 60)
            & (ref >= 0) & (ref <= 18))
    area = np.outer(np.gradient(field["y"]), np.gradient(field["x"])) * mask
    summary = dict(budget_s=BUDGET, eligible_m2=float(area.sum()))
    grids = {}
    for policy in ("fixed", "adaptive"):
        summary[policy], grids[policy] = evaluate(data, folder / policy, field, area)
    for label in grids["fixed"].keys() & grids["adaptive"].keys():
        common = mask & np.isfinite(grids["fixed"][label]) & np.isfinite(grids["adaptive"][label])
        for policy in grids:
            summary[policy][label]["common"] = errors((grids[policy][label]-ref)[common])
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    report = json.dumps(compare(**vars(args)), indent=2, allow_nan=False)
    (args.folder / "pilot.json").write_text(report + "\n")
    print(report)
