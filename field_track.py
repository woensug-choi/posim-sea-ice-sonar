"""Summarize candidate standard-depth survey passes from floe-fixed ROV telemetry.

Anhaus et al. (2023), PANGAEA.952676, CC BY 4.0. Child DOIs below.
Time bounds from PANGAEA.971872. These data do not identify sonar-on times.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

import numpy as np


SURVEYS = [
    ("952706", "2020-01-07", "06:45", "13:14",
     "a0789a51f3315afa74a7669179510e15c5bb12632c04deb16c90d1a5ef24798b"),
    ("952745", "2020-05-05", "07:35", "12:58",
     "d67a26ea420f6f488ba0417bc48cf79a33a9ac70bc528c9c5c59d9e2abd783a8"),
]


def telemetry(directory, child, expected):
    path = directory / f"{child}.tab"
    doi = f"10.1594/PANGAEA.{child}"
    if path.exists():
        raw = path.read_bytes()
    else:
        with urlopen(f"https://doi.pangaea.de/{doi}?format=textfile", timeout=90) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {doi}")
    if not path.exists():
        path.write_bytes(raw)

    rows = raw.decode().split("*/\n")[1].splitlines()[1:]
    table = np.loadtxt(rows, dtype=str, delimiter="\t")
    times = table[:, 0].astype("datetime64[s]")
    x, y, quality, depth = table[:, [2, 3, 4, 6]].astype(float).T
    # Whole-second timestamps repeat. Average equal-time positions, keep worst flag.
    t, idx, count = np.unique(times, return_index=True, return_counts=True)
    if np.any(times[1:] < times[:-1]):
        raise ValueError("Unordered telemetry")
    x, y, z = [np.add.reduceat(a, idx) / count for a in (x, y, depth)]
    q = np.maximum.reduceat(quality, idx)
    return len(rows), t, x, y, z, q


def summarize(directory, child, day, start, end, expected):
    rows, t, x, y, z, q = telemetry(directory, child, expected)
    window = (t >= np.datetime64(day + "T" + start)) & (t <= np.datetime64(day + "T" + end))
    # Within 3 m of the published nominal 20 m standard survey depth.
    candidate = window & (abs(z - 20) <= 3)
    # Non-overlapping 30 s chords reduce acoustic jitter. Reject gaps and bad fixes.
    i = np.arange(0, len(t) - 30, 30)
    valid = np.all((candidate & (q <= 2))[i[:, None] + np.arange(31)], axis=1)
    i = i[valid & (t[i + 30] - t[i] == np.timedelta64(30, "s"))]
    dx, dy = x[i + 30] - x[i], y[i + 30] - y[i]
    distance = np.hypot(dx, dy)
    angle = np.degrees(np.arctan2(dy, dx)) % 180
    return dict(doi=f"10.1594/PANGAEA.{child}", sha256=expected, day=day, rows=rows,
                first=str(t[0]), last=str(t[-1]), window_seconds=int(window.sum()),
                candidate_seconds=int(candidate.sum()), valid_chord_seconds=len(i) * 30,
                chord_length_m=distance.sum(),
                depth_m_p10_50_90=np.percentile(z[candidate], [10, 50, 90]).tolist(),
                speed_m_s_p10_50_90=np.percentile(distance / 30, [10, 50, 90]).tolist(),
                within_15deg_x_m=distance[np.minimum(angle, 180 - angle) <= 15].sum(),
                within_15deg_y_m=distance[abs(angle - 90) <= 15].sum())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    directory.mkdir(exist_ok=True, parents=True)
    print(json.dumps([summarize(directory, *survey) for survey in SURVEYS], indent=2))
