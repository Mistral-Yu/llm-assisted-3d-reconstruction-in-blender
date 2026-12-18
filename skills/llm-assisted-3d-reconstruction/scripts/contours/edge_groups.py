"""Joint, low-dimensional straight-edge fits on a reviewed control mesh."""

import numpy as np
from scipy.optimize import least_squares

from contours.constraints import WeakEvidence
from contours.contour_solver import _area_vectors, admissible
from contours.deformation import local_positions, taper


def modes(axes, centers):
    # Each column is a shared world-space affine displacement, expressed
    # relative to the center of each patch. No shearing or free vertex motion.
    directions = []
    columns = []
    for row in axes:
        d = np.asarray(row["direction"], float)
        norm = np.linalg.norm(d)
        if d.shape != (3,) or not 0 < norm < np.inf:
            raise ValueError("Use finite nonzero XYZ axes")
        d = d / norm
        if any(abs(d @ prior) > 1e-6 for prior in directions):
            raise ValueError("Choose mutually perpendicular axes")
        directions.append(d)
        if not row["fit"] or len(set(row["fit"])) != len(row["fit"]):
            raise ValueError("Specify distinct motions for each axis")
        if "shift_limits" in row:
            bounds = np.asarray(row["shift_limits"], float)
            if (row["fit"] != ["shift"] or bounds.shape != (2,) or not np.isfinite(bounds).all()
                    or not bounds[0] <= 0 <= bounds[1]):
                raise ValueError("Use a shift-only axis and finite limits spanning zero")
        for mode in row["fit"]:
            m = np.zeros((len(centers), 4, 3))
            if mode == "shift":
                m[:, 0] = d
            elif mode == "size":
                m[:, 1:] = np.outer(d, d)
            elif mode == "spacing":
                offsets = (centers - centers.mean(axis=0)) @ d
                m[:, 0] = offsets[:, None] * d
            else:
                raise ValueError("Expected shift, size or spacing")
            columns.append(m)
    if not columns:
        raise ValueError("Choose at least one motion")
    return np.stack(columns)


def joint(vertices, faces, cameras, spec, root, tol):
    from contours.fit_edge import check_edge, check_visibility, read_views, residual

    groups = spec["groups"]
    if not groups or spec.get("relations_confirmed") is not True:
        raise WeakEvidence("Confirm the shared construction and affected regions first")
    centers = []
    records = []
    used_edges = set()
    roles = {}
    for i, group in enumerate(groups):
        bounds = np.array(group["region"], float)
        weights = taper(vertices, bounds, group["feather"])
        centers.append((bounds[:3] + bounds[3:])/2)
        if not group["edges"]:
            raise ValueError("Each group needs measured edges")
        for row in group["edges"]:
            edge = np.asarray(row["edge"])
            check_edge(vertices, faces, edge)
            key = tuple(sorted(edge))
            if key in used_edges or np.any(weights[edge] != 1):
                raise ValueError("Use unique edges inside their own core")
            used_edges.add(key)
            for view in row["views"]:
                role = view["role"]
                if role not in ("fit", "review") or view.get("registration") != "verified":
                    continue
                name = view["camera"]
                pose = np.asarray(cameras[name]["world_to_camera"], float)
                for ident in (("camera", name), ("group", view.get("group", name)),
                              ("pose", tuple(pose.ravel()))):
                    if roles.setdefault(ident, role) != role:
                        raise WeakEvidence("Separate fit and review across the entire set")
            pair = vertices[edge]
            fit, review = read_views(root, dict(views=row["views"], window_px=spec["window_px"]), cameras, pair)
            records.append((i, edge, fit, review))
    if len(records) < 2:
        raise ValueError("Use a single edge trial for one line")
    centers = np.array(centers)
    basis = modes(spec["axes"], centers)
    lengths = [np.linalg.norm(vertices[e[1]]-vertices[e[0]]) for _, e, _, _ in records]
    scale = float(np.median(lengths))
    pairs = np.array([vertices[e] for _, e, _, _ in records])
    responses = []
    for i, edge, _, _ in records:
        rel = vertices[edge] - centers[i]
        responses.append(basis[:, i, :1] + rel @ basis[:, i, 1:])
    # Normalize by observable displacement, independent of the scene's units.
    spans = np.max(np.linalg.norm(responses, axis=-1), axis=(0, 2))
    if not np.all(spans > scale*1e-9):
        raise WeakEvidence("Selected edges cannot measure a requested dimension")
    motions = np.array(responses) * (scale/spans)[None, :, None, None]

    def errors(x):
        trial = pairs + np.einsum("ekij,k->eij", motions, x)
        return np.concatenate([residual(pair, view) for pair, (_, _, fit, _) in zip(trial, records)
                               for view in fit])

    solution = least_squares(errors, np.zeros(len(basis)), loss="soft_l1", f_scale=tol)
    singular = np.linalg.svd(solution.jac, compute_uv=False)
    if len(singular) < len(basis) or singular[-1] <= 0.05 * singular[0]:
        raise WeakEvidence("Ambiguous dimensions or insufficient parallax")
    if not solution.success or np.max(abs(solution.fun)) > 2*tol:
        raise WeakEvidence("Inconsistent shared dimensions or reprojections")
    coefficients = solution.x * scale/spans
    # Respect a measured clearance without reallocating the prohibited
    # movement to other dimensions. Recheck the clipped field below.
    unconstrained = coefficients.copy()
    for k, (axis, mode) in enumerate((a, m) for a in spec["axes"] for m in a["fit"]):
        if mode == "spacing" and coefficients[k] <= -1:
            raise WeakEvidence("Reversed or collapsed spacing")
        if "shift_limits" in axis:
            coefficients[k] = np.clip(coefficients[k], *axis["shift_limits"])
    if np.max(abs(errors(coefficients * spans/scale))) > 2*tol:
        raise WeakEvidence("Measured travel limits conflict with the fitted edges")
    transforms = np.einsum("k,kijl->ijl", coefficients, basis)
    patches = []
    for group, center, transform in zip(groups, centers, transforms):
        if np.linalg.eigvalsh(np.eye(3) + transform[1:]).min() <= 0:
            raise WeakEvidence("Reversed dimension")
        patches.append(dict(center=center.tolist(), affine=transform.tolist(),
                            region=group["region"], feather=group["feather"]))
    field = dict(model="edge-groups-v1", patches=patches)
    candidate = local_positions(vertices, field)
    base = (vertices-centers[0])/scale
    if not admissible((candidate-centers[0])/scale, base, faces, _area_vectors(base, faces), .12):
        raise WeakEvidence("Excess displacement, strain or folding")

    scores = []
    for i, edge, fit, review in records:
        for role, views in (("fit", fit), ("review", review)):
            for v in views:
                for mesh in (vertices, candidate):
                    check_visibility(mesh, faces, mesh[edge], cameras[v[0]])
                before, after = (float(np.mean(abs(residual(m[edge], v)))) for m in (vertices, candidate))
                scores.append(dict(group=i, edge=edge.tolist(), role=role, camera=v[0],
                                   before_px=before, after_px=after))
    # No large individual regressions, including a quieter side of a frame.
    gains = [s["before_px"]-s["after_px"] for s in scores]
    checks = [g for s, g in zip(scores, gains) if s["role"] == "review"]
    # An improvement to one repeated part must not hide a worse neighbour.
    parts = [[g for s, g in zip(scores, gains) if s["role"] == "review" and s["group"] == i]
             for i in range(len(groups))]
    if (any(np.mean(part) < -1e-6 for part in parts) or min(gains) < -tol
            or max(s["after_px"] for s in scores) > 2*tol
            or np.mean(checks) <= tol or np.mean(gains) <= 0):
        return dict(validation=dict(status="hold"), scores=scores, reason="Weak or conflicting gains")
    return dict(**field, axes=spec["axes"], values=coefficients.tolist(),
                limited=bool(np.any(coefficients != unconstrained)), scores=scores,
                validation=dict(status="preview"))
