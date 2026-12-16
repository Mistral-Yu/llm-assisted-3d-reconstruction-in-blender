"""Constrain authored primitives to reviewed, locally planar scan samples."""
import numpy as np

from alignment.fit_support_plane import fit_plane


class Hold(ValueError):
    """Insufficient observations for a coherent placement."""


def unit(a):
    length = np.linalg.norm(a)
    if not np.isfinite(length) or length <= 0:
        raise ValueError("Invalid direction or degenerate geometry")
    return a / length


def direction(points, feature):
    if len(points) < 3:
        normal = np.asarray(feature["normal"], float)
        if normal.shape != (3,):
            raise ValueError("Expected a 3-vector")
        return unit(normal)
    edges = np.roll(points, -1, axis=0) - points
    n = unit(np.cross(edges[0], edges[1]))
    if np.any(np.cross(edges, np.roll(edges, -1, axis=0)) @ n <= 0):
        raise ValueError("Provide ordered convex faces")
    return n


def probes(points, radius, *, steps=None):
    """Sample vertices, edges and the interior. Do not just snap endpoints."""
    if len(points) == 1:
        return points
    total = steps or max(2, int(np.ceil(np.linalg.norm(np.ptp(points, axis=0))/radius)))
    if total > 64:
        raise Hold("Split the region into smaller features")
    if len(points) == 2:
        return np.linspace(*points, total + 1)
    result = []
    for i in range(1, len(points)-1):
        a, b, c = points[[0, i, i+1]]
        j, k = np.triu_indices(total+1)
        result.append(a + (k-j)[:, None]*(b-a)/total + j[:, None]*(c-a)/total)
    return np.unique(np.vstack(result), axis=0)


def fit(samples, probes_xyz, n, radius, move, noise):
    xyz = np.asarray(samples, float)
    if xyz.ndim != 2 or xyz.shape[1] != 3 or len(xyz) < 12:
        raise Hold("Too few local observations")
    xyz = np.unique(xyz, axis=0)
    if len(xyz) < 12 or not np.isfinite(xyz).all():
        raise Hold("Too few distinct finite samples")
    try:
        result = fit_plane(xyz, noise, trials=72)
    except ValueError as exc:
        raise Hold(str(exc)) from exc
    normal, center = np.array(result['normal']), np.array(result['origin'])
    if abs(n @ normal) < np.cos(np.deg2rad(20)):
        raise Hold("Surface orientation conflicts with the guide")
    if min(result['fit_in_plane_stddev']) < max(noise, .07*radius):
        raise Hold("Insufficient two-dimensional spread")
    distance = (xyz-center) @ normal
    valid = abs(distance) <= noise
    if valid.mean() < .65:
        raise Hold("Mixed or noisy surfaces")
    if np.max(abs((probes_xyz-center) @ normal)) > move:
        raise Hold("Surface outside movement budget")
    # A strong secondary sheet can hide behind a dominant plane.
    for sign in (-1, 1):
        other = np.sort(sign*distance[sign*distance > 2*noise])
        if len(other) >= 6:
            peak = np.max(np.searchsorted(other, other+noise, side='right')-np.arange(len(other)))
            if peak >= max(6, .1*len(xyz)):
                raise Hold("Competing depth layer")
    if normal @ n < 0:
        normal = -normal
    return center, normal, xyz[valid], result['inlier_rms']


def check_support(samples, locations, radius):
    # Use local distances so a hole in a well-fitted plane stays a hole.
    for p in locations:
        delta = samples-p
        if np.count_nonzero(np.einsum('ij,ij->i', delta, delta) <= radius**2) < 3:
            raise Hold("Missing evidence along the feature")


def solve(points, spec, sample):
    """The callback samples a working-frame cloud or casts into a triangle mesh."""
    radius, move, noise = [float(spec[k]) for k in ('radius', 'max_move', 'tolerance')]
    if not np.isfinite([radius, move, noise]).all() or not 0 < noise < min(move, radius):
        raise ValueError("Require 0 < tolerance < min(radius, max_move)")
    if spec.get("region_verified") is not True:
        raise Hold("Check the local surface against photos first")
    if not spec.get('features'):
        raise ValueError("Specify at least one feature")
    points = np.asarray(points, float)
    if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
        raise ValueError("Expected finite world coordinates")
    constraints, planes, records = {}, [], []
    for item in spec['features']:
        ids = item['vertices']
        if (not 1 <= len(ids) <= 4 or len(set(ids)) != len(ids)
                or any(type(i) is not int or not 0 <= i < len(points) for i in ids)):
            raise ValueError("Use distinct indices for a point, edge, triangle or quad")
        pts = points[ids]
        n = direction(pts, item)
        if np.ptp(pts @ n) > noise:
            raise Hold("Guide is not planar or tangent to the requested direction")
        guide = probes(pts, radius)
        xyz = sample(guide, n, radius, move)
        center, normal, support, rms = fit(xyz, guide, n, radius, move, noise)
        for i in ids:
            constraints.setdefault(i, []).append((normal, normal @ (center-points[i])))
        planes.append((ids, normal, support))
        records.append(dict(vertices=ids, radius=radius, rms=float(rms), inliers=len(support),
                            origin=center.tolist(), normal=normal.tolist()))
    positions = points.copy()
    for i, equations in constraints.items():
        a = np.array([e[0] for e in equations])
        b = np.array([e[1] for e in equations])
        # Minimum displacement leaves unsupported tangent directions unchanged.
        delta = np.linalg.lstsq(a, b, rcond=.12)[0]
        if np.linalg.norm(delta) > move or max(abs(a @ delta-b)) > noise:
            raise Hold("Inconsistent intersection or movement beyond budget")
        positions[i] += delta
    for ids, normal, support in planes:
        pts = positions[ids]
        if len(ids) >= 3 and direction(pts, {}) @ normal < .95:
            raise Hold("Collapsed or flipped face")
        if len(ids) > 1:
            old = np.roll(points[ids], 1, axis=0)-points[ids]
            new = np.roll(pts, 1, axis=0)-pts
            if np.any((old*new).sum(1) <= .5*(old*old).sum(1)):
                raise Hold("Collapsed edge")
        check_support(support, probes(pts, radius), radius)
    return positions, records
