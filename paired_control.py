"""Closed-loop kinematic check of pilot spacing, not a replacement for POSIM."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_erosion, distance_transform_edt

from field_replay import triplet_votes
from pilot import decide, next_line
from reconstruct import cells, measured_surface
from sonar import RATE, mesh, rays, trace


def native_commands(folder):
    """An identical history permits one-step counterfactuals until the first split."""
    center = (folder / "center-first").exists()
    result = []
    for row in (folder / "decisions.jsonl").read_text().splitlines():
        a = json.loads(row)
        args = a["y_m"], a["width_p10_m"], a["sigma_m"], a["matches"], center
        if next_line("adaptive", *args) != a["next_y_m"]:
            raise ValueError("Recorded adaptive command mismatch")
        width = next_line("width", *args)
        result.append([a["next_y_m"], width])
        if width != a["next_y_m"]:
            break
    return result


class Motion:
    """First-order velocity response. All controllers see noisy navigation only."""
    def __init__(self, flow, seed):
        self.flow = flow
        self.pos = np.array([0., 0., -20.19])
        self.velocity = np.zeros(3)
        self.drift = np.zeros(2)
        self.estimate = np.zeros(2)
        self.noise = np.random.default_rng(seed).standard_normal((18000, 10))
        self.bias = .0006*self.noise[0, :2]
        self.k = 0

    def leg(self, target, lane, shift):
        actual, observations = [], []
        dt = 1/RATE
        a = np.exp(-dt/120)
        while True:
            noise = self.noise[self.k]
            self.bias = a*self.bias+.0006*np.sqrt(1-a*a)*noise[:2]
            self.drift += dt*self.bias+.005*np.sqrt(.01*dt)*noise[2:4]
            sensed = self.pos + [*self.drift, .015*noise[4]]
            angles = np.deg2rad(.03)*noise[5:8]
            actual.append([*self.pos, 0., 0., 0.])
            observations.append([self.k*dt+.01, *sensed, *angles, lane, 0])
            error = target-sensed
            error[:2] -= shift
            cmd = np.clip(error, [-.72, -.7, -.5], [.72, .7, .5])
            x, y = (self.pos[:2]+350)/5
            i, j = int(x), int(y)
            row = self.flow[j:j+2, i]*(1-x+i)+self.flow[j:j+2, i+1]*(x-i)
            water = row[0]*(1-y+j)+row[1]*(y-j)
            if int(self.k*dt*2) != int((self.k-1)*dt*2) or self.k == 0:
                self.estimate += (water+.01*noise[8:]-self.estimate)*(1-np.exp(-.5/3))
            cmd[:2] += water-self.estimate
            self.velocity += (cmd-self.velocity)*(1-np.exp(-dt/.35))
            self.pos += dt*self.velocity
            self.k += 1
            if np.linalg.norm(error) < .12 and np.linalg.norm(self.velocity) < .18:
                return np.array(actual), np.array(observations)


def revisit_segment(missing, position, width):
    """Rank one short resurvey by predicted gain per extra second to home."""
    if not len(missing) or width is None:
        return None
    def travel(a, b):
        return max(abs(a[0]-b[0])/.72, abs(a[1]-b[1])/.70)
    best, route = 0., None
    for left in range(-60, 41, 10):
        band = missing[(missing[:, 0] >= left) & (missing[:, 0] < left+20), 1]
        for y in range(-60, 61, 10):
            gain = .25*np.count_nonzero(abs(band-y) <= .40*width)
            for a, b in (((left, y), (left+20, y)), ((left+20, y), (left, y))):
                extra = travel(position, a)+travel(a, b)+travel(b, (0, 0))-travel(position, (0, 0))
                score = gain / (extra+3.)
                if score > best:
                    best, route = score, (a, b)
    return route


def estimated_gaps(nav, raw):
    """Form the commanded square from past observations, without the survey mask."""
    poses = corrected_poses(nav, raw)[0]
    axis = np.arange(-59.75, 60., .5)
    count = np.zeros(len(axis)**2, int)
    for start in range(0, len(poses), 768):
        rows = slice(start, min(start+768, len(poses)))
        origin, fan = rays(poses[rows])
        hit = origin[:, None]+fan*raw[rows, :, None]
        ids = cells(axis, axis, hit[:, :, :2].reshape(-1, 2)).reshape(-1, 3, 480)
        ids = np.where(np.isfinite(hit[:, :, 2]).reshape(ids.shape).all(axis=1, keepdims=True), ids, -1)
        for idx, _ in triplet_votes(ids, hit[:, :, 2].reshape(ids.shape)):
            np.add.at(count, idx, 1)
    r, c = np.divmod(np.flatnonzero(count < 2), len(axis))
    return np.c_[axis[c], axis[r]]


def survey(scene, flow, seed, policy, fixed_depth=False, revisit=False, route="outer"):
    if route not in ("outer", "center", "west", "turn"):
        raise ValueError(f"Unknown route {route}")
    center_first = route != "outer"
    if center_first and (policy == "four" or revisit):
        raise ValueError("Four-line and revisit surveys require the outer route")
    motion = Motion(flow, seed)
    truth, obs, raw, decisions = [], [], [], []
    y, depth, shift = (0. if center_first else -46.), 20., np.zeros(2)

    def move(x, y, lane):
        actual, nav = motion.leg(np.array([x, y, -depth-.19]), lane, shift)
        truth.append(actual)
        obs.append(nav)
        raw.append(trace(scene, actual))

    for lane in range(7):
        x = 60*(-1)**lane
        if route == "turn" and y < 0:
            x = -x
        if lane or not center_first:
            move(-x, y, -1)
        move(x, y, lane)
        nav = np.vstack(obs)
        action = decide("fixed" if policy == "four" else policy, y, nav,
                        nav[:, 0]-.01, np.vstack(raw), depth=depth, adjust_depth=not fixed_depth,
                        center_first=center_first)
        if policy == "four":
            action["next_y_m"] = (-46/3, 46/3, 46., 99.)[lane]
        if fixed_depth:
            action.update(depth_m=20., next_depth_m=20.)
        decisions.append(action)
        y, depth, shift = action["next_y_m"], action["next_depth_m"], action["shift_m"]
        if y == 99:
            break
    else:
        raise RuntimeError("Survey did not finish")
    end = motion.k
    if revisit:
        gaps = estimated_gaps(nav, np.vstack(raw))
        segment = revisit_segment(gaps, nav[-1, 1:3]+shift, action["width_p10_m"])
        if segment:
            move(*segment[0], -1)
            move(*segment[1], lane+1)
    if route in ("west", "turn"):
        move(-60., 0., -1)
        move(0., 0., lane+1)
    else:
        move(0., 0., -1)
    approach = 0. if center_first else len(obs[0])/RATE
    stats = dict(approach_s=approach, survey_s=end/RATE, return_s=motion.k/RATE,
                 home_error_m=float(np.linalg.norm(motion.pos[:2])), decisions=decisions)
    if revisit:
        stats.update(segment=segment, estimated_gap_m2=len(gaps)*.25)
    return stats, np.vstack(truth), np.vstack(obs), np.vstack(raw), end


def corrected_poses(nav, raw):
    from reconstruct import project
    from slam import solve

    if nav.shape[1] != 9:
        raise ValueError("Only estimated navigation may enter the map")
    n = len(raw)//3*3
    means = raw[:n].reshape(-1, 3, 480).mean(axis=1)
    xy, offsets, draft = project(nav[1:n:3, 1:7], means, "20200505")
    corrected, edges = solve(xy, nav[1:n:3, 7], offsets, draft)
    poses = nav[:n, 1:7].copy()
    poses[:, :2] += np.repeat(corrected-xy, 3, axis=0)
    return poses, xy, corrected, edges


def supported_vertices(valid):
    """Nodes with a nonzero-area portion of a fully measured mesh face."""
    diagonal = valid[1:, :-1] & valid[:-1, 1:]
    lower = diagonal & valid[:-1, :-1]
    upper = diagonal & valid[1:, 1:]
    supported = np.zeros_like(valid)
    supported[:-1, :-1] |= lower
    supported[1:, 1:] |= upper
    supported[:-1, 1:] |= lower | upper
    supported[1:, :-1] |= lower | upper
    return supported


def score(surface, actual, nav, raw, end, evidence=None):
    """Use physical hits for missed area. Compute the estimated grid independently."""
    x, y, ref = surface
    valid = np.isfinite(ref)
    roi = valid & (abs(x) <= 60) & (abs(y[:, None]) <= 60)
    area = np.outer(np.gradient(y), np.gradient(x))
    poses, xy, corrected, edges = corrected_poses(nav, raw)
    n = len(poses)
    counts = np.zeros((2, ref.size), int)
    total = np.zeros(ref.size)
    finish = end//3*3
    bounds = sorted({*range(0, n, 768), finish, n})
    for lo, hi in zip(bounds, bounds[1:]):
        rows = slice(lo, hi)
        for source, path in enumerate((actual, poses)):
            origin, fan = rays(path[rows])
            hit = origin[:, None]+fan*raw[rows, :, None]
            if source == 0:
                measured = measured_surface(x, y, valid, hit[:, :, :2]).reshape(-1, 3, 480)
            ids = cells(x, y, hit[:, :, :2].reshape(-1, 2)).reshape(measured.shape)
            if source == 0:
                ids = np.where(measured.all(axis=1, keepdims=True), ids, -1)
            for idx, value in triplet_votes(ids, -hit[:, :, 2].reshape(ids.shape)):
                np.add.at(counts[source], idx, 1)
                if source:
                    np.add.at(total, idx, value)
        if hi == finish:
            survey_gap = area[roi & (counts[0].reshape(ref.shape) < 2)].sum()
    observed, mapped = (counts >= 2).reshape((2,)+ref.shape)
    delta = np.full(ref.shape, np.nan)
    keep = roi & mapped
    delta[keep] = total.reshape(ref.shape)[keep]/counts[1].reshape(ref.shape)[keep]-ref[keep]
    errors = np.stack([xy, corrected])-actual[1:n:3, :2]
    rmse = np.sqrt(np.mean(np.sum(errors**2, axis=2), axis=1))
    stats = dict(survey_gap_m2=float(survey_gap), area_m2=float(area[roi].sum()), gap_m2=float(area[roi & ~observed].sum()),
                 missing_m2=float(area[roi & ~mapped].sum()), edges=len(edges),
                 dr_m=float(rmse[0]), slam_m=float(rmse[1]), draft_m=float(np.sqrt(np.nanmean(delta**2))))
    gap = roi & ~observed
    if evidence is not None:
        evidence.update(gap=gap[roi])
    stats.update(isolated_m2=float(area[gap & ~supported_vertices(valid)].sum()),
                 near_void_m2=float(area[gap & ~binary_erosion(valid)].sum()))
    return stats, delta[roi]


def experiment(data, current, day, scale, seed, output, fixed_depth=False, four=False, revisit=False,
               return_routes=False):
    with np.load(data / f"{day}.npz") as f:
        x, y, draft = f["x"], f["y"], f["draft"]
    i, j = abs(x) < 110, abs(y) < 110
    x, y, draft = x[i], y[j], draft[np.ix_(j, i)]
    draft[(draft < 0) | (draft > 18)] = np.nan
    nearest = distance_transform_edt(~np.isfinite(draft), return_distances=False, return_indices=True)
    scene = mesh(x, y, draft[tuple(nearest)])
    flow = np.loadtxt(current, skiprows=1).reshape(141, 141, 2)*scale
    report, maps = {}, []
    policies = ("fixed", "width", "adaptive") + (("four",) if four else ())
    if revisit:
        policies = ("adaptive", "revisit")
    trials = [("outer", policy) for policy in policies]
    if return_routes:
        trials = [(route, policy) for route in ("center", "west", "turn", "outer")
                  for policy in ("fixed", "adaptive")]
    for route, policy in trials:
        key = f"{route}_{policy}" if return_routes else policy
        stats, actual, nav, raw, end = survey(
            scene, flow, seed, "adaptive" if revisit else policy, fixed_depth, policy == "revisit", route)
        metrics, delta = score((x, y, draft), actual, nav, raw, end)
        report[key] = dict(**stats, **metrics)
        maps.append(delta)
        print(day, scale, seed, key, round(stats["return_s"], 2), metrics, flush=True)
    common = np.isfinite(maps).all(axis=0)
    for stats, delta in zip(report.values(), maps):
        stats.update(common_n=int(common.sum()), common_rmse_m=float(np.sqrt(np.mean(delta[common]**2))))
    output.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("day", choices=("20200505", "20200107"))
    parser.add_argument("scale", type=float)
    parser.add_argument("seed", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fixed-depth", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--four", action="store_true", help="Add four evenly spaced lines")
    mode.add_argument("--revisit", action="store_true", help="Compare one revisit with direct return")
    mode.add_argument("--return-routes", action="store_true",
                      help="Compare direct, west out-and-back, west single-pass and outer routes")
    args = parser.parse_args()
    experiment(**vars(args))
