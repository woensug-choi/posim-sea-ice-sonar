"""Simulated two-pass sonar repeatability, no field trajectory or navigation truth."""
import hashlib
import json
from pathlib import Path
import argparse
from unittest.mock import patch

import numpy as np
from scipy.ndimage import distance_transform_edt

import slam
from reconstruct import measured_surface, project
from sonar import mesh, rays, trace, RATE
from terrain_check import tiles, summary
from field_replay import product


JULY = ("PS122_4_47_31_20200714_ROV_MULTIBEAM_v1_new.tab",
        "d826d774e933c42d93acc897ef346ef4db775c86488fb576deb7e6e478278e23")


def survey(x, y, z, plane):
    # Fill only for tracing, discard every hit on triangles touching filled nodes.
    valid = np.isfinite(z)
    surface = np.full_like(z, 2.) if plane else z[tuple(
        distance_transform_edt(~valid, return_distances=False, return_indices=True))]
    scene = mesh(x, y, surface)
    along = np.arange(-14.4, 14.4, .72/RATE)
    n = len(along)//3*3
    pose = np.zeros((2*n, 6))
    pose[:, 0] = np.r_[along[:n], along[:n][::-1]]
    pose[:, 1] = np.repeat([-11.5, 11.5], n)
    pose[:, 2] = -20.19
    pose[n:, 5] = np.pi
    raw = trace(scene, pose)
    origins, directions = rays(pose)
    points = origins[:, None, :2]+directions[:, :, :2]*raw[..., None]
    raw[~measured_surface(x, y, valid, points)] = np.nan
    return pose[1::3], raw


def trial(pose, raw, seed):
    rng = np.random.default_rng(seed)
    actual = pose[:, :2]
    line = np.repeat([0, 1], len(actual)//2)
    distance = np.linalg.norm(np.diff(actual, axis=0), axis=1)
    steps = rng.normal(size=(len(distance), 2))*.3*np.sqrt(distance[:, None]/400)
    steps[len(actual)//2-1] += rng.normal(0, .3, 2)
    estimated = pose.copy()
    estimated[1:, :2] += steps.cumsum(axis=0)
    noisy = raw + rng.normal(0, .05, raw.shape)
    noisy[rng.random(raw.shape) < .1] = np.nan
    ranges = noisy.reshape(-1, 3, 480).mean(axis=1)
    xy, offsets, draft = project(estimated, ranges, "20200714")
    with patch.object(slam, '_register', wraps=slam._register) as register:
        corrected, edges = slam.solve(xy, line, offsets, draft)
    assert register.call_count >= len(edges)
    if not len(edges):
        np.testing.assert_array_equal(xy, corrected)
    def rmse(path):
        return float(np.sqrt(np.mean(np.sum((path-actual)**2, axis=1))))
    return dict(seed=seed, attempts=register.call_count, edges=len(edges),
                returns=[int(np.isfinite(ranges[line == i]).sum()) for i in (0, 1)],
                dr_m=rmse(xy), slam_m=rmse(corrected))


def evaluate(windows, seeds):
    groups = {k: [] for k in ('flat', 'ridge', 'ideal_flat', 'ideal_ridge')}
    for entry, (x, y, z) in windows:
        kind = entry['kind']
        if kind not in ('ridge', 'flat'):
            continue
        for plane in (False, True):
            pose, raw = survey(x-entry['left_m']-15, y-entry['bottom_m']-15, z, plane)
            if plane:
                _, _, draft = project(pose, raw[1::3], "20200714")
                np.testing.assert_allclose(draft[np.isfinite(draft)], 2, atol=.0001)
            rows = groups['ideal_'+kind if plane else kind]
            for seed in seeds:
                rows.append(dict(**entry, **trial(pose, raw, seed)))
                if plane:
                    assert rows[-1]['dr_m'] == groups[kind][seed-len(seeds)]['dr_m']

    stats = {}
    for name, rows in groups.items():
        s = summary(rows)
        s['zero_edge_pairs'] = s.pop('failed')
        s['linked_pairs'] = s.pop('accepted')
        s['attempts'] = sum(row['attempts'] for row in rows)
        s['accepted_edges'] = sum(row['edges'] for row in rows)
        s['rejected_attempts'] = s['attempts']-s['accepted_edges']
        stats[name] = s
    return dict(summary=stats, trials=groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("selection", type=Path)
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    windows = list(tiles(*product(args.data, JULY)))
    plan = dict(survey=JULY[0], sha256=JULY[1], windows=[e for e, _ in windows],
                seeds=list(range(10)), script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    if args.freeze:
        with args.selection.open("x") as out:
            json.dump(plan, out, indent=2)
    elif plan != json.loads(args.selection.read_text()):
        raise ValueError("Input, code or terrain selection changed")
    else:
        print(json.dumps(evaluate(windows, plan["seeds"]), indent=2, allow_nan=False))
