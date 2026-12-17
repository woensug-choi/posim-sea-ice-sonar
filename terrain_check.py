"""Paired simulated repeat passes on measured draft grids, not field navigation."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from regions import _classify
from slam import solve

SEEDS = range(10)


def tiles(x, y, z):
    # Non-overlapping full 30 m squares anchored at the field coordinate origin.
    dx, dy = np.gradient(x), np.gradient(y)
    for left in np.arange(np.ceil(x.min()/30)*30, x.max()-30, 30):
        i = np.flatnonzero((x >= left) & (x < left+30))
        for bottom in np.arange(np.ceil(y.min()/30)*30, y.max()-30, 30):
            j = np.flatnonzero((y >= bottom) & (y < bottom+30))
            depth = z[np.ix_(j, i)].copy()
            valid = (depth >= 0) & (depth <= 18)
            depth[~valid] = np.nan
            # Each measured node is sounded twice, once in each pass.
            area = (dy[j, None]*dx[i])[valid].sum()
            kind = "dropped"
            if area >= .70*900:
                r, c = np.nonzero(valid)
                kind, _ = _classify(np.column_stack((x[i[c]], y[j[r]])), depth[valid])
            yield dict(left_m=float(left), bottom_m=float(bottom), kind=kind,
                       measured_m2=float(area)), (x[i], y[j], depth)


def select(data):
    manifest, samples = {}, []
    for path in sorted(data.glob("*.npz")):
        if path.stem in ("20200505", "20200128"):
            continue
        with np.load(path) as grid:
            entries = []
            for entry, sample in tiles(grid["x"], grid["y"], grid["draft"]):
                if entry["kind"] in ("flat", "ridge"):
                    samples.append((path.stem, entry, sample))
                entries.append(entry)
            manifest[path.stem] = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                       windows=entries)
    if not manifest:
        raise ValueError("No independent grid")
    return manifest, samples


def trial(x, y, depth, seed):
    rng = np.random.default_rng(seed)
    # Reverse the second pass. Both passes span the same measured nodes.
    actual = np.column_stack((np.r_[x, x[::-1]], np.full(2*len(x), y.mean())))
    line = np.repeat([0, 1], len(x))
    offsets = np.zeros((len(line), len(y), 2))
    offsets[..., 1] = y-y.mean()
    draft = np.vstack((depth.T, depth.T[::-1]))
    draft += rng.normal(0, .02, draft.shape)
    # Anchor pass one. Inject a turnaround translation and linear return drift.
    shift = rng.normal(0, .3, 2)
    drift = rng.normal(0, .1, 2)
    xy = actual.copy()
    xy[len(x):] += shift + np.linspace(0, 1, len(x))[:, None]*drift
    corrected, edges = solve(xy, line, offsets, draft)

    def rmse(path):
        return float(np.sqrt(np.mean(np.sum((path-actual)**2, axis=1))))

    return dict(seed=seed, shift_m=shift.tolist(), drift_m=drift.tolist(),
                edges=len(edges), dr_m=rmse(xy), slam_m=rmse(corrected))


def summary(rows):
    accepted = sum(r["edges"] > 0 for r in rows)
    result = dict(pairs=len(rows), accepted=accepted, failed=len(rows)-accepted,
                  improved=sum(r["slam_m"] < r["dr_m"] for r in rows),
                  worse=sum(r["slam_m"] > r["dr_m"] for r in rows))
    for method in ("dr", "slam"):
        errors = [r[method+"_m"] for r in rows]
        result[method+"_xy_rmse_m"] = float(np.sqrt(np.mean(np.square(errors)))) if rows else None
    return result


def evaluate(samples):
    rows = dict(flat=[], ridge=[], ideal_flat=[])
    for date, entry, (x, y, depth) in samples:
        kind = entry["kind"]
        surfaces = {kind: depth}
        if kind == "ridge":
            surfaces["ideal_flat"] = np.where(np.isfinite(depth), 2., np.nan)
        for name, surface in surfaces.items():
            for seed in SEEDS:
                rows[name].append(dict(date=date, **entry, **trial(x, y, surface, seed)))
    return dict(summary={k: summary(v) for k, v in rows.items()}, trials=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("selection", type=Path)
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    manifest, samples = select(args.data)
    if args.freeze:
        with args.selection.open("x") as out:
            json.dump(manifest, out, indent=2)
    elif manifest != json.loads(args.selection.read_text()):
        raise ValueError("Input or selection changed")
    else:
        print(json.dumps(evaluate(samples), indent=2, allow_nan=False))
