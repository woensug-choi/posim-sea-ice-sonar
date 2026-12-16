"""Explore until both along-track and across-track edges have been observed. Inputs are estimated navigation and upward ranges."""
import json
from pathlib import Path

import numpy as np

from reconstruct import project
from slam import solve
from sonar import native, pose


def crossing(x, draft, rolling=False):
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
        # A positive transition at a moving checkpoint can precede the last
        # two confirming triplets. Brake here and resample at the same target.
        if rolling and last < len(x)-1 and np.isfinite(middle[last+1:]).all() and (
                (abs(middle[-1]) < .65).sum() >= 12):
            return "confirm"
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


def leg_ids(tags):
    # Direction tags repeat after a second reversal. Keep distinct SLAM submaps.
    active = tags >= 0
    starts = active & np.r_[True, ~active[:-1]]
    return np.where(active, np.cumsum(starts)-1, -1)


def side_evidence(x, draft, lines):
    """Require ice at nadir and corroboration at three distinct 1 m stations."""
    ice = (draft >= .65) & (draft <= 18)
    inside = (lines >= 0) & (ice[:, 232:248].sum(axis=1) >= 12)
    latest = lines == lines[-1]

    def stations(mask):
        return int(len(np.unique(np.floor(x[inside & mask]))))

    water, more = [], []
    for side in (slice(0, 12), slice(-12, None)):
        water.append(stations((abs(draft[:, side]) <= .20).sum(axis=1) >= 9))
        more.append(stations(latest & (ice[:, side].sum(axis=1) >= 9)))
    return water, more


def decide(nav, stamps, ranges, interval=None):
    step = interval or 4
    if nav.ndim != 2 or nav.shape[1] != 9:
        raise ValueError("Only estimated navigation is accepted")
    stop = nav[-1, 0]-.01
    n = np.searchsorted(stamps, stop, side="right") // 3
    if not n or stop-stamps[3*n-1] >= .5:
        raise ValueError("No recent complete triplet")
    t = stamps[1:3*n:3]
    readings = ranges[:3*n].reshape(n, 3, 480).mean(axis=1)
    xy, offsets, draft = project(pose(nav, t, False), readings, "20200505")
    lanes = leg_ids(nav[:, 7])[np.searchsorted(nav[:, 0]-.01, t)]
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
        reverse = 1-int(nav[nav[:, 7] >= 0, 7][-1])
        action.update(reason="reverse", goal=[x+(-step if reverse else step), y, reverse])
        return action
    mask = lanes == lanes[-1]
    edge = crossing(corrected[mask, 0], draft[mask], interval is not None)
    if edge == "confirm":
        action.update(reason="confirm")
        return action
    if edge is None:
        action.update(reason="advance", goal=[x+(step if lane == 0 else -step), y, lane])
        return action

    water, more = side_evidence(corrected[:, 0], draft, lanes)
    sides = [n >= 3 for n in water]
    action.update(edge_x_m=edge, sides=sides, water_stations=water, ice_stations=more)
    if lanes[-1] >= 1 and all(sides):
        action.update(reason="surveyed", goal=None)
    else:
        # First reversal explores the opposite longitudinal edge. Later
        # reversals require actual ice reaching the still-open side of the fan.
        delta = offset_from_ice(offsets[mask], ice[mask])
        if not all(sides):
            candidates = [i for i in (0, 1) if not sides[i] and more[i] >= 3]
            if not candidates:
                raise ValueError("Unconfirmed lateral boundary, hold")
            side = max(candidates, key=lambda i: more[i])
            delta = (-1 if side == 0 else 1) * abs(delta)
        inside = edge + (2 if lane == 1 else -2)
        action.update(reason="turn", lateral_m=delta, goal=[inside, y+delta, -1])
    return action


if __name__ == "__main__":
    policy = Path("policy.txt").read_text().split()
    interval = int(policy[1]) if len(policy) > 1 else None
    decision = decide(np.loadtxt("observations.txt"), *native(Path(".")), interval)
    if decision["reason"] == "confirm":
        Path("response.txt").write_text("confirm\n")
        raise SystemExit
    with open("decisions.jsonl", "a") as out:
        print(json.dumps(decision, allow_nan=False), file=out)
    with open("response.txt", "w") as out:
        if decision["goal"] is None:
            print("done", file=out)
        else:
            print("move", *decision["shift_m"], *decision["goal"], file=out)
