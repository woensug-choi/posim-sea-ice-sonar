"""Compare sonar header cadence, vehicle travel and optional receipt clocks."""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from sonar import PACKET, RATE, pose


def percentiles(values, levels=(50, 95, 99, 100)):
    if not len(values):
        return None
    return dict(zip(["max" if p == 100 else f"p{p}" for p in levels],
                    np.percentile(values, levels).tolist()))


def receipts(path, t):
    if not path.exists():
        return dict(receive_sim_delay_s=None, sequence_holes=None,
                    warning="No timing.txt. Receive delay, wall cadence and sequence holes unknown.")
    rows = np.loadtxt(path, ndmin=2)
    if (rows.shape != (len(t), 4) or not np.isfinite(rows).all()
            or not np.allclose(rows[:, 0], t, rtol=0, atol=1e-9)):
        raise ValueError("timing.txt does not match cloud.bin")
    _, sim, wall, seq = rows.T
    if np.any(np.diff(sim) < 0) or np.any(np.diff(wall) < 0):
        raise ValueError("Receipt clocks moved backwards")
    span = wall[-1] - wall[0]
    result = dict(receive_sim_delay_s=percentiles(sim-t, (50, 95, 100)),
                  wall_span_s=span, wall_gap_s=percentiles(np.diff(wall)),
                  wall_hz=(len(t)-1)/span if span else None, sequence_holes=None)
    if len(seq) > 1 and np.all(seq >= 0) and np.all(seq == np.floor(seq)) and np.all(np.diff(seq) > 0):
        result["sequence_holes"] = int(seq[-1]-seq[0]) - (len(seq)-1)
    else:
        result["warning"] = "Sequence missing or not strictly increasing. Sequence holes unknown."
    return result


def score(folder):
    nav = np.loadtxt(folder / "nav.txt")
    if (nav.ndim != 2 or nav.shape[1] != 15 or not np.isfinite(nav).all()
            or np.any(np.diff(nav[:, 0]) <= 0)):
        raise ValueError("Invalid navigation log")
    start = nav[0, 0] - .01
    finish = max(float((folder / "complete.txt").read_text()), nav[-1, 0])
    duration = finish - start
    t = np.memmap(folder / "cloud.bin", dtype=PACKET, mode="r")["t"].copy()
    gaps = np.diff(t)
    if not np.isfinite(t).all() or np.any(gaps <= 0):
        raise ValueError("Invalid sonar timestamps")

    distance = np.linalg.norm(np.diff(nav[:, 9:11], axis=0), axis=1).sum()
    n = len(t)//3
    centers = t[1:3*n:3]
    xy = pose(nav, centers, True)[:, :2]
    line = nav[np.searchsorted(nav[:, 0]-.01, centers).clip(max=len(nav)-1), 7]
    straight = (line[:-1] >= 0) & (np.diff(line) == 0)
    spacing = np.linalg.norm(np.diff(xy, axis=0), axis=1)[straight]
    return dict(raySkips=int(ET.parse(folder / "world.sdf").findtext(".//spec/raySkips")),
                start_s=start, finish_s=finish, duration_s=duration, stamps=len(t),
                sim_hz=len(t)/duration, nominal_hz=RATE, nominal_interval_s=1/RATE,
                capture_ratio=len(t)/(duration*RATE), stamp_gap_s=percentiles(gaps),
                stamp_hz=(len(t)-1)/(t[-1]-t[0]) if len(gaps) else None,
                distance_xy_m=distance, pings_per_m=len(t)/distance if distance else None,
                straight_pairs=len(spacing), three_ping_spacing_m=percentiles(spacing, (50, 95)),
                **receipts(folder / "timing.txt", t))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    report = json.dumps(score(folder), indent=2, allow_nan=False)
    (folder / "timing.json").write_text(report + "\n")
    print(report)
