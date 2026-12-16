"""Offline translation-only ice draft registration and odometry graph."""
from typing import NamedTuple

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

CELL = .4  # metres


class Submap(NamedTuple):
    origin: np.ndarray
    cells: np.ndarray
    ping: np.ndarray
    levels: list
    track: np.ndarray
    xyz: np.ndarray


def _map(xy, ids, offsets, draft, track):
    """Bilinear splat onto a world-aligned lattice, retaining ping provenance."""
    points = (xy[ids, None] + offsets[ids]) / CELL
    valid = np.isfinite(draft[ids]) & np.isfinite(points).all(axis=2)
    if not valid.any():
        return
    points = points[valid]
    z = draft[ids][valid]
    ping = ids[np.nonzero(valid)[0]]
    origin = np.floor(points.min(axis=0)).astype(int) - 4
    points -= origin
    shape = tuple(points.max(axis=0).astype(int) + 6)
    base = points.astype(int)
    frac = points - base
    mass, height, time = np.zeros((3,) + shape)
    for corner in np.ndindex(2, 2):
        idx = np.ravel_multi_index((base + corner).T, shape)
        w = np.prod(np.where(corner, frac, 1-frac), axis=1)
        for grid, value in ((mass, w), (height, w*z), (time, w*ping)):
            grid += np.bincount(idx, value, minlength=grid.size).reshape(shape)
    cells = np.argwhere(mass > .1)
    pings = gaussian_filter(time, 1.) / np.maximum(gaussian_filter(mass, 1.), 1e-9)
    levels = []
    for sigma in (2., 1.):
        support = gaussian_filter(mass, sigma)
        field = gaussian_filter(height, sigma) / np.maximum(support, 1e-9)
        levels.append(np.stack([field, *np.gradient(field), support]))
    # One measured centroid per occupied cell, in metres.
    idx = np.ravel_multi_index(np.rint(points).astype(int).T, shape)
    count = np.bincount(idx, minlength=mass.size)
    xyz = np.full((mass.size, 3), np.nan)
    occupied = count > 0
    x, y = ((points + origin)*CELL).T
    for axis, value in enumerate((x, y, z)):
        total = np.bincount(idx, value, minlength=mass.size)
        xyz[occupied, axis] = total[occupied] / count[occupied]
    return Submap(origin, cells + origin, pings, levels, track, xyz.reshape(shape + (3,)))


def _icp(a, b, cells, shift):
    """Match b to a in XYZ with depth and attitude held fixed."""
    local = cells-a.origin
    target = a.xyz[tuple(local.T)]
    valid = np.isfinite(target[:, 2])
    target = target[valid]
    i, j = local[valid].T
    slope = a.levels[-1][1:3, i, j].T / CELL
    normals = np.column_stack((-slope, np.ones(len(slope))))
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    tree = cKDTree(target)
    source = b.xyz[tuple((cells-b.origin).T)]
    source = source[np.isfinite(source[:, 2])]
    for _ in range(3):
        moved = source + np.r_[shift, 0.]
        distance, idx = tree.query(moved, distance_upper_bound=2*CELL)
        ok = np.isfinite(distance)
        if ok.sum() < 160:
            return
        match = idx[ok]
        normal = normals[match]
        residual = np.sum(normal * (moved[ok]-target[match]), axis=1)
        scale = max(.015, np.median(abs(residual))*2)
        keep = abs(residual) < 2*scale
        if keep.sum() < 160:
            return
        jac = normal[keep, :2]
        step, _, _, singular = np.linalg.lstsq(jac, residual[keep], rcond=None)
        if singular[-1]**2 < max(.025*singular[0]**2, len(jac)*.01**2):
            return
        shift -= step
        if np.linalg.norm(shift) > 2:
            return
        if np.linalg.norm(step) < .01*CELL:
            break
    if np.linalg.norm(step) <= .1*CELL:
        return shift, scale**2 / singular[-1]**2


def _register(a, b, cells):
    # Warp both surfaces halfway to avoid favouring either sampling pattern.
    delta = np.zeros(2)
    for left, right in zip(a.levels, b.levels):
        for _ in range(7):
            u, v = [
                np.array([map_coordinates(layer, coords.T, order=1) for layer in grid])
                for grid, coords in ((left, cells-a.origin+delta/2),
                                     (right, cells-b.origin-delta/2))
            ]
            ok = (u[3] > .2) & (v[3] > .2)
            if ok.sum() < 160:
                return
            residual = (u[0]-v[0])[ok]
            jac = ((u[1:3]+v[1:3])[:, ok]/2).T
            scale = max(.015, np.median(abs(residual))*2)
            weighted = jac.T / (1 + (residual/scale)**2)
            normal = weighted @ jac
            lo, hi = np.linalg.eigvalsh(normal)
            if lo < max(.025*hi, ok.sum()*(.01*CELL)**2):
                return
            step = np.linalg.solve(normal, weighted @ residual)
            delta -= step
            if np.linalg.norm(delta)*CELL > 2:
                return
            if np.linalg.norm(step) < .01:
                break
    if np.linalg.norm(step) > .1 or not np.corrcoef(u[0, ok], v[0, ok])[0, 1] >= .9:
        return
    # Approximate inverse variance with a floor for within-window motion.
    result = _icp(a, b, cells, delta*CELL)
    if result is not None:
        shift, variance = result
        return shift, 1 / (.05**2 + max(variance, CELL**2 * scale**2 / lo))


def _edges(maps):
    for k, a in enumerate(maps):
        for b in maps[k+1:]:
            if (np.any(a.origin + a.levels[0].shape[1:] <= b.origin) or
                    np.any(b.origin + b.levels[0].shape[1:] <= a.origin)):
                continue
            local = a.cells-b.origin
            valid = ((local >= 0) & (local < b.levels[0].shape[1:])).all(axis=1)
            idx = np.flatnonzero(valid)
            idx = idx[b.levels[-1][3][tuple(local[idx].T)] > .2]
            if len(idx) < 160:
                continue
            # Group common cells into ~30 m sections of the first lane.
            # Use the vehicle track, independent of swath orientation.
            track = a.track
            distance = (a.cells[idx]-a.cells[idx[0]]) @ track * CELL
            bins = np.floor((distance-distance.min())/30)
            for group in np.unique(bins):
                subset = idx[bins == group]
                if len(subset) < 160:
                    continue
                cells = a.cells[subset]
                result = _register(a, b, cells)
                if result is None:
                    continue
                shift, weight = result
                i, j = (int(np.median(m.ping[tuple((cells-m.origin).T)]))
                        for m in (a, b))
                yield i, j, *shift, weight


def solve(xy, line, offsets, draft, *, return_sigma=False):
    """Return corrected XY and (i, j, correction_x, correction_y, precision).

    Optionally append approximate final per-axis position sigma in metres.
    """
    maps = []
    for lane in np.unique(line[line >= 0]):
        ids = np.flatnonzero(line == lane)
        track = xy[ids[-1]]-xy[ids[0]]
        if np.linalg.norm(track) < 1:
            continue
        grid = _map(xy, ids, offsets, draft, track/np.linalg.norm(track))
        if grid:
            maps.append(grid)
    edges = np.array(list(_edges(maps)), float).reshape(-1, 5)

    # Eliminate intermediate odometry nodes. Brownian drift variance grows
    # with distance (0.3 m RMS over 400 m). Fix the first correction to zero.
    drift = .3**2 / 400
    distances = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    if not len(edges):
        result = xy.copy(), edges
        return (*result, np.sqrt(drift * distances.sum())) if return_sigma else result
    arc = np.r_[0., np.cumsum(np.maximum(.001, distances))]
    nodes, ends = np.unique(np.r_[0, edges[:, :2].astype(int).ravel()], return_inverse=True)
    n = len(nodes)-1
    pairs = np.vstack((np.column_stack((np.arange(n), np.arange(n)+1)), ends[1:].reshape(-1, 2)))
    graph = coo_matrix((np.tile([-1., 1.], len(pairs)),
                        (np.arange(len(pairs)).repeat(2), pairs.ravel())),
                       shape=(len(pairs), n+1)).tocsr()[:, 1:]
    target = np.vstack((np.zeros((n, 2)), edges[:, 2:4]))
    weights = np.r_[1 / (drift * np.diff(arc[nodes])), edges[:, 4]]
    for _ in range(4):
        lhs = graph.multiply(weights[:, None]).T
        information = (lhs @ graph).tocsc()
        correction = spsolve(information, lhs @ target)
        error = np.linalg.norm((graph @ correction-target)[n:], axis=1)
        weights[n:] = edges[:, 4] / np.maximum(1., error/.12)
    corrected = xy + np.column_stack([np.interp(arc, arc[nodes], np.r_[0., c])
                                 for c in correction.T])
    if return_sigma:
        last = np.zeros(n)
        last[-1] = 1.
        variance = spsolve(information, last)[-1] + drift * distances[nodes[-1]:].sum()
        return corrected, edges, np.sqrt(variance)
    return corrected, edges
