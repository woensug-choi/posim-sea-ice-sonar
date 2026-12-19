"""Save timestamped POSIM ROS 2 streams with at most one second between frames."""
import argparse
from functools import partial
from pathlib import Path
from time import monotonic

SECOND = 1_000_000_000
TOPICS = {
    "sonar": "/model/bluerov2_heavy_multibeam_sonar/multibeam_sonar/sonar_image",
    "onboard": "/ice/onboard",
    "observer": "/ice/observer",
}


def ppm(msg):
    encoding = msg.encoding.lower()
    if encoding not in ("rgb8", "bgr8"):
        raise ValueError(f"unsupported image encoding {msg.encoding}")
    row = msg.width * 3
    if row <= 0 or msg.height <= 0 or msg.step < row or len(msg.data) != msg.height * msg.step:
        raise ValueError("invalid image dimensions, step or payload length")
    data = memoryview(msg.data)
    if row != msg.step:
        data = b"".join(data[i:i+row] for i in range(0, len(data), msg.step))
    pixels = bytearray(data)
    if encoding == "bgr8":
        pixels[0::3], pixels[2::3] = pixels[2::3], pixels[0::3]
    return f"P6\n{msg.width} {msg.height}\n255\n".encode() + pixels


def save(folder, previous, msg):
    stamp = msg.header.stamp
    ns = stamp.sec * SECOND + stamp.nanosec
    if not 0 <= ns < 10**12 or ns <= previous or ns - max(previous, 0) > SECOND:
        raise ValueError(f"{folder.name}: stale, sparse or invalid timestamps {previous} -> {ns}")
    path = folder / f"{ns:012d}.ppm"
    temp = path.with_suffix(".tmp")
    temp.write_bytes(ppm(msg))
    temp.replace(path)
    return ns


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--until", type=float, default=40)
    parser.add_argument("--timeout", type=float, default=900, help="wall seconds")
    args = parser.parse_args()
    if not 0 < args.until < 1000 or not 0 < args.timeout < float("inf"):
        parser.error("expected 0 < until < 1000 and finite positive timeout")

    import rclpy
    from sensor_msgs.msg import Image

    args.folder.mkdir(parents=True)
    latest = dict.fromkeys(TOPICS, -1)
    counts = dict.fromkeys(TOPICS, 0)
    target = args.until * SECOND

    def receive(name, msg):
        if latest[name] < target:
            latest[name] = save(args.folder / name, latest[name], msg)
            counts[name] += 1

    rclpy.init(args=[])
    node = rclpy.create_node("ice_sensor_recorder")
    try:
        for name, topic in TOPICS.items():
            (args.folder / name).mkdir()
            # Both the POSIM sonar and camera bridges publish RELIABLE images.
            # BEST_EFFORT loses fragmented RGB frames on Docker Desktop.
            node.create_subscription(Image, topic, partial(receive, name), 10)
        print("READY", args.folder, flush=True)
        deadline = monotonic() + args.timeout
        while min(latest.values()) < target:
            if not rclpy.ok() or monotonic() >= deadline:
                raise RuntimeError(f"incomplete streams at {latest}")
            rclpy.spin_once(node, timeout_sec=0.25)
        print("COMPLETE", flush=True)
    finally:
        print("counts", counts, "latest_ns", latest, flush=True)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
