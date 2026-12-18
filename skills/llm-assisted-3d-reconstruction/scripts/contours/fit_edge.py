"""Propose a local correction to reviewed straight mesh edges in registered views."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi
from scipy.optimize import least_squares

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from image_pixels import load_pixels
from inspection.compare_views import LUMA
from view_registration import require_measurement_camera

from contours.constraints import WeakEvidence, observable_axes
from contours.contour_solver import _area_vectors, admissible, pixel_camera, project
from contours.deformation import local_positions, taper


def line_frame(pair):
    delta = pair[1] - pair[0]
    length = np.linalg.norm(delta)
    if length < 16:
        raise WeakEvidence("Line too short in this view")
    return np.array([-delta[1], delta[0]]) / length, length


def trace(rgb, valid, uv, window):
    """Follow the coherent intensity transition normal to a projected segment."""
    normal, length = line_frame(uv)
    t = np.linspace(0.12, 0.88, min(72, int(length / 2)))
    offsets = np.arange(-window - 3, window + 4)
    samples = uv[0] + t[:, None] * (uv[1] - uv[0])
    xy = samples[:, None] + offsets[None, :, None] * normal
    coords = (xy[..., ::-1] - 0.5).transpose(2, 0, 1)
    good = ndi.map_coordinates(valid, coords, order=0).all(1)
    profile = np.stack(
        [ndi.map_coordinates(channel, coords, order=1, output=float) for channel in rgb.transpose(2, 0, 1)],
        axis=-1,
    )
    gray = profile @ LUMA
    slope = ndi.gaussian_filter1d(gray, 1.15, order=1, axis=1)
    peak = np.abs(slope)
    idx = peak.argmax(1)
    strength = peak[np.arange(len(t)), idx]
    rival = np.where(np.abs(np.arange(len(offsets)) - idx[:, None]) > 3, peak, 0).max(1)
    good &= (strength > 4) & (rival < 0.8 * strength) & (abs(offsets[idx]) < window)
    polarity = np.sign(slope[np.arange(len(t)), idx])
    good &= polarity == np.sign(polarity[good].sum())
    if good.sum() < len(t) * 0.5 or np.ptp(t[good]) < 0.45:
        raise WeakEvidence("Weak, competing or occluded transitions")
    # A continuous line must also agree along the segment.
    x, y = t[good], offsets[idx[good]]
    model = least_squares(lambda v: v[0] + v[1] * x - y, [np.median(y), 0.0], loss="soft_l1")
    if np.mean(abs(model.fun) < 1.5) < 0.75:
        raise WeakEvidence("Inconsistent line samples")
    return uv + (model.x[0] + model.x[1] * np.arange(2))[:, None] * normal


def check_edge(vertices, faces, edge):
    if (
        edge.shape != (2,)
        or edge.dtype.kind not in "iu"
        or edge.min() < 0
        or edge.max() >= len(vertices)
        or edge[0] == edge[1]
    ):
        raise ValueError("Expected two different exported vertex indices")
    joint = faces[np.isin(faces, edge).sum(1) == 2]
    if not 1 <= len(joint) <= 2:
        raise ValueError("Choose one manifold or boundary edge")
    normals = _area_vectors(vertices, joint)
    norms = np.linalg.norm(normals, axis=1)
    if not np.all(norms > 0):
        raise WeakEvidence("Degenerate edge")
    normals /= norms[:, None]
    if len(joint) == 2 and abs(normals[0] @ normals[1]) > 0.996:
        raise WeakEvidence("Flat tessellation edge")


def check_visibility(vertices, faces, pair, camera):
    """Sample rays to the ridge against the exported part, in local ray units."""
    origin = np.linalg.inv(camera["world_to_camera"])[:3, 3]
    local = vertices - origin
    for t in np.linspace(0.1, 0.9, 9):
        ray = (1 - t) * pair[0] + t * pair[1] - origin
        # Intersection coordinates in a triangle projected perpendicular to the ray.
        basis = np.linalg.qr(ray[:, None], mode="complete")[0][:, 1:]
        xy = local @ basis
        lo, hi = xy[faces].min(1), xy[faces].max(1)
        tri = faces[((lo <= 0) & (hi >= 0)).all(1)]
        if not len(tri):
            continue
        a, b, c = xy[tri].transpose(1, 0, 2)

        def det(x, y):
            return x[:, 0] * y[:, 1] - x[:, 1] * y[:, 0]

        weights = np.stack((det(b, c), det(c, a), det(a, b)), axis=1)
        total = weights.sum(1)
        valid = abs(total) > 1e-12 * (ray @ ray)
        bary = weights[valid] / total[valid, None]
        depth = (local[tri[valid]] @ ray) / (ray @ ray)
        z = (depth * bary).sum(1)
        if np.any((bary >= -1e-7).all(1) & (z > 0) & (z < 1 - 1e-6)):
            raise WeakEvidence("Selected edge is occluded by the mesh")


def read_views(root, spec, cameras, pair):
    seen, groups, checks, fits, rays = set(), set(), [], [], []
    for row in spec["views"]:
        role = row["role"]
        if role not in ("fit", "review") or row.get("registration") != "verified":
            continue
        name = row["camera"]
        if name in seen or row.get("visible") is not True:
            raise ValueError("Use distinct cameras with reviewed visibility")
        group = row.get("group", name)
        if not group or group in groups:
            raise WeakEvidence("Use one camera per distinct group")
        groups.add(group)
        seen.add(name)
        cam = cameras[name]
        require_measurement_camera(row, cam)
        w, h = cam["size"]
        p = pixel_camera(cam, (0, 0, w, h), (w, h))
        ray = pair.mean(0) - np.linalg.inv(cam["world_to_camera"])[:3, 3]
        if not np.isfinite(ray).all() or np.linalg.norm(ray) == 0:
            raise ValueError("Invalid camera position")
        ray /= np.linalg.norm(ray)
        if any(float(r @ ray) > 0.99999 for r in rays):
            raise WeakEvidence("Repeated camera direction")
        rays.append(ray)
        uv = project(pair, p)[:, :2]
        if not np.isfinite(uv).all() or np.any(uv < 0) or np.any(uv >= [w, h]):
            raise WeakEvidence("Use fully visible segments")
        line_frame(uv)
        if role == "review":
            line = np.asarray(row["line"], float)
            if (
                line.shape != (2, 2)
                or not np.isfinite(line).all()
                or np.any(line < 0)
                or np.any(line >= [w, h])
            ):
                raise ValueError("Provide two visible review points in camera pixels")
            dest = checks
        else:
            rgb = load_pixels(root / row["photo"], size=(w, h))
            valid = np.ones((h, w), bool)
            for key in ("exclude", "motion_exclude", "image_exclude"):
                if row.get(key):
                    valid &= ~load_pixels(root / row[key], mask=True, size=(w, h))
            line = trace(rgb, valid, uv, spec["window_px"])
            dest = fits
        normal, _ = line_frame(line)
        if role == "review":
            tangent = np.array([normal[1], -normal[0]])
            low, high = np.sort((line - uv[0]) @ tangent)
            a, b = sorted([0.0, float((uv[1] - uv[0]) @ tangent)])
            if min(b, high) - max(a, low) < 0.5 * np.linalg.norm(uv[1] - uv[0]):
                raise WeakEvidence("Review line does not span the projected edge")
        dest.append((name, p, line, normal))
    if len(fits) < 2 or not checks:
        raise WeakEvidence("Need at least two fitting views and a separate working review")
    return fits, checks


def residual(pair, view):
    _, p, line, normal = view
    return (project(pair, p)[:, :2] - line[0]) @ normal


def propose(vertices, faces, cameras, spec, root):
    if (
        vertices.ndim != 2
        or vertices.shape[1] != 3
        or not np.isfinite(vertices).all()
        or faces.ndim != 2
        or faces.shape[1] != 3
        or faces.dtype.kind not in "iu"
        or not faces.size
        or faces.min() < 0
        or faces.max() >= len(vertices)
    ):
        raise ValueError("Expected a finite triangulated mesh")
    if spec.get("structure_confirmed") is not True:
        raise WeakEvidence("Confirm physical structure independently of image contrast")
    window, tol = spec["window_px"], float(spec["uncertainty_px"])
    if not isinstance(window, int) or not 3 <= window <= 128 or not 0 < tol < window:
        raise ValueError("Invalid search window or uncertainty")
    if "groups" in spec:
        from contours.edge_groups import joint
        return joint(vertices, faces, cameras, spec, root, tol)
    edge = np.asarray(spec["edge"])
    check_edge(vertices, faces, edge)
    pair = vertices[edge]
    fit, review = read_views(root, spec, cameras, pair)
    center, vec = pair.mean(0), pair[1] - pair[0]
    scale = np.linalg.norm(vec)
    direction = vec / scale
    # Back-projected line planes must constrain both transverse directions.
    planes = np.array([n @ (p[:2] - line[0, :, None] * p[2])[:, :3] for _, p, line, n in fit])
    planes /= np.linalg.norm(planes, axis=1)[:, None]
    axis = spec.get("axis")
    cross = observable_axes(planes.T @ planes, axis=axis, normal=direction if axis is None else None)
    if axis is None and cross.shape[1] < 2:
        raise WeakEvidence("Insufficient transverse parallax")
    if axis is not None and abs(direction @ cross[:, 0]) > 0.1:
        raise ValueError("Axis must be transverse to the line")

    def shifted(x):
        return pair + scale * (x.reshape(2, -1) @ cross.T)

    def errors(x):
        return np.concatenate([residual(shifted(x), v) for v in fit])

    solution = least_squares(errors, np.zeros(2 * cross.shape[1]), loss="soft_l1", f_scale=tol)
    if not solution.success or np.max(abs(solution.fun)) > 2 * tol:
        raise WeakEvidence("Inconsistent reprojections")
    delta = (shifted(solution.x) - pair) / scale
    # Affine displacement along the segment, smoothly anchored outside the region.
    controls = np.vstack((delta.mean(0), np.outer(direction, delta[1] - delta[0])))
    region = np.asarray(spec["region"], float)
    if region.shape != (6,) or np.any(pair < region[:3]) or np.any(pair > region[3:]):
        raise ValueError("Both endpoints must be inside the local region")
    field = {
        "model": "contour-rbf-v1",
        "center": center.tolist(),
        "scale": float(scale),
        "controls": controls.tolist(),
        "nodes": [],
        "radius": 1.0,
        "region": region.tolist(),
        "feather": float(spec["feather"]),
    }
    if np.all(taper(vertices, region, field["feather"]) > 0):
        raise WeakEvidence("Leave fixed vertices outside the transition")
    candidate = local_positions(vertices, field)
    source, changed = (a - center for a in (vertices, candidate))
    if not admissible(changed, source, faces, _area_vectors(source, faces), 0.12 * scale):
        raise WeakEvidence("Excess displacement, strain or folding")
    scores = {}
    for role, views in (("fit", fit), ("review", review)):
        for v in views:
            for mesh in (vertices, candidate):
                check_visibility(mesh, faces, mesh[edge], cameras[v[0]])
            before, after = [float(np.mean(abs(residual(a[edge], v)))) for a in (vertices, candidate)]
            scores[v[0]] = {"role": role, "before_px": before, "after_px": after}
    ok = all(s["after_px"] <= 2 * tol and s["after_px"] < s["before_px"] for s in scores.values())
    gain = np.mean([s["before_px"] - s["after_px"] for s in scores.values() if s["role"] == "review"])
    if not ok or gain <= tol:
        return {
            "validation": {"status": "hold"},
            "reason": "No reliable improvement in every view",
            "scores": scores,
        }
    return dict(**field, scores=scores, edge=edge.tolist(), validation={"status": "preview"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        spec = json.loads(args.manifest.read_bytes())
        with np.load(args.mesh, allow_pickle=False) as mesh:
            try:
                report = propose(
                    mesh["vertices"],
                    mesh["triangles"],
                    json.loads(mesh["cameras"].item()),
                    spec,
                    args.manifest.parent,
                )
                report["objects"] = mesh["object_names"].tolist()
            except WeakEvidence as exc:
                report = {"validation": {"status": "hold"}, "reason": str(exc)}
        with args.report.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write("\n")
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        np.linalg.LinAlgError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
