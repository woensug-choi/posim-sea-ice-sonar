"""Post-solve trajectory errors grouped by observed reference morphology."""

import numpy as np


def _classify(points, depth):
    low, high = np.percentile(depth, [5, 95])
    span = high - low
    if span <= .30:
        return "flat", None
    core = depth >= low + .75 * span
    if span < 1 or core.sum() < 2:
        return "mixed", None

    variance, axes = np.linalg.eigh(np.cov(points[core].T))
    along, across = (points @ axes[:, ::-1]).T
    length = np.diff(np.percentile(along[core], [5, 95]))[0]
    if variance[1] < 4 * variance[0] or length < 15:
        return "mixed", None
    median = np.median(depth[core])
    for flank in (across < across[core].min(), across > across[core].max()):
        if not flank.any() or median - np.median(depth[flank]) < .5:
            return "mixed", None
    return "ridge", axes[:, ::-1]


def _summary(windows, ridge):
    samples = sum(len(errors) for errors, _ in windows)
    result = dict(segments=len(windows), samples=samples,
                  zero_edge_segments=sum(int(not linked) for _, linked in windows))
    if samples:
        # Sample x estimator (DR, SLAM) x component.
        mse = np.mean(np.concatenate([e for e, _ in windows]) ** 2, axis=0)
    for i, name in enumerate(("dr", "slam")):
        stats = dict(xy_rmse_m=float(np.sqrt(mse[i].sum())) if samples else None)
        if ridge:
            for j, key in enumerate(("along_rmse_m", "perpendicular_rmse_m")):
                stats[key] = float(np.sqrt(mse[i, j])) if samples else None
        result[name] = stats
    return result


def evaluate(x, y, ref, t, line, actual, xy, corrected, real_offsets, edges, size=30):
    """Score paired ping positions in disjoint square windows on cardinal legs."""
    from reconstruct import cells

    dx, dy = np.gradient(x), np.gradient(y)
    linked = np.zeros(len(t), bool)
    if len(edges):
        linked[edges[:, :2].astype(int)] = True
    groups = {"flat": [], "ridge": []}
    counts = dict(dropped=0, partial=0, mixed=0)
    for lane in np.unique(line[line >= 0]):
        rows = np.flatnonzero(line == lane)
        path = actual[rows]
        cross = np.argmin(abs(path[-1] - path[0]))
        arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        full = int(arc[-1] // size)
        stops = np.searchsorted(arc, size * np.arange(full + 1))
        if arc[-1] > size * full or not full:
            counts["partial"] += 1
        else:
            stops[-1] = len(rows)  # Include the exact terminal ping once.
        for start, stop in zip(stops, stops[1:]):
            ids = rows[start:stop]
            offsets = real_offsets[ids]
            hits = (actual[ids, None] + offsets)[abs(offsets[..., cross]) <= size/2]
            idx = cells(x, y, hits)
            idx, n = np.unique(idx[idx >= 0], return_counts=True)
            depth = ref.ravel()[idx]
            valid = (n >= 2) & (depth >= 0) & (depth <= 18)
            r, c = np.divmod(idx[valid], len(x))
            if (dx[c] * dy[r]).sum() < .70 * size**2:
                counts["dropped"] += 1
                continue
            kind, axes = _classify(np.column_stack((x[c], y[r])), depth[valid])
            if kind == "mixed":
                counts["mixed"] += 1
                continue
            errors = np.stack((xy[ids], corrected[ids]), axis=1) - actual[ids, None]
            if axes is not None:
                errors = errors @ axes
            groups[kind].append((errors, linked[ids].any()))
    return dict(counts, **{k: _summary(v, k == "ridge") for k, v in groups.items()})
