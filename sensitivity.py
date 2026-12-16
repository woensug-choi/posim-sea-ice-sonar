"""Compare three reconstructions on exactly the same route and cells."""
import argparse
import json
from pathlib import Path

import numpy as np

from reconstruct import errors
from scene import DATES


def compare(data, folder, date):
    field = np.load(data / f"{date}.npz")
    ref = field["draft"]
    area = np.outer(np.gradient(field["y"]), np.gradient(field["x"]))
    mask = (ref >= 0) & (ref <= 18)
    common = mask.copy()
    variants = {}
    for suffix in ("", "_central", "_noisy"):
        name = suffix.lstrip("_") or "full"
        score = json.loads((folder / f"score{suffix}.json").read_text())
        if score["date"] != date or score["central"] != (name == "central") or score["noisy"] != (name == "noisy"):
            raise ValueError("Inconsistent case or survey date")
        with np.load(folder / f"map{suffix}.npz") as m:
            if not suffix:
                route = {key: m[key] for key in ("t", "line", "actual", "xy")}
                full = np.isfinite(m["truth"])
            for key, values in route.items():
                np.testing.assert_array_equal(m[key], values)
            covered = np.isfinite(m["truth"])
            if np.any(covered & ~full):
                raise ValueError("Sensitivity run includes new physical returns")
            np.testing.assert_allclose(area[covered].sum(), score["truth"]["area_m2"])
            np.testing.assert_allclose(score["area_fraction_by_lane_end"][-1][1],
                                       area[covered].sum()/area[mask].sum())
            common &= covered & np.isfinite(m["dr"]) & np.isfinite(m["slam"])
        overlap = score["adjacent_overlap"]
        variants[name] = dict(
            overlap_pairs=len(overlap),
            overlap_min_median_max=np.percentile(overlap, [0, 50, 100]).tolist() if overlap else [],
            area_fraction=score["truth"]["area_m2"]/score["eligible_m2"],
            xy_rmse_m=score["slam"]["xy_rmse_m"],
            adjacent=score["adjacent_closures"],
            nonadjacent=score["closures"]-score["adjacent_closures"],
            bad_over_50cm=score.get("bad_over_50cm", 0))
    for name, result in variants.items():
        suffix = "" if name == "full" else "_" + name
        with np.load(folder / f"map{suffix}.npz") as m:
            for key in ("dr", "slam"):
                result[key] = errors(m[key][common]-ref[common])
    return dict(date=date, common_cells=int(common.sum()), cases=variants)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("date", choices=DATES)
    args = parser.parse_args()
    report = json.dumps(compare(**vars(args)), indent=2, allow_nan=False)
    (args.folder / "sensitivity.json").write_text(report + "\n")
    print(report)
