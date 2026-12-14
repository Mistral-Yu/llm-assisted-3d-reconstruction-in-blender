"""Optional silhouette-only reference. No mesh, depth map or point cloud is read."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys

import numpy as np
from scipy import ndimage as ndi
from scipy.optimize import linprog

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contours.constraints import WeakEvidence
from contours.contour_solver import NEAR_COS, _direction, _folds, usable_views


def _bounds(views, margin):
    # Intersect viewing pyramids of the complete mask bounding boxes. Work in
    # a centered frame scaled from the images to avoid a world-unit tolerance.
    rays, planes, centers = [], [], []
    for v in views:
        p = np.asarray(v.camera, float)
        if p.shape != (3, 4) or not np.isfinite(p).all() or np.linalg.matrix_rank(p) < 3:
            raise ValueError(f"{v.name}: invalid projection")
        y, x = np.nonzero(v.mask)
        low = np.array([x.min(), y.min()])-margin-1
        high = np.array([x.max(), y.max()])+margin+2
        mid = (low+high)/2
        normals = p[:2]-mid[:, None]*p[2]
        rays.extend(normals/np.linalg.norm(normals[:, :3], axis=1, keepdims=True))
        planes.extend(p[:2]-high[:, None]*p[2])
        planes.extend(low[:, None]*p[2]-p[:2])
        centers.append((np.linalg.norm(normals[:, :3], axis=1), high-low))
    rays = np.asarray(rays)
    center, _, rank, singular = np.linalg.lstsq(rays[:, :3], -rays[:, 3], rcond=None)
    if rank < 3 or singular[-1] / singular[0] < .04:
        raise WeakEvidence("View directions do not constrain a bounded volume")
    scale = np.median([span*(v.camera[2] @ np.r_[center, 1.])/norm
                       for (norm, span), v in zip(centers, views)])
    if not 0 < scale < np.inf:
        raise WeakEvidence("Mask centers fall behind the cameras")
    planes = np.asarray(planes)
    n = planes[:, :3]
    b = -(planes[:, 3] + n @ center) / scale
    length = np.linalg.norm(n, axis=1)
    # A 3-D LP for each bound. A failed or unbounded intersection is not a model.
    extents = []
    for axis in np.r_[np.eye(3), -np.eye(3)]:
        result = linprog(axis, n/length[:, None], b/length, bounds=(None, None), method="highs")
        if not result.success:
            raise WeakEvidence("Inconsistent or unbounded silhouette intersection")
        extents.append(result.fun)
    lo, hi = np.array(extents[:3]), -np.array(extents[3:])
    return center+scale*lo, center+scale*hi


def _surface(field):
    """March six conforming tetrahedra per active cell; weld crossings by edge ID."""
    from itertools import permutations

    inside = field < 0
    full = ndi.minimum_filter(inside, size=2, origin=-1)
    any_inside = ndi.maximum_filter(inside, size=2, origin=-1)
    start = np.flatnonzero(any_inside != full)
    if not len(start):
        raise WeakEvidence("Silhouettes have no common interior at this resolution")
    # Symmetric boundary extension can repeat the final cells.
    start = start[np.all(np.array(np.unravel_index(start, field.shape)).T < np.array(field.shape)-1, axis=1)]
    values = field.ravel()
    crossings = []
    for a, b, c in permutations((field.shape[1]*field.shape[2], field.shape[2], 1)):
        ids = start[:, None] + [0, a, a+b, a+b+c]
        sign = values[ids] < 0
        count = sign.sum(axis=1)
        # Group vertices by sign. One isolated sign yields a triangle,
        # two and two yield a quad across the four inside-to-outside edges.
        ordered = np.take_along_axis(ids, np.argsort(sign, axis=1), axis=1)
        lone = np.concatenate([ordered[count == 3], ordered[count == 1, ::-1]])
        crossings.append(lone[:, [[0, 1], [0, 2], [0, 3]]])
        quads = ordered[count == 2][:, [[0, 2], [0, 3], [1, 3], [1, 2]]]
        crossings.extend([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
    first, last = np.sort(np.concatenate(crossings), axis=-1).reshape(-1, 2).T
    keys, inverse = np.unique(first*values.size+last, return_inverse=True)
    first, last = np.divmod(keys, values.size)
    left = np.array(np.unravel_index(first, field.shape)).T
    edge = np.array(np.unravel_index(last, field.shape)).T-left
    fraction = values[first]/(values[first]-values[last])
    points = left + edge*np.clip(fraction[:, None], 1.e-4, 1-1.e-4)
    triangles = inverse.reshape(-1, 3)
    a, b, c = points[triangles].transpose(1, 0, 2)
    outward = edge*np.where(values[first, None] < 0, 1, -1)
    flip = np.sum(np.cross(b-a, c-a)*outward[triangles[:, 0]], axis=1) < 0
    triangles[flip] = triangles[flip, ::-1]
    i, j = triangles.ravel(), np.roll(triangles, -1, axis=1).ravel()
    keys = np.minimum(i, j)*len(points) + np.maximum(i, j)
    _, counts = np.unique(keys, return_counts=True)
    return points, triangles, int(np.count_nonzero(counts != 2))


def coverage(views, vertices):
    """Compare depth support and proxy extent to observed silhouette spans."""
    center = vertices.mean(axis=0)
    directions, spans = [], []
    for v in views:
        p = v.camera.copy()
        p[:, 3] += p[:, :3] @ center
        if p[2, 3] <= 0:
            raise WeakEvidence("Reference volume behind a camera")
        directions.append(_direction(p))
        y, x = np.nonzero(v.mask)
        # Image extent in the approximate tangent plane at the hull center.
        jac = (p[:2, :3] - p[:2, 3:] * p[2, :3]/p[2, 3])/p[2, 3]
        spans.append(np.max((np.array([np.ptp(x), np.ptp(y)])+1)/np.linalg.norm(jac, axis=1)))
    dirs = np.stack(directions)
    folds = list(_folds(views, dirs))
    weights = 1./((dirs @ dirs.T > NEAR_COS).sum(axis=1))
    weights /= weights.sum()
    support = float(np.linalg.eigvalsh(np.eye(3) - dirs.T @ (dirs * weights[:, None]))[0])
    # A warning for an elongated hull along a poorly constrained viewing ray.
    diameter = 2*np.linalg.norm(vertices-center, axis=1).max()
    ratio = float(diameter/np.max(spans))
    warnings = []
    if len(folds) < 3 or support < .10:
        warnings.append("limited angular coverage")
    if ratio > 2.:
        warnings.append("extent exceeds twice the largest observed span")
    return dict(sectors=len(folds), weakest_support=support, extent_ratio=ratio, warnings=warnings)


def hull(observations, *, resolution=48, margin=.5):
    """Build a rough visual hull from complete masks in a shared camera frame."""
    if not 12 <= resolution <= 160 or not 0 <= margin <= 5:
        raise ValueError("Expected 12–160 cells and 0–5 px of mask tolerance")
    usable, excluded = usable_views(observations)
    views = []
    for v in usable:
        # Convert 0/1 or 0/255 masks before bitwise inversion for the SDF.
        mask = np.asarray(v.mask, dtype=bool)
        if v.outer_only:
            mask = ndi.binary_fill_holes(mask)
        if np.any(mask & ~ndi.binary_erosion(v.valid)):
            excluded[v.name] = "silhouette touches an exclusion or image border"
        else:
            views.append(replace(v, mask=mask, camera=np.asarray(v.camera, float)))
    if len({v.name for v in views}) < 3:
        raise WeakEvidence("Need three or more complete silhouettes")
    low, high = _bounds(views, margin)
    step = float((high-low).max()/resolution)
    if not step > 0:
        raise WeakEvidence("Empty volume")
    origin = low - 2*step
    shape = np.ceil((high-low)/step).astype(int)+5
    field = np.full(np.prod(shape), -np.inf)
    for view in views:
        # A negative pixel distance denotes occupied foreground. Intersection
        # is the maximum over cameras, so one false negative can carve a hole.
        sdf = ndi.distance_transform_edt(~view.mask)-ndi.distance_transform_edt(view.mask)
        for start in range(0, len(field), 65536):
            end = min(start+65536, len(field))
            cells = np.stack(np.unravel_index(np.arange(start, end), shape), axis=1)
            p = (origin+step*cells) @ view.camera[:, :3].T + view.camera[:, 3]
            good = p[:, 2] > 0
            outside = np.full(len(p), float(max(view.mask.shape)))
            uv = p[good, :2]/p[good, 2:]-.5
            outside[good] = ndi.map_coordinates(sdf, uv[:, ::-1].T, order=1, cval=max(view.mask.shape))
            field[start:end] = np.maximum(field[start:end], outside-margin)
    field = field.reshape(shape)
    if any((field.take([0, -1], axis=i) < 0).any() for i in range(3)):
        raise WeakEvidence("Incomplete volume bounds; inspect the camera calibration")
    vertices, triangles, defects = _surface(field)
    vertices = origin + step*vertices
    report = coverage(views, vertices)
    if defects:
        report["warnings"].append("non-manifold boundary")
    report.update(status="hold" if report["warnings"] else "reference_only",
                  views=[v.name for v in views], excluded=excluded, voxel_size=step,
                  nonmanifold_edges=defects, resolution=resolution, margin_px=margin)
    return vertices, triangles, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("part")
    parser.add_argument("output", type=Path, help="New directory for a reference PLY and diagnostic JSON")
    parser.add_argument("--skill-scripts", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--size", type=int, default=224)
    parser.add_argument("--resolution", type=int, default=48)
    parser.add_argument("--margin", type=float, default=.5)
    args = parser.parse_args()
    sys.path.insert(0, str(args.skill_scripts.resolve()))
    from contours.fit_registered import masks
    skipped = {}
    rows = masks(args.manifest, args.part, None, None, None, args.size, skipped=skipped, explicit=True)
    try:
        vertices, faces, report = hull([v for v, _, _ in rows], resolution=args.resolution, margin=args.margin)
    except WeakEvidence as error:
        report = dict(status="hold", warnings=[str(error)], excluded={})
    report["excluded"].update(skipped)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/"report.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    if report["status"] == "hold":
        print("Reference withheld:", ", ".join(report["warnings"]))
        return
    with (args.output/"silhouette-reference.ply").open("x", encoding="ascii") as f:
        f.write(f"ply\nformat ascii 1.0\ncomment provisional visual hull\nelement vertex {len(vertices)}\n")
        f.write("property double x\nproperty double y\nproperty double z\n")
        f.write(f"element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n")
        np.savetxt(f, vertices, fmt="%.16g")
        np.savetxt(f, faces, fmt="3 %i %i %i")
    print(f"Reference only: {len(vertices)} vertices, {len(faces)} faces, "
          f"{report['nonmanifold_edges']} non-manifold edges")


if __name__ == "__main__":
    main()
