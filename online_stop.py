"""Shadow DR and lane-end SLAM stops on the commanded square, then score against truth."""
import argparse
import json
from pathlib import Path

import numpy as np

from pilot_score import BUDGET, DATE
from reconstruct import project
from slam import solve
from sonar import native, pose

SIDE = 240


def coverage(poses, ranges):
    """Second return per half-metre cell, including returns over filled terrain."""
    xy, offsets, _ = project(poses, ranges, DATE)
    return fractions(xy, offsets)


def fractions(xy, offsets):
    counts = np.zeros((SIDE, SIDE), int)
    fraction = np.empty(len(xy))
    covered = 0
    for i, points in enumerate(xy[:, None] + offsets):
        inside = ((points >= -60) & (points < 60)).all(axis=1)
        col, row = ((points[inside]+60)*2).astype(int).T
        ids, hits = np.unique(row*SIDE+col, return_counts=True)
        old = counts.flat[ids]
        covered += np.count_nonzero((old < 2) & (old+hits >= 2))
        counts.flat[ids] = old+hits
        fraction[i] = covered/counts.size
    return fraction


def lane_replay(obs, ends, line, xy, offsets, draft, dr):
    """Re-bin history at the first completed triplet after each lane exit."""
    exits = np.flatnonzero((obs[:-1, 7] >= 0) & (obs[1:, 7] != obs[:-1, 7]))
    updates = np.searchsorted(ends, obs[exits+1, 0])
    result = dr.copy()
    for exit_row, start, end in zip(exits, updates, np.r_[updates[1:], len(ends)]):
        if start == end:
            continue
        # Restrict the solve to available triplets through the completed lane.
        ids = np.flatnonzero(line[:start+1] == obs[exit_row, 7])
        if not len(ids):
            continue
        k = ids[-1]+1
        corrected, _ = solve(xy[:k], line[:k], offsets[:k], draft[:k])
        shift = corrected[-1]-xy[k-1]
        current = np.vstack((corrected, xy[k:end]+shift))
        # Earlier decisions stand even when the corrected footprint changes.
        result[start:end] = fractions(current, offsets[:end])[start:]
    return result


def shadow(obs, stamps, readings):
    if obs.shape[1] != 9 or not np.all(np.diff(obs[:, 0]) > 0):
        raise ValueError("Expected ordered observations only")
    completed = stamps[2::3] - (obs[0, 0]-.01)
    n = np.searchsorted(completed, BUDGET, side="right")
    if not n:
        raise ValueError("No complete triplet within budget")
    center = stamps[1:3*n:3]
    # pose interpolates at tick start. Even its upper sample must have
    # been logged by the third ping, so later navigation cannot affect it.
    upper = np.searchsorted(obs[:, 0]-.01, center)
    if np.any(upper >= len(obs)) or np.any(obs[upper, 0] > stamps[2:3*n:3]):
        raise ValueError("Center pose unavailable at triplet completion")
    means = readings[:3*n].reshape(n, 3, 480).mean(axis=1)
    xy, offsets, draft = project(pose(obs, center, False), means, DATE)
    dr = fractions(xy, offsets)
    slam = lane_replay(obs, stamps[2:3*n:3], obs[upper, 7].astype(int), xy, offsets, draft, dr)
    return completed[:n], dr, slam


def t90(times, fraction, threshold=.90):
    reached = np.flatnonzero(fraction >= threshold)
    return float(times[reached[0]]) if reached.size else None


def classify(stop, actual):
    if stop is None:
        return "missed" if actual is not None else "neither"
    if actual is None or stop < actual-1e-6:
        return "early"
    return "late" if stop > actual+1e-6 else "on_time"


def compare(folder):
    stamps, readings = native(folder)
    obs = np.loadtxt(folder / "observations.txt")
    times, dr, slam = shadow(obs, stamps, readings)
    # 90.25% is a posthoc sensitivity choice after inspecting DR deficits.
    stops = {name+suffix: t90(times, curve, threshold)
             for name, curve in (("dr", dr), ("slam", slam))
             for suffix, threshold in (("", .90), ("_guard", .9025))}

    posthoc = json.loads((folder.parent / "pilot.json").read_text())[folder.name]["t90_s"]

    nav = np.loadtxt(folder / "nav.txt")
    np.testing.assert_array_equal(nav[:, :9], obs)
    groups = readings[:3*len(times)].reshape(-1, 3, 480)
    centers = np.where(np.isfinite(groups).all(axis=1), groups[:, 1], np.nan)
    truth = coverage(pose(nav, stamps[1:3*len(times):3], True), centers)
    actual = t90(times, truth)
    estimates = {}
    for name, stop in stops.items():
        estimates[name] = dict(stop_s=stop, status=classify(stop, actual),
                               posthoc_status=classify(stop, posthoc),
                               physical_at_stop=None if stop is None else
                               float(truth[np.searchsorted(times, stop)]))
    return dict(physical_s=actual, posthoc_s=posthoc, estimates=estimates,
                dr_final=float(dr[-1]), slam_final=float(slam[-1]), physical_final=float(truth[-1]))


def replay(root):
    result = {}
    for trial in ("integrated", "outer", "center"):
        result[trial] = {policy: compare(root / trial / policy)
                         for policy in ("fixed", "adaptive")}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(replay(parser.parse_args().root), indent=2, allow_nan=False))
