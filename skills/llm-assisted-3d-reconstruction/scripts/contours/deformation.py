"""Topology-preserving deformation in the registered Blender world frame."""
import numpy as np


def taper(points, region, feather):
    """One in the core, zero beyond its transition; shared by fit and replay."""
    bounds = np.asarray(region, float)
    if (bounds.shape != (6,) or not np.isfinite(bounds).all() or not 0 < feather < np.inf
            or np.any(bounds[3:] <= bounds[:3])):
        raise ValueError("Choose a finite XYZ min/max box and a positive transition width")
    distance = np.maximum(bounds[:3]-points, points-bounds[3:]).max(axis=1)
    t = np.clip(1 - distance/feather, 0., 1.)
    return t*t*(3-2*t)


def radial_basis(points, nodes, radius):
    """Smooth, translation-invariant blending in the normalized 3-D frame."""
    distances = np.sum((points[:, None] - nodes[None, :]) ** 2, axis=2)
    weights = np.exp((distances.min(axis=1, keepdims=True) - distances) / (2 * radius**2))
    return weights / weights.sum(axis=1, keepdims=True)


def local_positions(points, parameters):
    if parameters.get("model") == "edge-groups-v1":
        result = points.astype(float, copy=True)
        used = np.zeros(len(points), bool)
        for patch in parameters["patches"]:
            center = np.asarray(patch["center"], float)
            affine = np.asarray(patch["affine"], float)
            if (center.shape != (3,) or affine.shape != (4, 3)
                    or not np.isfinite(center).all() or not np.isfinite(affine).all()):
                raise ValueError("Invalid local affine correction")
            weight = taper(points, patch["region"], patch["feather"])
            here = weight > 0
            if (used & here).any():
                raise ValueError("Separate the regions, including their transitions")
            used |= here
            delta = affine[0] + (points[here] - center) @ affine[1:]
            result[here] += weight[here, None] * delta
        return result
    center = np.array(parameters["center"])
    controls = np.array(parameters["controls"])
    if parameters.get("model") == "contour-rbf-v1":
        scale = float(parameters["scale"])
        nodes = np.asarray(parameters["nodes"], dtype=float).reshape(-1, 3)
        if (controls.shape != (4 + len(nodes), 3) or center.shape != (3,)
                or not 0 < scale < np.inf or not 0 < parameters["radius"] < np.inf
                or not all(np.isfinite(v).all() for v in (center, nodes, controls))):
            raise ValueError("Inconsistent contour field")
        result = np.empty_like(points, dtype=float)
        for left in range(0, len(points), 8192):
            section = slice(left, left + 8192)
            local = (points[section] - center) / scale
            shift = controls[0] + local @ controls[1:4]
            if len(nodes):
                shift += radial_basis(local, nodes, parameters["radius"]) @ controls[4:]
            if "region" in parameters:
                shift *= taper(points[section], parameters["region"], parameters["feather"])[:, None]
            result[section] = points[section] + scale * shift
        if "support_plane" in parameters:
            # Attached parts were not in the solve. Do not introduce a new
            # penetration where the extrapolated field would cross the support.
            plane = np.asarray(parameters["support_plane"], float)
            if plane.shape != (4,) or not np.isfinite(plane).all() or not np.linalg.norm(plane[:3]):
                raise ValueError("Expected a finite oriented support plane")
            normal = plane[:3]
            floor = np.minimum(points @ normal, plane[3])
            gap = np.maximum(0., floor - result @ normal)
            subspace = np.asarray(parameters.get("motion_basis", np.eye(3)))
            correction = subspace @ (subspace.T @ normal)
            if correction @ normal > 1.e-10:
                result += (gap / (correction @ normal))[:, None] * correction
            elif gap.max(initial=0.) > scale*1.e-8:
                raise ValueError("Support and allowed displacement are incompatible")
        return result
    raise ValueError("Unknown deformation field")
