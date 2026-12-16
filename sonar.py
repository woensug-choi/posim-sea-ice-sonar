"""Replay a rigid upward fan at the simulated pose or read POSIM point clouds."""
import argparse
import json
from pathlib import Path

import numpy as np
from embreex.mesh_construction import TriangleMesh
from embreex.rtcore_scene import EmbreeScene
from scipy.spatial.transform import Rotation

from scene import DATES, MOUNT, grid

THETA = np.linspace(-np.pi/3, np.pi/3, 480)
FAN = np.column_stack((np.zeros(480), np.sin(THETA), np.cos(THETA))).astype("f")
PACKET = np.dtype([("t", "<f8"), ("points", "<f4", (480, 3))])
RATE = 9.37


def terrain(data, date):
    x, y, z = grid(data, date)
    vertices = np.stack([*np.meshgrid(x, y), -z], axis=2).reshape(-1, 3).astype("f")
    n = len(x)
    k = np.arange(z.size, dtype="i").reshape(z.shape)[:-1, :-1].ravel()
    faces = np.column_stack((k, k+n, k+1, k+n, k+n+1, k+1)).reshape(-1, 3)
    scene = EmbreeScene()
    TriangleMesh(scene, vertices, faces)
    return scene


def pose(nav, t, truth):
    # PreUpdate records the state before the 10 ms physics tick.
    cols = range(9, 15) if truth else range(1, 7)
    return np.column_stack([np.interp(t, nav[:, 0] - .01, nav[:, j]) for j in cols])


def rays(poses):
    rotation = Rotation.from_euler("xyz", poses[:, 3:]).as_matrix().astype("f")
    origins = poses[:, :3] + MOUNT * rotation[:, :, 2]
    return origins, FAN @ rotation.transpose(0, 2, 1)


def trace(scene, poses):
    origins, directions = rays(poses)
    distances = scene.run(np.repeat(origins.astype("f"), len(FAN), axis=0),
                          directions.reshape(-1, 3), query="DISTANCE").reshape(-1, len(FAN))
    distances[(distances < .1) | (distances > 70)] = np.nan
    return distances


def native(folder):
    packets = np.fromfile(folder / "cloud.bin", dtype=PACKET)
    t, points = packets["t"], packets["points"]
    if not len(t) or np.any(np.diff(t) <= 0) or len(packets)*PACKET.itemsize != (folder / "cloud.bin").stat().st_size:
        raise ValueError("Missing, partial or out-of-order sonar records")
    ranges = np.linalg.norm(points, axis=2)
    valid = (ranges >= .1) & (ranges <= 70)
    if not valid.any():
        raise ValueError("No valid sonar returns")
    unit = points[valid] / ranges[valid, None]
    np.testing.assert_allclose(unit, FAN[np.nonzero(valid)[1]][:, [2, 1, 0]], atol=3e-5)
    return t, np.where(valid, ranges, np.nan)


def compare(native_ranges, expected):
    common = np.isfinite(native_ranges) & np.isfinite(expected)
    diff = (native_ranges - expected)[common]
    return dict(samples=diff.size, hit_agreement=float(np.mean(np.isfinite(native_ranges) ==
                                                              np.isfinite(expected))),
                bias_m=float(np.mean(diff)), abs_p50_m=float(np.median(abs(diff))),
                abs_p95_m=float(np.percentile(abs(diff), 95)),
                over_50cm=float(np.mean(abs(diff) > .5)))


def check(data, folder, date):
    nav = np.loadtxt(folder / "nav.txt")
    t, measured = native(folder)
    duration = float((folder / "complete.txt").read_text())
    if t[-1] > duration + .1 or len(t) < 3:
        raise ValueError("Sonar and navigation clocks do not match")
    poses = pose(nav, t, True)
    if date == "plate":
        origin, direction = rays(poses)
        # Intersect the two known boxes, including the vertical keel sides.
        distance = (-2 - origin[:, 2, None]) / direction[:, :, 2]
        with np.errstate(divide="ignore"):
            a = ([-3, 4, -4] - origin[:, None]) / direction
            b = ([3, 8, -2] - origin[:, None]) / direction
        near = np.minimum(a, b).max(axis=2)
        far = np.maximum(a, b).min(axis=2)
        expected = np.where((near < far) & (near > 0), near, distance)
    else:
        expected = trace(terrain(data, date), poses)
    outer = abs(THETA) > np.pi/4
    metrics = dict(duration_s=duration, pings=len(t), capture_ratio=len(t)/(duration*RATE),
                   max_gap_s=float(np.diff(np.r_[0, t, duration]).max()),
                   returned=float(np.isfinite(measured).mean()), all=compare(measured, expected),
                   central=compare(measured[:, ~outer], expected[:, ~outer]),
                   outer=compare(measured[:, outer], expected[:, outer]))
    print(json.dumps(metrics, indent=2, allow_nan=False))
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("date", choices=(*DATES, "plate"))
    result = check(**vars(parser.parse_args()))["all"]
    if result["hit_agreement"] < .99 or result["abs_p50_m"] > .05 or result["abs_p95_m"] > .25:
        raise SystemExit("Native geometry comparison outside target")
