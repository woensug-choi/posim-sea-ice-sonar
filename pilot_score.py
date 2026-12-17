"""Evaluate paired closed-loop pilot logs. The planner never imports this module."""
import argparse
import json
from pathlib import Path

import numpy as np

from pilot import WIDTH_TARGET, next_depth, next_line
from reconstruct import cells, errors, maps, observe, project, rmse
from slam import solve
from sonar import PACKET, check_route, pose

DATE = "20200505"
BUDGET = 1100.


def from_hole(folder):
    marker = folder / "from-hole.txt"
    adjust = folder / "adjust-depth"
    flow = folder / "current.txt"
    compensate = folder / "compensate"
    center = folder / "center-first"
    if center.exists() and (not adjust.exists() or not center.is_file() or center.stat().st_size):
        raise ValueError("Invalid center-first marker")
    if adjust.exists():
        if (not marker.is_file() or not flow.is_file() or not flow.stat().st_size
                or any(not flag.is_file() or flag.stat().st_size for flag in (adjust, compensate))):
            raise ValueError("Invalid integrated pilot markers")
    elif (flow.exists() and (marker.exists() or folder.name != "fixed")
          or compensate.exists() and not flow.is_file()):
        raise ValueError("Invalid pilot current mode")
    if not marker.exists():
        return False
    if (not marker.is_file() or marker.read_text().strip() != DATE
            or folder.name not in ("fixed", "width", "adaptive")):
        raise ValueError("Invalid hole launch")
    return True


def route(folder):
    policy = (folder / "policy.txt").read_text().strip()
    if policy != folder.name or policy not in ("fixed", "width", "adaptive", "depth"):
        raise ValueError("Wrong policy")
    decisions = [json.loads(row) for row in (folder / "decisions.jsonl").read_text().splitlines()]
    rows = [[0, 0, -20.19, -1]] if from_hole(folder) else []
    adjust = policy == "depth" or (folder / "adjust-depth").exists()
    center = (folder / "center-first").exists()
    offset = 0 if center else len(rows)
    y, depth = (0. if center else -46.), 20.
    for i, action in enumerate(decisions):
        x = 60*(-1)**i
        z = -depth-.19
        if i or not center:
            rows.append([-x, y, z, -1])
        rows.append([x, y, z, i])
        if ("depth_m" in action) != adjust or ("next_depth_m" in action) != adjust:
            raise ValueError("Inconsistent depth fields")
        if adjust:
            following = next_depth(y, depth, action["width_p10_m"], center)
            logged = [action["depth_m"], action["next_depth_m"]]
            if (not all(isinstance(value, (int, float)) and 20 <= value <= 22 for value in logged)
                    or not np.allclose(logged, [depth, following], atol=1e-6, rtol=0)):
                raise ValueError("Inconsistent depth decision")
            depth = following
        if action["lane"] != i or action["y_m"] != y:
            raise ValueError("Inconsistent survey order")
        y = next_line(policy, y, action["width_p10_m"], action["sigma_m"], action["matches"], center)
        if y != action["next_y_m"]:
            raise ValueError("Inconsistent decision")
    if y != 99 or len(decisions) > 7:
        raise ValueError("Missing termination")
    nav, finish = check_route(folder, DATE, np.array(rows))
    if not np.allclose(nav[0, 9:12], rows[0][:3], atol=.01, rtol=0):
        raise ValueError("Unexpected pilot spawn")
    if not np.array_equal(nav[:, 7], np.array(rows)[nav[:, 8].astype(int), 3]):
        raise ValueError("Inconsistent navigation lane")
    np.testing.assert_array_equal(nav[:, :9], np.loadtxt(folder / "observations.txt"))
    for i, action in enumerate(decisions):
        end = nav[nav[:, 8] == 2*i+1+offset][-1, 0]-.01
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


def control(nav, decisions, field):
    """Full-route diagnostics at navigation cadence, with nominal bumper offset."""
    widths = [a["width_p10_m"] for a in decisions if a["width_p10_m"] is not None]
    targets = np.array([a.get("depth_m", 20.) for a in decisions])
    depth = -nav[:, 11]-.19
    lanes = nav[:, 7].astype(int)
    survey = lanes >= 0
    error = depth[survey] - targets[lanes[survey]]
    idx = cells(field["x"], field["y"], nav[:, 9:11])
    draft = field["draft"].ravel()[idx]
    valid = (idx >= 0) & (draft >= 0) & (draft <= 18)
    clearance = depth[valid] - draft[valid]
    return dict(width_mae_m=float(np.mean(np.abs(np.subtract(widths, WIDTH_TARGET)))) if widths else None,
                depth_rmse_m=float(np.sqrt(np.mean(error**2))),
                vertical_travel_m=float(np.abs(np.diff(depth)).sum()),
                min_clearance_m=float(clearance.min()) if clearance.size else None,
                clearance_skipped=int((~valid).sum()),
                clearance_below_2m_samples=int(np.count_nonzero(clearance < 2)),
                depth_changed=bool(np.any(np.abs(np.diff(targets)) > 1e-6)))


def approach(nav, completed, fraction):
    times = nav[:, 0]-.01
    elapsed = times[nav[:, 7] == 0][0]-times[0]
    count = np.searchsorted(completed, elapsed, side="right")
    return float(elapsed), float(fraction[count-1]) if count else 0.


def footprint(reference, estimate, area):
    """Compare supported returns on eligible cells after the survey."""
    actual = np.isfinite(reference) & (area > 0)
    estimated = np.isfinite(estimate) & (area > 0)
    union = float(area[actual | estimated].sum())
    return dict(missed_m2=float(area[actual & ~estimated].sum()),
                extra_m2=float(area[estimated & ~actual].sum()),
                iou=float(area[actual & estimated].sum()) / union if union else None)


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
    approach_s, approach_coverage = approach(nav, completed, fraction)
    result = dict(approach_s=approach_s, approach_coverage=approach_coverage,
                  duration_s=finish-start, coverage=float(fraction[-1]),
                  t90_s=float(completed[reached]) if reached is not None else None,
                  decisions=decisions, control=control(nav, decisions, field))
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
        result[label]["footprint"] = dict(dr=footprint(grids[0], grids[1], area),
                                          slam=footprint(grids[0], grids[2], area))
        name = "pilot.npz" if label == "budget" else "target.npz"
        np.savez(folder / name, t=completed[:end], fraction=fraction[:end], actual=actual[:end],
                 corrected=corrected, draft=grids[2], coverage=np.isfinite(grids[0]))
        np.testing.assert_allclose(area[np.isfinite(grids[0])].sum()/area.sum(), fraction[end-1])
    return result, images


def compare(data, folder, pair=("fixed", "adaptive")):
    return compare_runs(data, {name: folder / name for name in pair})


def check_starts(first, second):
    if from_hole(first) != from_hole(second):
        raise ValueError("Mixed pilot starts")
    for name in ("adjust-depth", "current.txt", "center-first"):
        if (first / name).exists() != (second / name).exists():
            raise ValueError("Mixed pilot modes")
    if (first / "adjust-depth").exists():
        if first.name == second.name or not {first.name, second.name} <= {"fixed", "width", "adaptive"}:
            raise ValueError("Expected two different spacing policies")
        for name in ("current.txt", "world.sdf"):
            a, b = first / name, second / name
            if not a.is_file() or not b.is_file() or not a.stat().st_size or a.read_bytes() != b.read_bytes():
                raise ValueError(f"Inconsistent {name}")


def compare_runs(data, runs):
    first, second = runs
    check_starts(runs[first], runs[second])
    field = dict(np.load(data / (DATE + ".npz")))
    ref = field["draft"]
    mask = ((abs(field["x"]) <= 60) & (abs(field["y"][:, None]) <= 60)
            & (ref >= 0) & (ref <= 18))
    area = np.outer(np.gradient(field["y"]), np.gradient(field["x"])) * mask
    summary = dict(budget_s=BUDGET, eligible_m2=float(area.sum()))
    grids = {}
    for policy, path in runs.items():
        summary[policy], grids[policy] = evaluate(data, path, field, area)
    for label in grids[first].keys() & grids[second].keys():
        common = mask & np.isfinite(grids[first][label]) & np.isfinite(grids[second][label])
        for policy in grids:
            summary[policy][label]["common"] = errors((grids[policy][label]-ref)[common])
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--pair", nargs=2, default=("fixed", "adaptive"))
    args = parser.parse_args()
    if tuple(args.pair) not in (("fixed", "adaptive"), ("fixed", "width"), ("width", "adaptive"), ("fixed", "depth")):
        parser.error("Expected fixed adaptive, fixed width, width adaptive or fixed depth")
    report = json.dumps(compare(**vars(args)), indent=2, allow_nan=False)
    (args.folder / "pilot.json").write_text(report + "\n")
    print(report)
