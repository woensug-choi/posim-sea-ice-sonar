"""Choose the next May pilot line from the latest complete sonar triplets."""
import argparse
import json
import os
import socket
from pathlib import Path
import time

import numpy as np

from reconstruct import project
from slam import solve
from sonar import native, pose

WIDTH_TARGET = 62.52


def next_depth(y, depth, width, center_first=False):
    if y == (-46 if center_first else 46) or width is None:
        return depth
    change = (WIDTH_TARGET-width) / (2*np.tan(np.deg2rad(60)))
    return float(np.clip(depth + np.clip(change, -1., 1.), 20., 22.))


def next_line(policy, y, width, sigma, matched, center_first=False):
    if y == (-46 if center_first else 46):
        return 99.
    if center_first and y == 46:
        return -23.
    # Reserve 30% overlap and two estimated standard deviations of lateral
    # uncertainty. The first pass and unregistered lines use the baseline.
    step = 23.
    if policy in ("width", "adaptive") and matched and width is not None:
        reserve = 2*sigma if policy == "adaptive" else 0.
        step = np.clip(.70*width - reserve, 18., 40.)
    if center_first and y < 0:
        return max(-46., y - float(step))
    return min(46., y + float(step))


def decide(policy, y, nav, stamps, readings, depth=20., adjust_depth=False, center_first=False):
    """Consume estimates only. Ignore newer frames without matching navigation."""
    if nav.shape[1] != 9 or policy not in ("fixed", "width", "adaptive", "depth"):
        raise ValueError("Expected a pilot policy and navigation estimates only")
    n = np.searchsorted(stamps, nav[-1, 0]-.01, side="right") // 3
    if not n or nav[-1, 0] - stamps[3*n-1] > .5:
        raise ValueError("Missing current sonar observations")
    t = stamps[1:3*n:3]
    ranges = readings[:3*n].reshape(n, 3, 480).mean(axis=1)
    line = nav[np.searchsorted(nav[:, 0]-.01, t), 7].astype(int)
    xy, offsets, draft = project(pose(nav, t, False), ranges, "20200505")
    corrected, edges, sigma = solve(xy, line, offsets, draft, return_sigma=True)
    lane = int(nav[-1, 7])
    latest = offsets[line == lane, :, 1]
    latest = latest[np.isfinite(latest).sum(axis=1) >= 2]
    width = None
    if len(latest) >= 10:
        spans = np.nanmax(latest, axis=1) - np.nanmin(latest, axis=1)
        width = float(np.percentile(spans, 10))
    matches = int(np.count_nonzero(line[edges[:, 1].astype(int)] == lane))
    action = dict(lane=lane, y_m=y, last_ping_s=float(stamps[3*n-1]), pings=int(3*n),
                  width_p10_m=width, sigma_m=float(sigma), matches=matches,
                  shift_m=(corrected[-1]-xy[-1]).tolist(),
                  next_y_m=next_line(policy, y, width, sigma, matches, center_first))
    if policy == "depth" or adjust_depth:
        action.update(depth_m=depth, next_depth_m=next_depth(y, depth, width, center_first))
    return action


def run_decision():
    start = time.monotonic()
    policy = Path("policy.txt").read_text().strip()
    y, z = np.loadtxt("waypoints.txt")[-1, 1:3]
    decision = decide(policy, y, np.loadtxt("observations.txt"), *native(Path(".")),
                      depth=float(-z-.19), adjust_depth=Path("adjust-depth").exists(),
                      center_first=Path("center-first").exists())
    decision["processing_s"] = time.monotonic()-start
    with open("decisions.jsonl", "a") as log:
        print(json.dumps(decision, allow_nan=False), file=log)
    with open("response.txt", "w") as output:
        response = [*decision["shift_m"], decision["next_y_m"]]
        if "next_depth_m" in decision:
            response.append(decision["next_depth_m"])
        print(*response, file=output)
    return decision


def serve(address):
    """Run the line planner in a second terminal of the same Linux container."""
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(address)
        try:
            server.listen(1)
            print("Pilot ready", Path.cwd(), flush=True)
            while True:
                connection, _ = server.accept()
                with connection:
                    connection.settimeout(5)
                    if connection.recv(1024) != os.fsencode(Path.cwd()):
                        raise RuntimeError("Guide and pilot must use the same survey folder")
                    action = run_decision()
                    print(json.dumps(action, allow_nan=False), flush=True)
                    connection.sendall(b"ok")
                    if action["next_y_m"] == 99:
                        return
        finally:
            Path(address).unlink(missing_ok=True)


def request(address):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(85)
        client.connect(address)
        client.sendall(os.fsencode(Path.cwd()))
        if client.recv(2) != b"ok":
            raise RuntimeError("External pilot did not complete the decision")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="wait for Guide requests on ICE_PILOT_SOCKET")
    args = parser.parse_args()
    address = os.environ.get("ICE_PILOT_SOCKET")
    if args.serve:
        if not address:
            parser.error("Set ICE_PILOT_SOCKET in both terminals")
        serve(address)
    elif address:
        request(address)
    else:
        run_decision()
