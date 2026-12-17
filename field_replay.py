"""Replay MOSAiC telemetry to measure gridding loss. No navigation ground truth.

Anhaus et al., PANGAEA.971872, .952745, .952713, .951728 and .951696 (CC BY 4.0).
Additional HR surveys use .952721, .952782, .951704 and .951763.
The January high-resolution and standard products are from the same survey.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import distance_transform_edt

from fetch import FILES, _fetch
from field_track import SURVEYS, telemetry
from reconstruct import cells, errors, measured_surface
from sonar import RATE, mesh, rays, trace


JAN = ("952713", "2020-01-28", "06:48", "10:56",
       "cb84fa7505ffae1aa5c59a03b5a6e5d5d1175c5365bd586c14fc83ea8578eb9f")
STANDARD = ("PS122_2_22_45_20200128_ROV_MULTIBEAM_v1_new.tab",
            "12561b494c2490707d30aaff9d86861c284d4e8e2187bfc7d449a2721d4482c3")
HR = ("PS122_2_22_45_20200128_ROV_MULTIBEAM_v1_HR_new.tab",
      "f381495c109c441e4716f2b1154b11dbd33abde6b360bee06470376dc4eeb0f0")
FEB = ("952721", "2020-02-25", "10:40", "13:36",
       "0c70f446f31b19eb8023f3a47cba5355c147eb129cc9cbc6a769d2f681a6b032")
SEP = ("952782", "2020-09-10", "04:50", "11:00",
       "f796dc49a92cf5c519a621afb0d98a9e254632dd6a6815e32d85186bdef43e75")
HOLDOUT = {
    FEB: ("PS122_3_29_14_20200225_ROV_MULTIBEAM_v2_HR_new.tab",
          "864c86d5a90455b450005818bab0779227e39bd3e7662dabfc3ee7fc8d092f8b"),
    SEP: ("PS122_5_61_156_20200910_ROV_MULTIBEAM_v1_HR_new.tab",
          "f360f0cb922d298306bfb50c2f43682da12300afe3104be6a1dd38744f4fa7ea"),
}
ALTIMETER = {
    FEB[1]: ("951704", "208afd7c0706d8ae2edee9bb75a1aa5b61d979dd67f761f784bb826dbbfd65b1"),
    SEP[1]: ("951763", "329a0404f89a1114d5e00f4bd69751ebc6225549864b794bbe126c46bff267ad"),
    "2020-01-28": ("951696", "e64217b5a0108f2d7c71a12bf50988e02d96ec42bf4d726d129da1906a93ee6d"),
    "2020-05-05": ("951728", "35a1e298b464728b7e9048a824fe61a952ea0d36ac460b854265739b242de554"),
}


def product(data, file):
    name, sha = file
    path = _fetch(data / name, f"https://download.pangaea.de/dataset/971872/files/{name}", sha)
    rx, ry, values = np.loadtxt(path, skiprows=1).T
    x, i = np.unique(rx, return_inverse=True)
    y, j = np.unique(ry, return_inverse=True)
    z = np.full((len(y), len(x)), np.nan)
    if file == HOLDOUT[SEP]:
        # This release repeats some XY coordinates up to four times.
        idx = j*len(x)+i
        counts = np.bincount(idx, minlength=z.size)
        total = np.bincount(idx, weights=values, minlength=z.size)
        np.divide(total, counts, out=z.ravel(), where=counts > 0)
        if not np.isfinite(values).all():
            raise ValueError("Missing September values")
    else:
        z[j, i] = values
    if file != HOLDOUT[SEP] and np.isfinite(z).sum() != len(values):
        raise ValueError("Missing values or duplicate positions")
    z[(z < 0) | (z > 18)] = np.nan
    return x, y, z


def segments(t, selected):
    idx = np.flatnonzero(selected)
    for group in np.split(idx, np.flatnonzero(np.diff(t[idx]) != np.timedelta64(1, "s"))+1):
        if len(group) >= 2:
            yield group


def ping_poses(t, track, selected, half_window):
    """Course from centered chords of filtered fixes. Never cross a gap or bad fix."""
    groups = []
    for group in segments(t, selected):
        a = track[group]
        i = np.arange(len(a))
        chord = a[np.minimum(i+half_window, i[-1]), :2] - a[np.maximum(i-half_window, 0), :2]
        moving = np.flatnonzero(np.linalg.norm(chord, axis=1) > 1e-6)
        if not len(moving):
            continue
        yaw = np.interp(i, moving, np.unwrap(np.arctan2(chord[moving, 1], chord[moving, 0])))
        stamps = np.arange(0, i[-1], 1/RATE)
        stamps = stamps[:len(stamps)//3*3]
        groups.append(np.column_stack([np.interp(stamps, i, col) for col in np.c_[a, yaw].T]))
    if not groups:
        raise ValueError("No contiguous moving survey intervals")
    return np.vstack(groups), len(groups)


def half_metre(surface):
    """Average valid HR nodes in fixed 0.5 m bins anchored at the origin."""
    x, y, z = surface
    axes = [np.arange(np.floor(a.min()*2), np.floor(a.max()*2)+1)/2+.25 for a in (x, y)]
    row, col = np.nonzero(np.isfinite(z))
    idx = cells(*axes, np.c_[x[col], y[row]])
    shape = (len(axes[1]), len(axes[0]))
    count = np.bincount(idx, minlength=np.prod(shape))
    total = np.bincount(idx, z[row, col], minlength=count.size)
    return *axes, np.divide(total, count, out=np.full(count.size, np.nan), where=count > 0).reshape(shape)


def triplet_votes(idx, draft):
    """One vote per triplet, beam and cell. Invalid indices never vote."""
    for k in range(3):
        current = idx[:, k]
        take = (current >= 0) & (current[:, None] != idx[:, :k]).all(axis=1)
        same = current[:, None] == idx
        yield current[take], np.where(same, draft, 0.).sum(axis=1)[take] / same.sum(axis=1)[take]


def observe(surface, target, poses, legacy=False):
    x, y, z = surface
    valid = np.isfinite(z)
    nearest = distance_transform_edt(~valid, return_distances=False, return_indices=True)
    scene = mesh(x, y, z[tuple(nearest)])
    tx, ty, ref = target
    count = np.zeros(ref.size, dtype=np.uint32)
    total = np.zeros(ref.size)
    for start in range(0, len(poses), 768):
        batch = poses[start:start+768]
        raw = trace(scene, batch)
        origins, directions = rays(batch)
        if not legacy:
            hit = origins[:, None] + directions*raw[:, :, None]
            ok = measured_surface(x, y, valid, hit[:, :, :2]).reshape(-1, 3, 480)
            ids = cells(tx, ty, hit[:, :, :2].reshape(-1, 2)).reshape(ok.shape)
            ids = np.where(ok.all(axis=1, keepdims=True), ids, -1)
            for index, value in triplet_votes(ids, -hit[:, :, 2].reshape(ok.shape)):
                np.add.at(count, index, 1)
                np.add.at(total, index, value)
            continue
        points = origins[:, None, :2] + directions[:, :, :2]*raw[:, :, None]
        ok = measured_surface(x, y, valid, points).reshape(-1, 3, 480).all(axis=1)
        avg = raw.reshape(-1, 3, 480).mean(axis=1)
        hit = origins[1::3, None] + directions[1::3]*avg[:, :, None]
        index = cells(tx, ty, hit[ok, :2])
        inside = index >= 0
        np.add.at(count, index[inside], 1)
        np.add.at(total, index[inside], -hit[ok, 2][inside])
    estimate = np.divide(total, count, out=np.full(ref.size, np.nan), where=count >= 2)
    return np.where(np.isfinite(ref), estimate.reshape(ref.shape), np.nan)


def compare(ref, estimate):
    delta = (estimate-ref)[np.isfinite(estimate) & np.isfinite(ref)]
    if not len(delta):
        return dict(n=0)
    return dict(**errors(delta), over_50cm=float(np.mean(abs(delta) > .5)))


def contrast(ref, estimate, lag):
    # RMS differences on exactly the same pairs, along both axes.
    energy = np.zeros(2)
    count = 0
    for a, b in ((ref, estimate), (ref.T, estimate.T)):
        d = np.stack([g[lag:]-g[:-lag] for g in (a, b)])
        pairs = d[:, np.isfinite(d).all(axis=0)]
        energy += np.sum(pairs**2, axis=1)
        count += pairs.shape[1]
    return dict(pairs=count, rms_m=np.sqrt(energy/count).tolist())


def paired_interval(values):
    """Resample whole 30 m blocks, keeping both estimates and all revisits paired."""
    if not len(values):
        return dict(blocks=0, delta_rmse_m=None, ci95_m=None)
    _, ids = np.unique(np.floor(values[:, :2]/30), axis=0, return_inverse=True)
    sums = np.column_stack([np.bincount(ids, weights=(v-values[:, 3])**2)
                            for v in values[:, 4:6].T])
    n = np.bincount(ids)
    delta = np.diff(np.sqrt(sums.sum(axis=0)/n.sum()))[0]
    interval = None
    if len(n) >= 2:
        draw = np.random.default_rng(971872).integers(len(n), size=(5000, len(n)))
        rms = np.sqrt(sums[draw].sum(axis=1)/n[draw].sum(axis=1)[:, None])
        interval = np.percentile(rms[:, 1]-rms[:, 0], [2.5, 97.5]).tolist()
    return dict(blocks=len(n), delta_rmse_m=float(delta), ci95_m=interval)


def altimeter(data, day, window, depth, target, estimate, t, selected):
    child, sha = ALTIMETER[day]
    path = _fetch(data / f"{child}.tab", f"https://doi.pangaea.de/10.1594/PANGAEA.{child}?format=textfile", sha)
    rows = np.loadtxt(path.read_text().split("*/\n")[1].splitlines()[1:], dtype=str, delimiter="\t")
    times = rows[:, 0].astype("datetime64[s]")
    x, y, q, z, distance, draft = rows[:, 2:].astype(float).T
    inside = (times >= window[0]) & (times <= window[1])
    good = inside & (q <= 2) & (abs(z-depth) <= 3) & (distance >= .1) & (distance <= 10)
    tx, ty, ref = target
    idx = cells(tx, ty, np.c_[x, y])
    use = good & np.isin(times, t[selected]) & (idx >= 0) & np.isfinite(estimate.ravel()[idx])
    values = np.c_[x, y, z, draft, ref.ravel()[idx], estimate.ravel()[idx]][use]
    return dict(rows=len(x), window=int(inside.sum()), eligible=int(good.sum()),
                central_eligible=int((good & (abs(x) <= 60) & (abs(y) <= 60)).sum()),
                unique_cells=len(np.unique(idx[use])), paired_rows=len(values),
                paired=paired_interval(values),
                field_vs_alt=compare(values[:, 3], values[:, 4]),
                replay_vs_alt=compare(values[:, 3], values[:, 5])), values


def replay(data, output, survey, half_window=5, legacy=False, deep_mode=False):
    child, day, start, end, sha = survey
    jan = survey == JAN
    if survey not in (SURVEYS[1], JAN, *HOLDOUT):
        raise ValueError("No multibeam product for this survey")
    depth = 20 if survey == SURVEYS[1] else 10
    if deep_mode:
        depth = {FEB: 18, SEP: 15}[survey]
    window = [np.datetime64(day+"T"+s) for s in (start, end)]
    _, t, x, y, z, q = telemetry(data, child, sha)
    # Use published roll and pitch as XYZ angles in the Heavy proxy frame.
    rows = (data / f"{child}.tab").read_text().split("*/\n")[1].splitlines()[1:]
    stamps, roll, pitch = np.loadtxt(rows, dtype=str, usecols=(0, 8, 9)).T
    _, i, n = np.unique(stamps, return_index=True, return_counts=True)
    angles = np.deg2rad(np.add.reduceat(np.c_[roll, pitch].astype(float), i, axis=0)/n[:, None])
    track = np.c_[x, y, -z-.19, angles]
    within = (t >= window[0]) & (t <= window[1])
    selected = within & (abs(z-depth) <= 3) & np.isin(q, [1, 2] if legacy else [1, 2, 3])
    poses, groups = ping_poses(t, track, selected, half_window)
    if survey in HOLDOUT:
        surface = product(data, HOLDOUT[survey])
        target = half_metre(surface)
    else:
        target = product(data, STANDARD if jan else FILES["20200505"])
        surface = product(data, HR) if jan else target
    estimate = observe(surface, target, poses, legacy)
    tx, ty, ref = target
    area = np.outer(np.gradient(ty), np.gradient(tx))
    field_area = float(area[np.isfinite(ref)].sum())
    mapped = float(area[np.isfinite(estimate)].sum())
    checks, pairs = altimeter(data, day, window, depth, target, estimate, t, selected)
    stats = dict(day=day, depth_band_center_m=depth, legacy=legacy, q3=int((selected & (q == 3)).sum()),
                 target="HR binned to 0.5 m" if survey in HOLDOUT else "standard",
                 half_window=half_window, window_samples=int(within.sum()),
                 selected_samples=int(selected.sum()), segments=groups, pings=len(poses),
                 field_area_m2=field_area, mapped_m2=mapped, coverage=mapped/field_area,
                 all=compare(ref, estimate), deep=compare(ref[ref >= 4], estimate[ref >= 4]),
                 structure={k: contrast(ref, estimate, k) for k in (1, 2, 4, 10)}, altimeter=checks)
    output.mkdir(exist_ok=True, parents=True)
    np.savez(output/f"{day}.npz", x=tx, y=ty, ref=ref, estimate=estimate,
             track=np.where(selected[:, None], track[:, :2], np.nan), times=t, pairs=pairs)
    (output/f"{day}.json").write_text(json.dumps(stats, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--legacy", action="store_true", help="QF1-2 and midpoint projection")
    parser.add_argument("--holdout", action="store_true", help="February and September HR surveys")
    parser.add_argument("--deep-mode", action="store_true", help="Diagnostic Feb 18 m and Sep 15 m")
    args = parser.parse_args()
    if args.deep_mode and not args.holdout:
        parser.error("--deep-mode requires --holdout")
    args.data.mkdir(exist_ok=True, parents=True)
    for survey in (HOLDOUT if args.holdout else (SURVEYS[1], JAN)):
        replay(args.data, args.output, survey, legacy=args.legacy, deep_mode=args.deep_mode)
