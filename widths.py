"""Measure the May X = 50 ± 1 m transect. All widths are in metres."""

import argparse
import json
from pathlib import Path

import numpy as np


def widths(y, draft):
    # fetch.export stores sorted cell centres. Extend each end by half a spacing.
    mid = (y[:-1] + y[1:]) / 2
    edges = np.r_[2 * y[0] - mid[0], mid, 2 * y[-1] - mid[-1]]
    south = np.diff(edges.clip(-42, -22))
    north = np.diff(edges.clip(32, 112))
    observed = np.isfinite(draft)
    shallow = observed & (draft < 1.5)
    center = np.argmin(abs(y + 32))
    missing = not observed[center] or south[center] == 0
    left = right = center
    while left > 0 and shallow[left - 1]:
        left -= 1
    while right + 1 < len(y) and shallow[right + 1]:
        right += 1
    contiguous = south[left:right + 1].sum() if shallow[center] else 0.
    return {
        "south_contiguous_m": None if missing else contiguous,
        "south_center_missing": bool(missing),
        "south_missing_m": 20 - south[observed].sum(),
        "north_total_m": north[shallow].sum(),
        "north_missing_m": 80 - north[observed].sum(),
    }


def compare(field, maps):
    strip = abs(field["x"] - 50) <= 1
    ref = field["draft"][:, strip]
    valid = (ref >= 0) & (ref <= 18)
    result = {}
    for name in ("field", "dr", "slam"):
        values = ref if name == "field" else maps[name][:, strip]
        samples = np.ma.masked_invalid(np.where(valid, values, np.nan))
        result[name] = widths(field["y"], np.ma.median(samples, axis=1).filled(np.nan))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    with np.load(args.data / "20200505.npz") as field, np.load(args.results / "map.npz") as maps:
        print(json.dumps(compare(field, maps), allow_nan=False))
