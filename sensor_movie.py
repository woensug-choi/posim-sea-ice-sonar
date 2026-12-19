"""Compose timestamped POSIM PPM streams and Guide estimates with fig5b/video/film.lock."""
import argparse
from functools import cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

NS = 1_000_000_000
FPS = 24
SPEED = 3
MAX_GAP = 350_000_000
INK, MUTED, AQUA = "#f0fbff", "#adcedc", "#84e8dd"


def synchronize(stamps, ticks, name):
    """Return the latest causal index for each movie tick, in integer nanoseconds."""
    if not len(stamps) or np.any(np.diff(stamps) <= 0):
        raise ValueError(f"{name}: missing or unordered samples")
    indices = np.searchsorted(stamps, ticks, side="right") - 1
    if indices[0] < 0:
        raise ValueError(f"{name}: no sample at or before start")
    selected = stamps[indices[0]:indices[-1] + 1]
    gaps = np.diff(np.append(selected, ticks[-1]))
    if np.any(gaps > MAX_GAP):
        t = selected[np.argmax(gaps)] / NS
        raise ValueError(f"{name}: gap over 0.35 s after {t:.6f} s")
    return indices


def sonar_bounds(paths):
    boxes = []
    for path in dict.fromkeys(paths):
        with Image.open(path) as image:
            box = image.getbbox()
            if box:
                boxes.append(box)
    if not boxes:
        raise ValueError("No non-black sonar pixels")
    left, top, right, bottom = zip(*boxes)
    return min(left), min(top), max(right), max(bottom)


@cache
def font(size, bold):
    apple = Path("/System/Library/Fonts/AppleSDGothicNeo.ttc")
    if apple.exists():
        return ImageFont.truetype(str(apple), size, index=6 if bold else 2)
    weight = "Bold" if bold else "Regular"
    return ImageFont.truetype(f"NotoSansCJK-{weight}.ttc", size, index=1)


def render(paths, bounds, track, center, scale, t):
    canvas = Image.new("RGB", (1920, 768), "#061e2c")
    draw = ImageDraw.Draw(canvas)

    def label(x, y, value, size=25, color=INK, anchor="lm", bold=False):
        draw.text((x, y), value, color, font(size, bold), anchor=anchor)

    with Image.open(paths["observer"]) as view:
        if view.size != (960, 768):
            raise ValueError(f"Expected 960x768 observer, got {view.size}")
        canvas.paste(view, (0, 0))
    for name, x, y, w, h in (("sonar", 980, 58, 920, 292), ("onboard", 980, 415, 448, 252)):
        with Image.open(paths[name]) as image:
            source = image.crop(bounds) if name == "sonar" else image
            fitted = ImageOps.pad(source, (w, h), color="black")
            canvas.paste(fitted, (x, y))
    label(982, 30, "상향 소나", 32, bold=True)
    label(1898, 30, "상대 반사 강도", 25, MUTED, "rm")
    label(982, 385, "기체 카메라", 29, bold=True)
    label(1452, 385, "추정 경로", 29, bold=True)
    label(1898, 385, "평면도", 23, MUTED, "rm")
    for y in (360, 684):
        draw.line((980, y, 1900, y), "#335361", 2)

    # Same pixels per metre in X and Y, fixed throughout the segment.
    draw.rectangle((1452, 415, 1900, 667), "#0b293a")
    label(1465, 439, "↑ Y", 22, MUTED)
    label(1886, 642, "X →", 22, MUTED, "rm")
    bar = next(m for m in (100, 50, 20, 10, 5, 2, 1, .5, .2, .1) if scale * m <= 125)
    draw.line((1466, 651, 1466 + scale * bar, 651), MUTED, 3)
    label(1466, 630, f"{bar} m", 21, MUTED)
    pixels = (track[:, :2] - center) * [scale, -scale] + [1676, 537]
    draw.line([tuple(p) for p in pixels], AQUA, 5)
    x, y = pixels[-1]
    draw.ellipse((x - 8, y - 8, x + 8, y + 8), "#ffd15e")
    x, y, z = track[-1]
    depth = -z - .19  # Pressure reference 19 cm above base_link, as in pilot.py.
    label(982, 725, f"시뮬레이션  {t:.2f} s   ×3", 27, AQUA, bold=True)
    label(1898, 725, f"X  {x:.2f} m     Y  {y:.2f} m     수심  {depth:.2f} m", 27, INK, "rm")
    return canvas


def compose(folder, start, seconds, output, preview):
    ticks = round(start * NS) + np.arange(0, round(seconds * NS), NS * SPEED // FPS)
    if not len(ticks):
        raise ValueError("Duration must be positive")
    nav = np.loadtxt(folder / "nav.txt", usecols=(0, 1, 2, 3), ndmin=2)
    if not np.isfinite(nav).all():
        raise ValueError("Invalid navigation estimate")
    indices = synchronize(np.rint(nav[:, 0] * NS).astype(np.int64), ticks, "nav")
    track = nav[indices[0]:indices[-1] + 1, 1:]
    center = (track.min(axis=0) + track.max(axis=0))[:2] / 2
    scale = min(400 / max(1, np.ptp(track[:, 0])), 140 / max(1, np.ptp(track[:, 1])))
    streams = {}
    for name in ("observer", "onboard", "sonar"):
        paths = sorted((folder / "frames" / name).glob("*.ppm"), key=lambda p: int(p.stem))
        stamps = np.array([int(p.stem) for p in paths])
        streams[name] = [paths[i] for i in synchronize(stamps, ticks, name)]
    bounds = sonar_bounds(streams["sonar"])

    def frame(i):
        paths = {name: files[i] for name, files in streams.items()}
        return render(paths, bounds, track[:indices[i] - indices[0] + 1], center, scale, ticks[i] / NS)

    if preview:
        frame(len(ticks) // 2).save(preview)
    if output:
        import imageio_ffmpeg

        writer = imageio_ffmpeg.write_frames(str(output), (1920, 768), fps=FPS,
                                            codec="libx264", quality=9)
        writer.send(None)
        try:
            for i in range(len(ticks)):
                writer.send(frame(i).tobytes())
        finally:
            writer.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--start", type=float, default=4)
    parser.add_argument("--seconds", type=float, default=36)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--preview", type=Path, help="Save midpoint PNG")
    args = parser.parse_args()
    if not args.output and not args.preview:
        parser.error("Provide --output or --preview")
    compose(**vars(args))
