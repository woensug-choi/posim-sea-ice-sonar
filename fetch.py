"""Export two Anhaus et al. (2024) MOSAiC v2.0 surveys as native draft[y,x] grids.

https://doi.org/10.1594/PANGAEA.971872 (CC BY 4.0)
https://creativecommons.org/licenses/by/4.0/
"""
import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen

import numpy as np


FILES = {
    "20200107": (
        "PS122_2_19_27_20200107_ROV_MULTIBEAM_v1_new.tab",
        "79453793afec3b661807aad7ccd741cd94afc30c99960016314750b3b93c3b9a",
    ),
    "20200505": (
        "PS122_3_39_20_20200505_ROV_MULTIBEAM_v1_new.tab",
        "86e8bd92e921943d6a3e3d4f196b1bbb4bdf5dfe697ce9f31279c9ad3e296389",
    ),
}


def _fetch(path, url, expected):
    cached = path.exists()
    if cached:
        raw = path.read_bytes()
    else:
        with urlopen(url, timeout=90) as response:
            raw = response.read()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {path.name}")
    if not cached:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return path


def paper_figure(directory) -> Path:
    # Anhaus et al. (2025), Figure 5, DOI 10.1038/s41597-025-05223-1 (CC BY 4.0).
    return _fetch(
        directory / "paper_fig5.png",
        "https://media.springernature.com/full/springer-static/image/"
        "art%3A10.1038%2Fs41597-025-05223-1/MediaObjects/41597_2025_5223_Fig5_HTML.png",
        "5f87144c9c15a8915bc4c637feab0d467aec2cc9b92c4ecfc9a5f96222e1fbc2",
    )


def export(directory):
    for date, (filename, expected) in FILES.items():
        url = f"https://download.pangaea.de/dataset/971872/files/{filename}"
        path = _fetch(directory / filename, url, expected)

        # Relative X and Y in metres. The published spacing varies by axis and date.
        x_raw, y_raw, values = np.loadtxt(path, skiprows=1).T
        x, ix = np.unique(x_raw, return_inverse=True)
        y, iy = np.unique(y_raw, return_inverse=True)
        draft = np.full((y.size, x.size), np.nan)
        draft[iy, ix] = values  # Retain negative observations. Only absent cells are NaN.
        if np.isfinite(draft).sum() != values.size:
            raise ValueError(f"Duplicate coordinates or nonfinite draft in {filename}")
        np.savez(directory / f"{date}.npz", x=x, y=y, draft=draft)
        print(date, draft.shape, values.size, "samples", expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    export(directory)
    paper_figure(directory)
