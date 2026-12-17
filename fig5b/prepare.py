"""Prepare the 5 May replay using all three position grades."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from field_replay import FILES, SURVEYS, ping_poses, product, telemetry


def prepare(data, output):
    child, day, start, end, sha = SURVEYS[1]
    tx, ty, ref = product(data, FILES["20200505"])
    _, t, x, y, z, q = telemetry(data, child, sha)
    rows = (data / f"{child}.tab").read_text().split("*/\n")[1].splitlines()[1:]
    stamps, roll, pitch = np.loadtxt(rows, dtype=str, usecols=(0, 8, 9)).T
    _, i, n = np.unique(stamps, return_index=True, return_counts=True)
    angles = np.deg2rad(np.add.reduceat(np.c_[roll, pitch].astype(float), i, axis=0)/n[:, None])
    track = np.c_[x, y, -z-.19, angles]
    within = (t >= np.datetime64(day+"T"+start)) & (t <= np.datetime64(day+"T"+end))
    use = within & (abs(z-20) <= 3)
    assert np.isin(q[use], [1, 2, 3]).all()
    poses, groups = ping_poses(t, track, use, 5)
    assert groups == 6
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez(output, x=tx, y=ty, ref=ref, track=track, t=t, use=use, poses=poses)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
