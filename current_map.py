"""Build a steady 5 May flow scenario from Ocean City ADCP and local ice draft."""
import argparse
import json
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from scipy.ndimage import gaussian_filter

from fetch import _fetch

DAY = np.datetime64("2020-05-05T00:00:00")


def profiles(data):
    from netCDF4 import Dataset

    path = _fetch(data / "934792.nc",
                  "https://download.pangaea.de/dataset/934792/files/MOSAiC_ADCP75_SN15964.nc",
                  "5773548fba16f5fc5c0159a6ccbe89064c5af88c90a8a8e664268c1734a477ae")
    with Dataset(path) as ds:
        # The TIME variable uses MATLAB serial days. 1970-01-01 is day 719529.
        t = np.datetime64("1970-01-01T00:00:00") + np.rint(
            (ds["TIME"][:].filled(np.nan)-719529)*86400).astype("timedelta64[s]")
        j, = np.flatnonzero(ds["DEPTH"][:] == 22)
        rows = ((t >= DAY+np.timedelta64(455, "m")) & (t <= DAY+np.timedelta64(778, "m"))
                & (ds["quality_flag"][:, j].filled(np.nan) == 0))
        uv = np.column_stack([(ds[key][rows, j] - ds[key+"_ice"][rows]).filled(np.nan)
                              for key in ("u", "v")])
    if not len(uv) or not np.isfinite(uv).all():
        raise ValueError("Missing quality-controlled ADCP samples")
    return t[rows], uv


def scale(draft, support, roi):
    # Idealized continuity in a 20 m layer, with a 2 m reference draft.
    # Re-normalize so the inferred spatial structure adds no net speed in the ROI.
    weight = gaussian_filter(support.astype(float), 1)
    smooth = gaussian_filter(np.where(support, draft, 0.), 1)
    local = np.divide(smooth, weight, out=np.full_like(smooth, 2.), where=weight > .1)
    relative = 18/(20-local)
    return relative/relative[roi].mean()


def create(data, folder):
    times, uv = profiles(data)
    axis = np.arange(-350, 351, 5)
    x, y = np.meshgrid(axis, axis)
    roi = (abs(x) <= 60) & (abs(y) <= 60)
    with np.load(data / "20200505.npz") as f:
        draft = f["draft"]
        # Aggregate only measured values into 5 m cells before smoothing.
        rows, cols = np.where((draft >= 0) & (draft <= 18))
        bins = np.arange(-352.5, 354., 5)
        args = f["y"][rows], f["x"][cols], bins
        count = np.histogram2d(*args)[0]
        total = np.histogram2d(*args, weights=draft[rows, cols])[0]
    mask = count > 0
    mean = np.divide(total, count, out=np.zeros_like(total), where=mask)
    # Scenario assumption: east maps to +X and north to +Y. Floe yaw is unknown.
    field = scale(mean, mask, roi)[:, :, None] * uv.mean(axis=0)
    np.testing.assert_allclose(field[roi].mean(axis=0), uv.mean(axis=0), atol=1e-9)
    folder.mkdir(exist_ok=True, parents=True)
    np.savetxt(folder / "flow.txt", field.reshape(-1, 2), fmt="%.9f",
               header="141 -350 -350 5", comments="")
    speed, scenario = np.linalg.norm(uv, axis=1), np.linalg.norm(field, axis=2)
    result = dict(source="PANGAEA.934792, QC 0, velocity minus ice drift, 22 m",
                  scenario="Assume X east and Y north. Steady, spatial modulation by draft.",
                  profiles=len(uv), mean_uv_m_s=uv.mean(axis=0).tolist(),
                  speed_min_median_max_m_s=np.percentile(speed, [0, 50, 100]).tolist(),
                  roi_min_max_m_s=np.percentile(scenario[roi], [0, 100]).tolist(),
                  measurements=[dict(time=str(t), east_m_s=u, north_m_s=v)
                                for t, (u, v) in zip(times, uv)])
    (folder / "flow.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    fig = Figure(figsize=(13.4, 5.8), layout="constrained")
    FigureCanvasAgg(fig)
    ref, proxy = fig.subplots(1, 2, width_ratios=[1, 1.25])
    fig.suptitle("MOSAiC   /   5 May 2020     •     Ice-relative water velocity", weight="bold", fontsize=16)
    h = (times-DAY).astype(float)/3600
    ref.plot(h, speed, "o-", color="#1f4677", lw=2, label="Speed")
    ref.plot(h, uv[:, 0], "--", color="#008b84", label="East")
    ref.plot(h, uv[:, 1], "-.", color="#cd5d20", label="North")
    ref.axhline(0, color="#777777", lw=.6)
    ref.grid(alpha=.22)
    ref.legend(ncols=3, loc="lower left", fontsize=9)
    ref.set(title="Measured at one station   /   22 m depth", xlim=(7.5, 13),
            ylim=(-.12, .18), xlabel="UTC [hour]", ylabel="Velocity [m/s]")
    show = proxy.pcolormesh(x, y, np.where(mask, scenario, np.nan), shading="nearest", cmap="viridis")
    pick = np.s_[::9, ::9]
    use = mask[pick]
    proxy.quiver(x[pick][use], y[pick][use], *field[pick][use].T,
                 color="white", width=.004, scale=2.9)
    proxy.plot([-60, 60, 60, -60, -60], [-60, -60, 60, 60, -60], color="#ffbc42", lw=1.6)
    proxy.set(title="Modelled flow   /   assumed axes, 120 m test box",
              xlim=(-330, 350), ylim=(-320, 320), xlabel="Floe X [m]", ylabel="Floe Y [m]", aspect="equal")
    fig.colorbar(show, ax=proxy, label="Scenario speed [m/s]", shrink=.83)
    fig.supxlabel("Baumann & Fer (2021), PANGAEA.934792    •    Anhaus et al. (2024), PANGAEA.971872"
                  "    •    Derived data, CC BY 4.0", fontsize=10)
    fig.savefig(folder / "flow.png", dpi=180)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("folder", type=Path)
    create(**vars(parser.parse_args()))
