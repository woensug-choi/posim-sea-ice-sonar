"""Compare rolling checks on identical near floes after both flights."""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from edge_score import replay_flight
from reconstruct import project
from sonar import native, pose


def water_events(draft, ids):
    middle = draft[ids, 232:248]
    ice = ((middle >= .65) & (middle <= 18)).sum(axis=1) >= 12
    water = (abs(middle) <= .20).sum(axis=1) >= 12
    water[:np.flatnonzero(ice)[-1]+1] = False
    first = np.flatnonzero(water)[0]
    confirmed = np.flatnonzero(water[:-2] & water[1:-1] & water[2:])[0]+2
    return ids[first], ids[confirmed]


def measure(folder, interval, axes):
    if (folder / "policy.txt").read_text().split() != ["explore", str(interval)]:
        raise ValueError("Unexpected rolling policy")
    result, decisions, nav, line, _, _, draft = replay_flight(folder, interval)
    stamps, receipts = np.loadtxt(folder / "timing.txt")[:, :2].T
    time = nav[:, 0]-.01
    # Retrospective diagnostic only. Flight decisions use triplets.
    _, ranges = native(folder)
    _, _, raw = project(pose(nav[:, :9], stamps, False), ranges, "20200505")
    raw_water = (abs(raw[:, 232:248]) <= .20).sum(axis=1) >= 12
    recent = time >= time[-1]-.2-1e-8
    steps = np.linalg.norm(np.diff(nav[recent, 9:12], axis=0), axis=1)
    dt = np.diff(time[recent])
    speed = steps.sum()/dt.sum()
    braking = time[-1]-decisions[-1]["decision_s"]
    if speed >= .1 or braking < 1-.04-1e-8:
        raise ValueError("Final braking or observed rest incomplete")
    world = ET.parse(folder / "world.sdf")
    result.update(interval_m=interval, command_speed_m_s=float(world.findtext(".//plugin[@name='Guide']/speed")),
                  reasons=[row["reason"] for row in decisions], observed_braking_s=braking,
                  final_mean_speed_3d_m_s=speed, final_sample_speed_3d_m_s=steps[-1]/dt[-1], legs=[])
    actions = [row for row in decisions if row["reason"] in ("turn", "surveyed")]
    for k, (ax, edge, row) in enumerate(zip(axes, result["nominal_edges_x_m"], actions)):
        distance = (nav[:, 9]-edge) * (1 if k == 0 else -1)
        start = np.flatnonzero(nav[:, 7] == k)[0]
        end = np.flatnonzero(nav[:, 7] == 1)[0] if k == 0 else len(nav)
        i = start + np.flatnonzero(distance[start:end] >= 0)[0]
        crossing = np.interp(0, distance[i-1:i+1], time[i-1:i+1])
        peak = i + np.argmax(distance[i:end])
        ids = np.flatnonzero(line[:row["pings"]//3] == k)
        first, confirmed = water_events(draft, ids)
        events = dict(first_water=receipts[3*first+2], confirmed=receipts[3*confirmed+2],
                      decision=row["decision_s"], furthest=time[peak])
        j = np.flatnonzero(raw_water & (stamps >= time[start]) & (stamps <= row["decision_s"]))[0]
        leg = dict(crossing_s=crossing, furthest_x_m=nav[peak, 9],
                   single_ping=dict(time_s=receipts[j], since_crossing_s=receipts[j]-crossing,
                                    past_edge_m=np.interp(receipts[j], time, distance)))
        window = slice(np.searchsorted(time, crossing-.5), min(end, peak+15) if k == 0 else end)
        curve, = ax.plot(time[window]-crossing, distance[window], label=f"{interval} m checks",
                         color="#086592" if interval == 1 else "#c84a14",
                         linestyle="-" if interval == 1 else "--", linewidth=2)
        ax.annotate(f"{distance[peak]:.2f} m", (time[peak]-crossing, distance[peak]),
                    xytext=((-22, 14) if interval == 1 and k == 0 else (16, -19) if interval == 1 else (-1, 11)), textcoords="offset points", ha="center", color=curve.get_color(),
                    weight="bold", fontsize=10)
        for (name, t), marker in zip(events.items(), ("o", "^", "s", "x")):
            d = np.interp(t, time, distance)
            leg[name] = dict(time_s=t, since_crossing_s=t-crossing, past_edge_m=d)
            ax.plot(t-crossing, d, marker=marker, color=curve.get_color(), fillstyle="none",
                    label={"first_water": "First water triplet", "confirmed": "Three water triplets",
                           "decision": "Decision", "furthest": "Maximum excursion"}[name]
                    if interval == 1 else None)
        for name, index in (("first_water", first), ("confirmed", confirmed)):
            t = stamps[3*index+1]
            leg[name].update(center_stamp_s=t, center_past_edge_m=np.interp(t, time, distance))
        result["legs"].append(leg)
    return result


def compare(folder):
    for name in ("world.sdf", "current.txt", "verified.log"):
        if (folder / "1/near" / name).read_bytes() != (folder / "4/near" / name).read_bytes():
            raise ValueError("Flight inputs differ")
    fig = Figure(figsize=(10, 4.5), layout="constrained")
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 2, sharex=True, sharey=True)
    results = {str(i): measure(folder / str(i) / "near", i, axes) for i in (1, 4)}
    for ax, title in zip(axes, ("East turn", "West stop")):
        ax.set(title=title, xlabel="Seconds from nominal edge crossing")
        ax.grid(alpha=.18)
        ax.margins(x=.08, y=.12)
    axes[0].set_ylabel("True distance past edge [m]")
    axes[0].legend(fontsize=9, loc="upper left", frameon=False)
    fig.savefig(folder / "interval.png", dpi=160)
    (folder / "interval.json").write_text(json.dumps(results, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    compare(parser.parse_args().folder)
