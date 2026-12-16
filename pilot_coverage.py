"""Report May pilot coverage by reference morphology at the scoring budget."""
import argparse
import json
from pathlib import Path

import numpy as np

from pilot_score import BUDGET, DATE, check_starts, route
from reconstruct import cells, observe, project
from regions import _classify
from sonar import PACKET, pose


def covered_cells(ids, valid):
    counts = np.bincount(ids[ids >= 0], minlength=valid.size)
    return (counts.reshape(valid.shape) >= 2) & valid


def support(indices, line, valid):
    lanes = np.zeros(valid.shape, int)
    for lane in np.unique(line[line >= 0]):
        lanes += covered_cells(indices[line == lane], valid)
    return covered_cells(indices, valid), lanes >= 2


def tiles(x, y, draft, valid, size):
    """Yield reference cell indices for qualified tiles, including the outer edge."""
    r, c = np.nonzero(valid)
    tx = np.minimum((x[c]+60)//size, 120//size-1)
    ty = np.minimum((y[r]+60)//size, 120//size-1)
    area = np.gradient(x)[c] * np.gradient(y)[r]
    tile = ty*(120//size) + tx
    for key in np.unique(tile):
        select = tile == key
        weights = area[select]
        if weights.sum() < .70 * size**2:
            continue
        rows, cols = r[select], c[select]
        points = np.column_stack((x[cols], y[rows]))
        kind, _ = _classify(points, draft[rows, cols])
        yield kind, (rows, cols), weights


def summary(windows, covered, multi):
    eligible = gap = overlap = 0.
    for idx, weights in windows:
        eligible += float(weights.sum())
        gap += float(weights[~covered[idx]].sum())
        overlap += float(weights[multi[idx]].sum())
    return dict(tiles=len(windows), eligible_m2=eligible, gap_m2=gap,
                gap_fraction=gap/eligible if eligible else None,
                multi_lane_m2=overlap, multi_lane_fraction=overlap/eligible if eligible else None)


def evaluate(data, folder, x, y, valid, roi, groups):
    nav, _, _ = route(folder)
    stamp = np.memmap(folder / "cloud.bin", dtype=PACKET, mode="r")["t"]
    completed = stamp[2::3] - (nav[0, 0]-.01)
    t, _, centers = observe(folder, data, DATE, nav, False)
    n = int(np.searchsorted(completed, BUDGET, side="right"))
    t = t[:n]
    line = nav[np.searchsorted(nav[:, 0]-.01, t).clip(max=len(nav)-1), 7].astype(int)
    actual, hits, _ = project(pose(nav, t, True), centers[:n], DATE)
    indices = cells(x, y, (actual[:, None]+hits).reshape(-1, 2)).reshape(n, -1)
    covered, multi = support(indices, line, valid)
    with np.load(folder / "pilot.npz") as saved:
        np.testing.assert_array_equal(covered[roi], saved["coverage"][roi])
    report = {name: summary(windows, covered, multi) for name, windows in groups.items()}
    if (folder / "from-hole.txt").exists():
        entry = nav[nav[:, 7] == 0, 0][0] - nav[0, 0]
        k = np.searchsorted(completed, entry, side="right")
        before = covered_cells(indices[:k], valid)
        after = covered_cells(indices[k:], valid)
        area = np.outer(np.gradient(y), np.gradient(x))
        report["approach"] = dict(observed_m2=float(area[before].sum()),
                                  reobserved_m2=float(area[before & after].sum()),
                                  lost_without_approach_m2=float(area[covered & ~after].sum()))
    return report


def compare(data, pilot):
    check_starts(pilot / "fixed", pilot / "adaptive")
    with np.load(data / (DATE + ".npz")) as field:
        x, y, draft = field["x"], field["y"], field["draft"]
    roi = (abs(x) <= 60) & (abs(y[:, None]) <= 60)
    valid = roi & (draft >= 0) & (draft <= 18)
    groups = {key: [] for key in ("overall", "flat", "mixed", "ridge")}
    for kind, idx, weights in tiles(x, y, draft, valid, 30):
        groups[kind].append((idx, weights))
        groups["overall"].append((idx, weights))
    groups["supplementary_flat_10m"] = [
        (idx, weights) for kind, idx, weights in tiles(x, y, draft, valid, 10)
        if kind == "flat"]
    return {name: evaluate(data, pilot / name, x, y, valid, roi, groups)
            for name in ("fixed", "adaptive")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("pilot", type=Path)
    print(json.dumps(compare(**vars(parser.parse_args())), indent=2, allow_nan=False))
