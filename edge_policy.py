"""Two-pass exploration probe. Inputs are estimated navigation and upward ranges."""
import json
from pathlib import Path

import numpy as np

from reconstruct import project
from slam import solve
from sonar import native, pose


def crossing(x, draft):
    """Require a transition from ice to repeated positive surface returns."""
    middle = draft[:, 232:248]
    ice = np.sum((middle >= .65) & (middle <= 18), axis=1) >= 12
    water = np.sum(abs(middle) <= .20, axis=1) >= 12
    if len(x) < 3 or not ice.any():
        raise ValueError("No confirmed ice")
    if ice[-3:].all():
        return None
    last = np.flatnonzero(ice)[-1]
    if not water[-3:].all():
        raise ValueError("Unconfirmed surface, hold")
    first = last+1+np.flatnonzero(water[last+1:])[0]
    if abs(x[first]-x[last]) > 1.:
        raise ValueError("Gap across transition, hold")
    return float((x[first]+x[last])/2)


def offset_from_ice(offsets, ice):
    # Outlying returns are poorly sampled near the edge of the fan. Survey
    # the broader ice band closer to nadir on the return pass.
    y = offsets[:, :, 1][ice]
    if not len(y):
        raise ValueError("Missing ice swath")
    left, right = np.percentile(y, [5, 95])
    side = right if right >= -left else left
    if abs(side) < 4:
        raise ValueError("Insufficient lateral support")
    return float(np.clip(side * .60, -14, 14))


def decide(nav, stamps, ranges):
    if nav.ndim != 2 or nav.shape[1] != 9:
        raise ValueError("Only estimated navigation is accepted")
    stop = nav[-1, 0]-.01
    n = np.searchsorted(stamps, stop, side="right") // 3
    if not n or stop-stamps[3*n-1] >= .5:
        raise ValueError("No recent complete triplet")
    t = stamps[1:3*n:3]
    readings = ranges[:3*n].reshape(n, 3, 480).mean(axis=1)
    xy, offsets, draft = project(pose(nav, t, False), readings, "20200505")
    lanes = nav[np.searchsorted(nav[:, 0]-.01, t), 7].astype(int)
    ice = (draft >= .65) & (draft <= 18)
    corrected, edges = solve(xy, lanes, offsets, np.where(ice, draft, np.nan))
    shift = corrected[-1] - xy[-1]
    x, y = nav[-1, 1:3] + shift
    lane = int(nav[-1, 7])
    action = dict(pings=3*int(n), last_ping_s=float(stamps[3*n-1]), decision_s=float(stop),
                  lane=lane, shift_m=shift.tolist(), xy_m=[float(x), float(y)], matches=len(edges))
    if lane == -1:
        # Confirm re-entry under ice before proceeding in the reverse direction.
        if not (ice[-3:, 232:248].sum(axis=1) >= 12).all():
            raise ValueError("Return lane not confirmed under ice")
        action.update(reason="reverse", goal=[x-4, y, 1])
        return action
    mask = lanes == lane
    edge = crossing(corrected[mask, 0], draft[mask])
    if edge is None:
        action.update(reason="advance", goal=[x+(4 if lane == 0 else -4), y, lane])
    elif lane == 0:
        delta = offset_from_ice(offsets[mask], ice[mask])
        action.update(reason="turn", edge_x_m=edge, lateral_m=delta, goal=[edge-2, y+delta, -1])
    else:
        action.update(reason="second_edge", edge_x_m=edge, goal=None)
    return action


if __name__ == "__main__":
    decision = decide(np.loadtxt("observations.txt"), *native(Path(".")))
    with open("decisions.jsonl", "a") as out:
        print(json.dumps(decision, allow_nan=False), file=out)
    with open("response.txt", "w") as out:
        if decision["goal"] is None:
            print("done", file=out)
        else:
            print("move", *decision["shift_m"], *decision["goal"], file=out)
