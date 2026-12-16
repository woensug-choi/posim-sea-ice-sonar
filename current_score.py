"""Compare May current compensation or integrated spacing policies."""
import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from pilot_score import DATE, check_starts, compare_runs
from reconstruct import rmse
from sonar import navigation


HEADER = ("t,ice_body_x,ice_body_y,ice_body_z,water_body_x,water_body_y,water_body_z,"
          "true_x,true_y,est_x,est_y,fx,fy,fz,connected")


def flow(path):
    with path.open() as stream:
        if list(map(float, stream.readline().split())) != [141, -350, -350, 5]:
            raise ValueError("Unexpected current grid")
        uv = np.loadtxt(stream)
    if uv.shape != (141**2, 2) or not np.isfinite(uv).all():
        raise ValueError("Invalid current vectors")
    return uv.reshape(141, 141, 2)[58:83, 58:83]


def telemetry(path, nav, enabled):
    with path.open() as stream:
        header = stream.readline().strip()
        rows = np.loadtxt(stream, delimiter=",", ndmin=2)
    if header != HEADER or rows.shape[1] != 15 or not np.isfinite(rows).all():
        raise ValueError("Invalid current log")
    t = rows[:, 0]
    if (not np.allclose(np.diff(t), .5, atol=.011, rtol=0)
            or abs(t[0]-nav[0, 0]) > .51 or abs(t[-1]-nav[-1, 0]) > .51):
        raise ValueError("Incomplete 2 Hz current log")
    elapsed = t-t[0]
    steady = elapsed >= 10
    if not steady.any() or not np.all(rows[steady, 14] == 1):
        raise ValueError("Disconnected current sensor")
    if not rows[steady, 7:9].any() or rows[:, 11:14].any() != enabled:
        raise ValueError("Missing current or wrong compensation state")
    error = rows[:, 9:11]-rows[:, 7:9]
    return dict(current_rmse_m_s=rmse(error), current_rmse_after_10s_m_s=rmse(error[steady]))


def tracking(nav, plan, limit, center_first=False):
    x, y = nav[:, 9:11].T
    vx = np.gradient(x, nav[:, 0])
    lane = nav[:, 7].astype(int)
    if plan.ndim != 2 or plan.shape[1] != 4:
        raise ValueError("Invalid waypoint columns")
    legs = plan[plan[:, 3] >= 0]
    labels = np.arange(len(legs))
    if (not np.array_equal(legs[:, 3], labels)
            or not np.all(np.isin(plan[:, 3], np.r_[-1, labels]))
            or not np.all(np.isin(nav[:, 7], np.r_[-1, labels]))
            or not np.array_equal(np.unique(lane[lane >= 0]), labels)
            or not len(legs)):
        raise ValueError("Invalid or missing survey lane labels")
    cross = y-legs[lane, 1]
    sign = np.where(lane % 2 == 0, 1, -1)
    survey = (lane >= 0) & (abs(x) <= limit)
    if center_first:
        # The first half-line accelerates from the hole rather than X = -60.
        survey &= (lane != 0) | (x >= 10)
    speed = sign*vx
    stats = {}
    for name, mask in (("forward", survey & (sign == 1)), ("reverse", survey & (sign == -1)),
                       ("total", survey)):
        if not mask.any():
            raise ValueError("Missing survey samples")
        stats[name] = dict(samples=int(mask.sum()), projected_mean_m_s=float(speed[mask].mean()),
                           velocity_rmse_m_s=float(np.sqrt(np.mean((speed[mask]-.72)**2))),
                           cross_track_rmse_m=float(np.sqrt(np.mean(cross[mask]**2))))
    return stats, np.where(survey, cross, np.nan)


def plot(path, uv, tracks):
    fig = Figure(figsize=(13, 6), layout="constrained")
    FigureCanvasAgg(fig)
    chart, errors = fig.subplots(1, 2, width_ratios=[1, 1.4])
    xy = np.arange(-60, 61, 5)
    u, v = uv.transpose(2, 0, 1)
    speed = chart.pcolormesh(xy, xy, np.hypot(u, v), cmap="viridis", shading="nearest")
    fig.colorbar(speed, ax=chart, orientation="horizontal", label="Proxy current speed (m/s)")
    chart.quiver(xy[::2], xy[::2], u[::2, ::2], v[::2, ::2], color="white", alpha=.65)
    chart.set(title="Estimated proxy current field and true tracks", aspect="equal",
              xlabel="X (m)", ylabel="Y (m)", xlim=(-60, 60), ylim=(-60, 60))
    errors.set(title="Survey legs only", xlabel="Elapsed time (s)", ylabel="True Y − planned Y (m)")
    errors.axhline(0, lw=.7, color="gray")
    for mode, color, style in zip(tracks, ("#222222", "#ff7744"), ("-", "--")):
        label = "Compensation "+mode if mode in ("off", "on") else mode.capitalize()+" spacing"
        nav, cross = tracks[mode]
        chart.plot(nav[:, 9], nav[:, 10], style, color=color, lw=2)
        errors.plot(nav[:, 0]-nav[0, 0], cross, style, color=color, label=label)
    errors.legend()
    fig.supxlabel("Adapted from PANGAEA.971872 and PANGAEA.934792  •  CC BY 4.0", fontsize=10)
    fig.savefig(path, dpi=160)


def compare(data, folder, check=False, integrated=False):
    if integrated:
        runs = {policy: folder / policy for policy in ("fixed", "adaptive")}
    else:
        runs = {mode: folder / ("check-"+mode) if check else folder / mode / "fixed"
                for mode in ("off", "on")}
    first, second = runs.values()
    if integrated:
        check_starts(first, second)
    for name in ("world.sdf", "current.txt"):
        if (first / name).read_bytes() != (second / name).read_bytes():
            raise ValueError("Mismatched "+name)
    if not integrated and (first / "waypoints.txt").read_bytes() != (second / "waypoints.txt").read_bytes():
        raise ValueError("Mismatched waypoints.txt")
    uv = flow(first / "current.txt")
    limit = 15 if check else 50
    report = dict(x_limit_m=limit)
    tracks = {}
    for mode, path in runs.items():
        if integrated and ((path / "policy.txt").read_text().strip() != mode
                           or (path / "from-hole.txt").read_text().strip() != DATE
                           or not (path / "adjust-depth").is_file()):
            raise ValueError("Invalid integrated pilot markers")
        plan = np.loadtxt(path / "waypoints.txt")
        if not (check or integrated) and plan.shape != (10, 4):
            raise ValueError("Expected five survey legs")
        enabled = integrated or mode == "on"
        if (path / "compensate").exists() != enabled:
            raise ValueError("Wrong compensation marker")
        nav = navigation(path, DATE, short=True)[0] if check else np.loadtxt(path / "nav.txt")
        report[mode] = telemetry(path / "current.csv", nav, enabled)
        stats, cross = tracking(nav, plan, limit, (path / "center-first").is_file())
        report[mode]["tracking"] = stats
        tracks[mode] = nav, cross
    if check:
        off = report["off"]["tracking"]
        if not off["forward"]["projected_mean_m_s"] > .72 > off["reverse"]["projected_mean_m_s"]:
            raise ValueError("Unexpected uncompensated speed response")
    elif not integrated:
        scores = compare_runs(data, runs)
        for mode in runs:
            report[mode].update(scores.pop(mode))
        report.update(scores)
    stem = "current-check" if check else "current"
    plot(folder / (stem+".png"), uv, tracks)
    result = json.dumps(report, indent=2, allow_nan=False)
    (folder / (stem+".json")).write_text(result+"\n")
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--integrated", action="store_true")
    modes.add_argument("--check", action="store_true")
    compare(**vars(parser.parse_args()))
