"""Group three pings per swath, run offline SLAM, and score without alignment."""
import argparse
import json
from pathlib import Path

import numpy as np

from scene import DATES, MOUNT, source
from slam import solve
from sonar import RATE, THETA, native, navigation, pose, rays, terrain, trace

FIG5_EXTENT = (-330, 350, -320, 320)


def field_frame(xy, date):
    if date == DATES[0]:
        return np.stack((-xy[..., 1], xy[..., 0]), axis=-1)
    return xy


def measured_surface(x, y, valid, points):
    """True only inside triangles with three measured vertices, in scene axes."""
    px, py = points[..., 0], points[..., 1]
    i = np.searchsorted(x, px) - 1
    j = np.searchsorted(y, py) - 1
    inside = (i >= 0) & (i+1 < len(x)) & (j >= 0) & (j+1 < len(y))
    i, j = i.clip(0, len(x)-2), j.clip(0, len(y)-2)
    # Each quad is split along its upper-left to lower-right diagonal.
    u = (px-x[i])/(x[i+1]-x[i])
    v = (py-y[j])/(y[j+1]-y[j])
    return inside & valid[j+1, i] & valid[j, i+1] & np.where(u+v <= 1, valid[j, i], valid[j+1, i+1])


def observe(folder, data, date, nav, noisy):
    # Only the simulator has access to the reference surface and truth poses.
    if (folder / "cloud.bin").exists():
        stamp, readings = native(folder)
        surface = None
    else:
        surface = terrain(data, date)
        stamp = np.arange(nav[0, 0] - .01, nav[-1, 0] - .01, 1/RATE)
    gaps = np.diff(np.r_[nav[0, 0]-.01, stamp, nav[-1, 0]])
    if len(stamp) < 3 or gaps.min() < -.1 or gaps.max() > .5:
        raise ValueError("Sonar clock mismatch or gap over half a second")
    x, y, z = source(data, date)
    valid = (z >= 0) & (z <= 18)
    n = len(stamp) // 3
    ranges = np.empty((n, 480), "f")
    centers = np.empty_like(ranges)
    rng = np.random.default_rng(971872)
    for start in range(0, n, 256):
        rows = slice(3*start, min(3*n, 3*(start+256)))
        poses = pose(nav, stamp[rows], True)
        raw = readings[rows] if surface is None else trace(surface, poses)
        # Save provenance for the evaluator before applying any noise. The
        # estimator receives all returns, including those over filled holes.
        origins, directions = rays(poses)
        hit = origins[:, None, :2] + directions[:, :, :2] * raw[:, :, None]
        support = measured_surface(x, y, valid, hit).reshape(-1, 3, 480).all(axis=1)
        centers[start:start+256] = np.where(support, raw[1::3], np.nan)
        if noisy:
            raw = raw + rng.normal(0, .05, raw.shape)
            raw[rng.random(raw.shape) < .1] = np.nan
        # A group needs three measured ranges. Keep unsupported beams missing.
        ranges[start:start+256] = raw.reshape(-1, 3, 480).mean(axis=1)
    centers[~np.isfinite(ranges)] = np.nan
    return stamp[1:3*n:3], ranges, centers


def project(poses, ranges, date):
    offsets = np.empty((len(poses), 480, 2), "f")
    draft = np.empty_like(ranges)
    for start in range(0, len(poses), 512):
        rows = slice(start, start+512)
        origins, direction = rays(poses[rows])
        hit = direction * ranges[rows, :, None]
        offsets[rows] = field_frame(hit[:, :, :2] +
                                   (origins[:, :2]-poses[rows, :2])[:, None], date)
        draft[rows] = -origins[:, 2, None] - hit[:, :, 2]
    return field_frame(poses[:, :2], date), offsets, draft


def cells(x, y, points):
    # Native axes are irregular. Include only returns inside outer cell edges.
    col, row = [np.searchsorted((a[:-1]+a[1:])*.5, p)
                for a, p in zip((x, y), points.T)]
    valid = np.isfinite(points).all(axis=1)
    for axis, p in zip((x, y), points.T):
        valid &= (p >= 1.5*axis[0]-.5*axis[1]) & (p < 1.5*axis[-1]-.5*axis[-2])
    return np.where(valid, row*len(x)+col, -1)


def survey_extent(actual, corrected, offsets, draft, real_offsets):
    """Bin the full estimated swath independently of the destination field mask."""
    left, right, bottom, top = FIG5_EXTENT
    x = np.arange(left+.25, right, .5)
    y = np.arange(bottom+.25, top, .5)
    count, supported = np.zeros((2, len(x)*len(y)), dtype=np.uint32)
    total = np.zeros(count.size)
    low, high = np.full((2, 2), np.inf), np.full((2, 2), -np.inf)
    outside = 0
    for start in range(0, len(draft), 512):
        rows = slice(start, start+512)
        estimate = (corrected[rows, None]+offsets[rows]).reshape(-1, 2)
        idx = cells(x, y, estimate)
        inside = idx >= 0
        outside += int(np.count_nonzero(~inside & np.isfinite(draft[rows].ravel())))
        np.add.at(count, idx[inside], 1)
        np.add.at(total, idx[inside], draft[rows].ravel()[inside])
        # Flag extended terrain only after binning. Compare the spans of the
        # same physical returns before clipping either path to the figure.
        truth = (actual[rows, None]+real_offsets[rows]).reshape(-1, 2)
        valid = np.isfinite(truth).all(axis=1)
        np.add.at(supported, idx[inside & valid], 1)
        if valid.any():
            for j, points in enumerate((truth[valid], estimate[valid])):
                low[j] = np.minimum(low[j], points.min(axis=0))
                high[j] = np.maximum(high[j], points.max(axis=0))
    shape = (len(y), len(x))
    mean = np.divide(total, count, out=np.full_like(total, np.nan), where=count >= 2)
    extended = (count >= 2) & (supported < 2)
    spans = high-low
    stats = dict(outside_plot_beams=outside, extension_cells=int(extended.sum()),
                 true_span_m=spans[0].tolist(), estimated_span_m=spans[1].tolist())
    return mean.reshape(shape), extended.reshape(shape), stats


def maps(field, positions, offsets, draft, real_offsets, real_draft):
    x, y, ref = field["x"], field["y"], field["draft"]
    mask = (ref >= 0) & (ref <= 18)
    count = np.zeros((3, ref.size), dtype=np.uint32)
    total = np.zeros((3, ref.size))
    for start in range(0, len(draft), 512):
        rows = slice(start, start+512)
        true_hit = positions[0][rows, None] + real_offsets[rows]
        actual = cells(x, y, true_hit.reshape(-1, 2))
        eligible = (actual >= 0) & mask.ravel()[actual]
        for i, xy in enumerate(positions):
            idx = actual if i == 0 else cells(x, y, (xy[rows, None]+offsets[rows]).reshape(-1, 2))
            select = eligible & (idx >= 0)
            values = (real_draft if i == 0 else draft)[rows].ravel()[select]
            np.add.at(count[i], idx[select], 1)
            np.add.at(total[i], idx[select], values)
    supported = (count >= 2) & mask.ravel()
    means = np.divide(total, count, out=np.full_like(total, np.nan), where=supported)
    return means.reshape((3, *ref.shape)), mask


def footprints(x, y, area, actual, offsets, line, elapsed):
    """Measure adjacent survey strips separately. Include turns in total coverage."""
    weights = area.ravel()
    count = np.zeros(weights.size, int)
    previous = None
    overlap, progress = [], []
    edges = np.r_[0, np.flatnonzero(np.diff(line)) + 1, len(line)]
    for start, stop in zip(edges, edges[1:]):
        hits = actual[start:stop, None] + offsets[start:stop]
        idx = cells(x, y, hits.reshape(-1, 2))
        local = np.bincount(idx[idx >= 0], minlength=count.size)
        count += local
        if line[start] < 0:
            continue
        strip = local >= 2
        if previous is not None:
            total = weights[previous].sum() + weights[strip].sum()
            if total:
                overlap.append(float(2*weights[previous & strip].sum()/total))
        previous = strip
        progress.append([float(elapsed[stop-1]), float(weights[count >= 2].sum()/weights.sum())])
    return dict(adjacent_overlap=overlap, area_fraction_by_lane_end=progress)


def errors(delta):
    return dict(n=len(delta), bias_m=float(delta.mean()), mae_m=float(abs(delta).mean()),
                rmse_m=float(np.sqrt(np.mean(delta**2))), p95_m=float(np.percentile(abs(delta), 95)))


def rmse(xy):
    return float(np.sqrt(np.mean(np.sum(xy**2, axis=1))))


def score(ref, mask, images, positions, edges):
    actual, xy, corrected = positions
    common = np.isfinite(images).all(axis=0)
    stats = dict(eligible=int(mask.sum()), common=int(common.sum()), closures=len(edges))
    if len(edges):
        i, j = edges[:, :2].astype(int).T
        needed = (actual-xy)[j]-(actual-xy)[i]
        delta = np.linalg.norm(edges[:, 2:4]-needed, axis=1)
        stats.update(bad_over_50cm=int((delta > .5).sum()), closure_median_m=float(np.median(delta)))
    for key, img, path in zip(("truth", "dr", "slam"), images, positions):
        valid = np.isfinite(img) & mask
        diff = img - ref
        stats[key] = dict(xy_rmse_m=rmse(path-actual), coverage=float(valid.sum()/mask.sum()),
                          within_25cm=float((valid & (abs(diff) <= .25)).sum()/mask.sum()),
                          observed=errors(diff[valid]), common=errors(diff[common]))
        for name, region in [("thin", ref < 1), ("deep", ref >= 4)]:
            region = mask & region
            if (region & valid).any():
                stats[key][name] = dict(coverage=float(valid[region].mean()),
                                        **errors(diff[valid & region]))
    return stats


def reconstruct(data, folder, date, noisy, check=False, central=False):
    nav, duration = navigation(folder, date, short=check)
    t, ranges, centers = observe(folder, data, date, nav, noisy)
    if central:
        # At 18 m clearance, a 23 m separation gives about 30% nominal overlap.
        # Keep the original angles and stamps, censoring the same beams in both paths.
        outer = abs(THETA) > np.deg2rad(42.5)
        ranges[:, outer] = centers[:, outer] = np.nan
    line = nav[np.searchsorted(nav[:, 0]-.01, t).clip(max=len(nav)-1), 7].astype(int)
    legs = 2 if check else 25
    sensor = pose(nav, t, False)
    xy, offsets, draft = project(sensor, ranges, date)
    if not all(np.isfinite(draft[line == i]).any() for i in range(legs)):
        raise ValueError("At least one survey lane has no sonar returns")
    corrected, edges = solve(xy, line, offsets, draft)

    # Evaluation begins here. The graph has no access to the field or true pose.
    truth = pose(nav, t, True)
    actual, real_offsets, real_draft = project(truth, centers, date)
    positions = actual, xy, corrected
    field = np.load(data / (date + ".npz"))
    images, mask = maps(field, positions, offsets, draft, real_offsets, real_draft)
    summary = score(field["draft"], mask, images, positions, edges)
    area = np.outer(np.gradient(field["y"]), np.gradient(field["x"]))
    summary["eligible_m2"] = float(area[mask].sum())
    summary.update(footprints(field["x"], field["y"], area*mask, actual, real_offsets,
                              line, t-nav[0, 0]+.01))
    for key, image in zip(("truth", "dr", "slam"), images):
        summary[key]["area_m2"] = float(area[np.isfinite(image)].sum())
    i, j = edges[:, :2].astype(int).T
    summary.update(date=date, noisy=noisy, central=central, duration_s=duration-nav[0, 0]+.01,
                   adjacent_closures=int((abs(line[i]-line[j]) == 1).sum()),
                   start_clock_s=nav[0, 0]-.01, legs=legs, groups=len(t),
                   max_group_gap_s=float(np.diff(t).max()), eligible_beams=int(np.isfinite(centers).sum()),
                   pings_used=3*len(t), valid_beams=int(np.isfinite(ranges).sum()),
                   source="native" if (folder / "cloud.bin").exists() else "embree",
                   route_m=float(np.linalg.norm(np.diff(actual, axis=0), axis=1).sum()),
                   z_rmse_m=float(np.sqrt(np.mean((sensor[:, 2]-truth[:, 2])**2))),
                   bumper_depth_m=float(-.19-truth[:, 2].mean()),
                   sonar_depth_m=float(np.mean(-truth[:, 2] -
                                       MOUNT*np.cos(truth[:, 3])*np.cos(truth[:, 4]))),
                   end_error_m=float(np.linalg.norm(actual[-1]-xy[-1])))
    suffix = "_central" if central else "_noisy" if noisy else ""
    if not suffix:
        from regions import evaluate
        samples = (field["x"], field["y"], field["draft"], t, line, actual, xy,
                   corrected, real_offsets, edges)
        summary["regions"] = evaluate(*samples)
        summary["flat_10m"] = evaluate(*samples, size=10)["flat"]
        survey, extended, summary["extent"] = survey_extent(
            actual, corrected, offsets, draft, real_offsets)
        np.savez(folder / "extent.npz", survey=survey, extended=extended)
    np.savez(folder / f"map{suffix}.npz", t=t, xy=xy, actual=actual, corrected=corrected,
             edges=edges, line=line, truth=images[0], dr=images[1], slam=images[2])
    report = json.dumps(summary, indent=2, allow_nan=False)
    (folder / f"score{suffix}.json").write_text(report + "\n")
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("date", choices=DATES)
    sensitivity = parser.add_mutually_exclusive_group()
    sensitivity.add_argument("--noisy", action="store_true")
    sensitivity.add_argument("--central", action="store_true", help="use only the central 85 degrees")
    parser.add_argument("--check", action="store_true", help="score short native validation lanes")
    reconstruct(**vars(parser.parse_args()))
