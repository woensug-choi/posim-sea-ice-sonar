"""Replay May fixed pilot motion over illustrative synthetic Embree surfaces."""
import argparse
import json
from pathlib import Path

import numpy as np

from pilot_score import DATE, route
from reconstruct import project, rmse
from slam import solve
from sonar import mesh, native, pose, trace


def metrics(delta):
    return dict(xy_rmse_m=rmse(delta), along_y_rmse_m=rmse(delta[:, 1:]),
                perpendicular_x_rmse_m=rmse(delta[:, :1]))


def control(folder):
    if folder.name != "fixed":
        raise ValueError("Expected May fixed pilot folder")
    nav, _, _ = route(folder)
    stamp, _ = native(folder)
    gaps = np.diff(np.r_[nav[0, 0]-.01, stamp, nav[-1, 0]])
    if len(stamp) < 3 or gaps.min() < -.1 or gaps.max() > .5:
        raise ValueError("Sonar clock mismatch or gap over half a second")
    truth = pose(nav, stamp[:len(stamp)//3*3], True)
    t = stamp[1:len(truth):3]
    estimated = pose(nav, t, False)
    line = nav[np.searchsorted(nav[:, 0]-.01, t).clip(max=len(nav)-1), 7].astype(int)
    actual = truth[1::3, :2]
    survey = (line >= 0) & (abs(actual[:, 0]) <= 15)
    if not survey.any():
        raise ValueError("No survey samples in the central 30 m")
    result = dict(source="Illustrative synthetic Embree replay, no field returns",
                  groups=len(t), survey_samples=int(survey.sum()), abs_x_max_m=15)
    axis = np.arange(-110, 110.5, .5)
    x, y = np.meshgrid(axis, axis)
    ridge = 2 + (2.5 + .7*np.sin(y/5) + .5*np.cos(y/2.3))*np.exp(-.5*(x/3)**2)
    for name, surface in (("flat", np.full_like(x, 2)), ("ridge", ridge)):
        scene = mesh(axis, axis, surface)
        ranges = np.empty((len(t), 480), "f")
        for start in range(0, len(t), 256):
            raw = trace(scene, truth[3*start:3*(start+256)])
            ranges[start:start+256] = raw.reshape(-1, 3, 480).mean(axis=1)
        xy, offsets, draft = project(estimated, ranges, DATE)
        corrected, edges = solve(xy, line, offsets, draft)

        # Score every accepted closure, restricting only trajectory errors.
        i, j = edges[:, :2].astype(int).T
        needed = (actual-xy)[j]-(actual-xy)[i]
        delta = np.linalg.norm(edges[:, 2:4]-needed, axis=1)
        result[name] = dict(closures=len(edges), bad_over_50cm=int((delta > .5).sum()),
                            dr=metrics((xy-actual)[survey]),
                            slam=metrics((corrected-actual)[survey]))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilot_fixed", type=Path)
    folder = parser.parse_args().pilot_fixed
    (folder / "control.json").write_text(json.dumps(control(folder), indent=2, allow_nan=False)+"\n")
