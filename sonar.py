"""Replay a rigid upward fan at the simulated pose or read POSIM point clouds."""
import argparse
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import numpy as np
from scipy.spatial.transform import Rotation

from scene import DATES, MOUNT, grid, waypoints

THETA = np.linspace(-np.pi/3, np.pi/3, 480)
FAN = np.column_stack((np.zeros(480), np.sin(THETA), np.cos(THETA))).astype("f")
PACKET = np.dtype([("t", "<f8"), ("points", "<f4", (480, 3))])
RATE = 9.37


def terrain(data, date):
    return mesh(*grid(data, date))


def mesh(x, y, z):
    from embreex.mesh_construction import TriangleMesh
    from embreex.rtcore_scene import EmbreeScene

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


def navigation(folder, date, short=False):
    plan = waypoints(date, check=short and date != "plate")
    marker = folder / "from-hole.txt"
    if not marker.exists():
        return check_route(folder, date, plan)
    if (short or date != DATES[1] or marker.read_text().strip() != date
            or (folder / "current.txt").exists()):
        raise ValueError("Invalid hole launch")
    plan = np.vstack(([0, 0, -20.19, -1], plan))
    nav, finish = check_route(folder, date, plan)
    if not np.allclose(nav[0, 9:12], plan[0, :3], atol=.01, rtol=0):
        raise ValueError("Unexpected survey spawn")
    if not np.array_equal(nav[:, 7], plan[nav[:, 8].astype(int), 3]):
        raise ValueError("Inconsistent navigation lane")
    return nav, finish


def check_route(folder, date, expected):
    nav = np.loadtxt(folder / "nav.txt")
    finish = float((folder / "complete.txt").read_text())
    if nav.ndim != 2 or nav.shape[1] != 15 or not np.isfinite(nav).all() or not np.all(np.diff(nav[:, 0]) > 0):
        raise ValueError("Incomplete navigation log")
    plan = np.loadtxt(folder / "waypoints.txt")
    if plan.shape != expected.shape or not np.allclose(plan, expected, atol=1e-6, rtol=0):
        raise ValueError("Run does not match the survey plan")
    world = ET.parse(folder / "world.sdf")
    link = world.find(".//link[@name='sonar_link']")
    mount = np.fromstring(link.findtext("pose"), sep=" ") if link is not None else np.empty(0)
    if (mount.shape != (6,) or link.find("pose").get("relative_to") != "base_link"
            or not np.allclose(mount, [0, 0, MOUNT, 0, -np.pi/2, 0], atol=1e-8, rtol=0)):
        raise ValueError("Run does not match the current sonar mount")
    speed = float(world.findtext(".//plugin[@name='Guide']/speed"))
    rendered = world.find(".//plugin[@name='custom::MultibeamSonarSystem']") is not None
    if speed != (.55 if date == DATES[0] else .72) or rendered != (folder / "cloud.bin").exists():
        raise ValueError("Date or renderer does not match the run")
    # Guide writes navigation every four 10 ms ticks, but complete.txt uses
    # the default C++ stream precision (six significant digits).
    possible = {float(format(nav[-1, 0] + i/100, ".6g")) for i in range(4)}
    targets = nav[np.r_[True, np.diff(nav[:, 8]) != 0], 8]
    arrivals = re.findall(r"Guide reached waypoint (\d+) at", (folder / "sim.log").read_text())
    expected_ids = np.arange(1, len(plan))
    if (finish not in possible or not np.array_equal(targets, expected_ids)
            or not np.array_equal(np.asarray(arrivals, int), expected_ids)):
        raise ValueError("Missing waypoint or truncated trajectory")
    return nav, max(finish, nav[-1, 0])


def native(folder):
    path = folder / "cloud.bin"
    if not path.stat().st_size or path.stat().st_size % PACKET.itemsize:
        raise ValueError("Missing or partial sonar records")
    packets = np.memmap(path, dtype=PACKET, mode="r")
    t = packets["t"].copy()
    if not np.isfinite(t).all() or np.any(np.diff(t) <= 0):
        raise ValueError("Invalid sonar timestamps")
    ranges = np.empty((len(t), 480), "f")
    for start in range(0, len(t), 1024):
        rows = slice(start, start+1024)
        points = packets["points"][rows]
        r = np.linalg.norm(points, axis=2)
        valid = (r >= .1) & (r <= 70)
        unit = points[valid] / r[valid, None]
        np.testing.assert_allclose(unit, FAN[:, [2, 1, 0]][np.nonzero(valid)[1]], atol=3e-5)
        ranges[rows] = np.where(valid, r, np.nan)
    if not np.isfinite(ranges).any():
        raise ValueError("No valid sonar returns")
    return t, ranges


def plate_faces(measured, origin, direction, near, far):
    keel = (near < far) & (near > 0)
    face = keel & np.isclose(-origin[:, 2, None] - near*direction[:, :, 2], 4)
    draft = -origin[:, 2, None] - measured*direction[:, :, 2]
    result = {}
    for name, mask, depth in (("flat", ~keel, 2.), ("port_keel", face, 4.)):
        samples = draft[mask & np.isfinite(draft)]
        if len(samples) < 100 or abs(np.median(samples)-depth) > .05:
            raise ValueError(f"Missing or incorrect {name} depth")
        result[name] = dict(samples=len(samples), median_draft_m=float(np.median(samples)))
    return result


def compare(native_ranges, expected):
    common = np.isfinite(native_ranges) & np.isfinite(expected)
    diff = (native_ranges - expected)[common]
    return dict(samples=diff.size, hit_agreement=float(np.mean(np.isfinite(native_ranges) ==
                                                              np.isfinite(expected))),
                bias_m=float(np.mean(diff)), abs_p50_m=float(np.median(abs(diff))),
                abs_p95_m=float(np.percentile(abs(diff), 95)),
                over_50cm=float(np.mean(abs(diff) > .5)))


def check(data, folder, date):
    nav, finish = navigation(folder, date, short=True)
    start = nav[0, 0] - .01
    duration = finish - start
    t, measured = native(folder)
    if len(t) < 3 or t[0] < start - .1 or t[-1] > finish + .1:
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
                   max_gap_s=float(np.diff(np.r_[start, t, finish]).max()),
                   returned=float(np.isfinite(measured).mean()), all=compare(measured, expected),
                   inside_45deg=compare(measured[:, ~outer], expected[:, ~outer]),
                   outside_45deg=compare(measured[:, outer], expected[:, outer]))
    if date == "plate":
        metrics.update(plate_faces(measured, origin, direction, near, far))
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
