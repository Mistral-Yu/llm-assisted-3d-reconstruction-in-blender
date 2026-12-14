"""Deterministic multiview contour fitting on a fixed triangle mesh.

No semantic classes or physical units. Cameras map homogeneous world points
to [u*w, v*w, w], with positive w and pixel centers at (i+0.5, j+0.5).
Only fitting masks enter the solver. Export a continuous displacement field
rather than destructively overwriting vertices.
"""
from dataclasses import dataclass

import numpy as np
from scipy import ndimage as ndi
from scipy.linalg import cho_factor, cho_solve
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from contours.constraints import WeakEvidence, observable_axes
from contours.deformation import local_positions, radial_basis, taper
from contours.portable_raster import raster_coverage, rasterize


@dataclass
class Observation:
    name: str
    camera: np.ndarray
    mask: np.ndarray
    valid: np.ndarray
    outer_only: bool = False
    group: str = ""
    native_interior: float = 1.
    source_pixels_per_pixel: float = 1.


NEAR_COS = np.cos(np.deg2rad(12))


def _direction(camera):
    """Ray to the centered part, independent of focal length and image crop."""
    rays = camera[:2, :3] - camera[:2, 3:] * camera[2, :3] / camera[2, 3]
    direction = np.cross(*rays)
    return direction / np.linalg.norm(direction)


def pixel_camera(camera, box, size):
    """Blender camera and full-resolution xyxy crop to pixel projection."""
    x0, y0, x1, y1 = box
    w, h = camera["size"]
    full = np.array([[w/2, 0, w/2], [0, -h/2, h/2], [0, 0, 1]])
    crop = np.diag([size[0]/(x1-x0), size[1]/(y1-y0), 1.])
    crop[:2, 2] = -crop[:2, :2] @ [x0, y0]
    clip = np.asarray(camera["projection"]) @ np.asarray(camera["world_to_camera"])
    return crop @ full @ clip[[0, 1, 3]]


def project(vertices, camera):
    points = vertices @ camera[:, :3].T + camera[:, 3]
    if (points[:, 2] <= 0).any() or not np.isfinite(points).all():
        raise ValueError("Selected part intersects or lies behind the camera")
    points[:, 2] = 1 / points[:, 2]
    points[:, :2] *= points[:, 2:]
    return points


def _contour(mask, support):
    y, x = np.nonzero(mask & ~ndi.binary_erosion(mask) & support)
    return np.column_stack([x, y])


def interior_fraction(mask):
    """Proxy for sampling quality: fraction left after removing a one-pixel band."""
    return np.count_nonzero(ndi.binary_erosion(mask))/max(np.count_nonzero(mask), 1)


def usable_views(observations):
    """An empty target after cropping/exclusion is not a constraint to shrink."""
    usable, skipped = [], {}
    for obs in observations:
        valid = np.asarray(obs.valid, bool)
        mask = np.asarray(obs.mask, bool)
        if mask.ndim != 2 or mask.shape != valid.shape:
            raise ValueError(f"{obs.name}: misaligned mask and exclusion")
        if len(_contour(mask & valid, ndi.binary_erosion(valid))) < 4:
            skipped[obs.name] = "insufficient visible target contour"
        else:
            usable.append(obs)
    return usable, skipped


def _normals(mask, pixels, sigma):
    smooth = ndi.gaussian_filter(mask.astype(float), sigma, mode="nearest")
    gy, gx = np.gradient(smooth)
    x, y = pixels.T
    n = np.column_stack([gx[y, x], gy[y, x]])
    return n / np.maximum(1.e-10, np.linalg.norm(n, axis=1, keepdims=True))


def _samples(projected, face_ids, triangles, pixels):
    """Perspective-correct barycentric coordinates of the visible pixels."""
    x, y = pixels.T
    face = triangles[face_ids[y, x]]
    a, b, c = projected[face, :2].transpose(1, 0, 2)
    b, c = b-a, c-a
    dx, dy = (pixels + .5 - a).T
    det = b[:, 0]*c[:, 1] - b[:, 1]*c[:, 0]
    u = (dx*c[:, 1]-dy*c[:, 0])/det
    v = (dy*b[:, 0]-dx*b[:, 1])/det
    w = np.column_stack([1-u-v, u, v]) * projected[face, 2]
    inv_depth = w.sum(axis=1)
    return face, w/inv_depth[:, None], inv_depth


class _View:
    def __init__(self, observation, frame):
        self.name = observation.name
        self.camera = np.asarray(observation.camera, float) @ frame
        if (self.camera.shape != (3, 4) or not np.isfinite(self.camera).all()
                or np.linalg.matrix_rank(self.camera) < 3 or self.camera[2, 3] <= 0):
            raise ValueError(f"{self.name}: invalid 3 x 4 projection")
        self.direction = _direction(self.camera)
        self.valid = np.asarray(observation.valid, bool)
        self.goal = np.asarray(observation.mask, bool)
        self.outer = observation.outer_only
        if self.goal.ndim != 2 or self.goal.shape != self.valid.shape:
            raise ValueError(f"{self.name}: mask and valid domain must be matching 2D arrays")
        self.size = self.goal.shape[::-1]
        self.goal = self.fill(self.goal & self.valid) & self.valid
        self.interior = min(observation.native_interior, interior_fraction(self.goal))
        ratio = observation.source_pixels_per_pixel
        if not np.isfinite(ratio) or ratio <= 0:
            raise ValueError(f"{self.name}: invalid mask pixel scale")
        self.measurement_scale = min(1., ratio)
        # Do not pull a silhouette toward the edge of a crop or an occluder.
        self.support = ndi.binary_erosion(self.valid)
        self.target = _contour(self.goal, self.support)
        if len(self.target) < 4:
            raise ValueError(f"{self.name}: insufficient visible contour")
        self.span = max(np.ptp(self.target, axis=0).max(), 1.)
        self.sigma = max(1., self.span*.014)
        self.normals = _normals(self.goal, self.target, self.sigma)
        self.tree = cKDTree(self.target)
        edge = np.zeros_like(self.valid)
        edge[self.target[:, 1], self.target[:, 0]] = True
        self.penalty = 1 + .8*np.minimum(ndi.distance_transform_edt(~edge)/(.12*self.span), 1.)

    def fill(self, mask):
        return ndi.binary_fill_holes(mask) if self.outer else mask

    def offsets(self, vertices, triangles):
        """Two-sided contour distances. A larger reference has positive sign."""
        mask = self.fill(raster_coverage(project(vertices, self.camera), triangles, self.size))
        pixels = _contour(mask, self.support)
        if not len(pixels):
            raise WeakEvidence(f"{self.name}: selected geometry has no visible boundary")
        model_inside = self.goal[pixels[:, 1], pixels[:, 0]]
        target_inside = mask[self.target[:, 1], self.target[:, 0]]
        return (self.tree.query(pixels)[0] * np.where(model_inside, 1., -1.),
                cKDTree(pixels).query(self.target)[0] * np.where(target_inside, -1., 1.))

    def distance(self, vertices, triangles):
        """Symmetric 90th percentile boundary discrepancy, in crop pixels."""
        return max(float(np.percentile(np.abs(side), 90)) for side in self.offsets(vertices, triangles))

    def measure(self, vertices, triangles):
        p = project(vertices, self.camera)
        mask = self.fill(raster_coverage(p, triangles, self.size)) & self.valid
        union = np.count_nonzero(mask | self.goal)
        different = mask ^ self.goal
        iou = 1 - np.count_nonzero(different)/union
        return self.penalty[different].sum()/union, iou

    def linearize(self, vertices, triangles, basis):
        """Robust, symmetric point-to-tangent constraints on visible surfaces."""
        p = project(vertices, self.camera)
        ids = rasterize(p, triangles, self.size)
        mask = self.fill(ids >= 0)
        pixels = _contour(mask, self.support & (ids >= 0))
        if len(pixels) < 4:
            return None
        normals = _normals(mask, pixels, self.sigma)
        # Both directions matter when the fit misses a protrusion or an opening.
        forward = self.tree.query(pixels)[1]
        backward = cKDTree(pixels).query(self.target)[1]
        i = np.r_[np.arange(len(pixels)), backward]
        j = np.r_[forward, np.arange(len(self.target))]
        agree = np.einsum("ij,ij->i", normals[i], self.normals[j])
        good = agree > .15
        if not good.any():
            return None
        i, j, agree = i[good], j[good], agree[good]
        n = normals[i] + self.normals[j]
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        offset = self.target[j] - pixels[i]
        residual = np.einsum("ij,ij->i", n, offset)
        face, w, inv_depth = _samples(p, ids, triangles, pixels)
        field = np.einsum("ni,nij->nj", w, basis[face])
        # Chain the perspective projection derivative with the control field.
        xy = pixels[i] + .5
        deriv = n @ self.camera[:2, :3] - (n*xy).sum(axis=1)[:, None] * self.camera[2, :3]
        deriv *= inv_depth[i, None]
        d = np.linalg.norm(offset, axis=1)
        weight = agree / np.sqrt(1 + (d / max(2., .04*self.span))**2)
        alpha = np.sqrt(weight/(len(pixels) + len(self.target))) / self.span
        jac = (field[i, :, None] * (deriv * alpha[:, None])[:, None, :]).reshape(len(i), -1)
        return jac.T @ jac, jac.T @ (residual*alpha)


def _nodes(points, count):
    """Farthest-point sampling in 3-D. No principal axis or object class."""
    nearest = np.full(len(points), np.inf)
    chosen = []
    # Consistently break ties on symmetric meshes after changing units.
    index = int(np.argmax(np.round(np.linalg.norm(points, axis=1), 10)))
    for _ in range(min(count, len(points))):
        chosen.append(points[index])
        nearest = np.minimum(nearest, np.linalg.norm(points-points[index], axis=1))
        index = int(np.argmax(np.round(nearest, 10)))
        if nearest[index] < .025:
            break
    centers = np.asarray(chosen).reshape(-1, 3)
    return centers, float(max(.08, 1.1*nearest[index])) if count else 1.


def _area_vectors(vertices, triangles):
    a, b, c = vertices[triangles].transpose(1, 0, 2)
    return np.cross(b-a, c-a)


def admissible(candidate, source, triangles, original_areas, limit):
    """Limit per-face strain and folding. This does not test all collisions."""
    if np.max(np.linalg.norm(candidate-source, axis=1)) > limit:
        return False
    current = _area_vectors(candidate, triangles)
    area2 = np.sum(original_areas**2, axis=1)
    paired = np.sum(current*original_areas, axis=1)
    if np.any(paired < .3*area2):
        return False
    if np.any(np.sum(current**2, axis=1) > 4*area2 + 1.e-24):
        return False
    for a, b in ((0, 1), (1, 2), (2, 0)):
        left, right = triangles[:, a], triangles[:, b]
        d0 = np.sum((source[left]-source[right])**2, axis=1)
        d1 = np.sum((candidate[left]-candidate[right])**2, axis=1)
        if np.any((d1 < .36*d0) | (d1 > 2.56*d0 + 1.e-24)):
            return False
    return True


def _supported_step(system, rhs, basis, gap, contacts, normal, tangent):
    """Prefer sliding to lifting a contact patch. Constrain the worst penetration
    first, keeping changes small in the metric of the image-space normal equations.
    """
    if contacts.any():
        rows = basis[contacts]
        weight = 10. / len(rows)
        gram = np.kron(rows.T @ rows, np.outer(normal, normal))
        residual = np.outer(rows.T @ gap[contacts], normal).ravel()
        if tangent is not None:
            gram, residual = tangent.T @ gram @ tangent, tangent.T @ residual
        system = system + weight * gram
        rhs = rhs - weight * residual
    factor = cho_factor(system)
    step = cho_solve(factor, rhs)
    for _ in range(32):
        full = step if tangent is None else tangent @ step
        distances = gap + basis @ (full.reshape(-1, 3) @ normal)
        k = np.argmin(distances)
        if distances[k] >= -1.e-8:
            break
        constraint = np.outer(basis[k], normal).ravel()
        if tangent is not None:
            constraint = constraint @ tangent
        direction = cho_solve(factor, constraint)
        if constraint @ direction <= 1.e-20:
            break
        step -= distances[k] / (constraint @ direction) * direction
    return step


def _edge_gram(source, triangles, basis):
    """Dirichlet energy of the displacement, relative to squared edge length."""
    edges = np.column_stack([triangles.ravel(), np.roll(triangles, 1, axis=1).ravel()])
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    gram = np.zeros((basis.shape[1],)*2)
    weight = 0.
    for i in range(0, len(edges), 8192):
        a, b = edges[i:i+8192].T
        change = basis[a]-basis[b]
        gram += change.T @ change
        weight += ((source[a]-source[b])**2).sum()
    return gram/weight


def solve(vertices, triangles, observations, *, nodes=32, iterations=8, limit=.20,
          plane=None, rigid=False, smoothness=0., robust=False,
          axis=None, tangent_normal=None, region=None, feather=None):
    """Return Blender field parameters and a trace based only on fitting views.

    An optional oriented support plane (nx, ny, nz, offset) retains the half-space
    n dot world_position >= offset. Input world units are preserved.
    """
    vertices = np.asarray(vertices, dtype=float)
    triangles = np.asarray(triangles)
    if (vertices.ndim != 2 or vertices.shape[1] != 3 or not np.isfinite(vertices).all()
            or triangles.ndim != 2 or triangles.shape[1] != 3 or not triangles.size
            or triangles.dtype.kind not in "iu" or triangles.min() < 0 or triangles.max() >= len(vertices)):
        raise ValueError("Need finite XYZ positions and valid triangle indices")
    if len(observations) < 2 or len({v.name for v in observations}) != len(observations):
        raise ValueError("Use distinct registered fitting views")
    if (not 0 <= nodes <= 128 or iterations < 1 or not 0 < limit <= 1
            or (smoothness is not None and not 0 <= smoothness <= 1)):
        raise ValueError("Invalid control count, iteration count, displacement limit or edge weight")
    if rigid and any(x is not None for x in (axis, tangent_normal, region)):
        raise ValueError("Constrained fits require the deformation solver")
    if (region is None) != (feather is None):
        raise ValueError("Supply both region and feather")
    center = vertices.mean(axis=0)
    scale = 2 * np.linalg.norm(vertices-center, axis=1).max()
    if not 0 < scale < np.inf:
        raise ValueError("No mesh extent")
    source = (vertices-center)/scale
    areas = _area_vectors(source, triangles)
    if not np.any(areas):
        raise ValueError("No non-degenerate triangle")
    frame = np.eye(4)
    frame[:3, :3] *= scale
    frame[:3, 3] = center
    views = [_View(o, frame) for o in observations]
    if smoothness is None:
        # A very thin target has little evidence across its width. Reduce
        # variation in the displacement of adjacent vertices in that case.
        smoothness = .003*max(0., 1.-2*float(np.median([v.interior for v in views])))
    directions = np.array([v.direction for v in views])
    cosines = directions @ directions.T
    max_angle = np.degrees(np.arccos(np.clip(np.min(np.abs(cosines)), 0., 1.)))
    if max_angle < 2:
        raise WeakEvidence("Insufficient parallax. Use another direction to constrain depth")
    # Reduce the influence of very similar viewpoints without merging their masks.
    weights = 1 / np.count_nonzero(cosines > NEAR_COS, axis=1)
    if robust and len(views) >= 4:
        distances = np.array([max(2., v.distance(source, triangles))/v.span for v in views])
        weights *= np.minimum(1., (2*np.median(distances)/distances)**2)
    weights /= weights.sum()
    ray_support = np.eye(3) - directions.T @ (directions * weights[:, None])
    if plane is not None:
        plane = np.asarray(plane, float)
        if plane.shape != (4,) or not np.isfinite(plane).all() or not np.linalg.norm(plane[:3]):
            raise ValueError("Expected a finite oriented support plane")
        plane = plane / np.linalg.norm(plane[:3])
        normal, offset = plane[:3], plane[3]
        height = (offset - normal @ center) / scale
        clearance = source @ normal - height
        if clearance.min() < -1.e-6:
            raise ValueError("The initial shape crosses the support plane")
        contacts = clearance < 1.e-6  # Blender positions are typically float32.
    anchors, radius = _nodes(source, 0 if rigid else nodes)
    basis = np.column_stack([np.ones(len(source)), source])
    if len(anchors):
        influence = np.empty((len(source), len(anchors)))
        for start in range(0, len(source), 8192):
            block = slice(start, start+8192)
            influence[block] = radial_basis(source[block], anchors, radius)
        basis = np.column_stack([basis, influence])
        del influence
    if region is not None:
        basis *= taper(vertices, region, feather)[:, None]
    motion = None
    coefficients = np.zeros((basis.shape[1], 3))
    if smoothness and not rigid:
        edge_prior = _edge_gram(source, triangles, basis)
    evaluations = 0

    def assess(shape):
        nonlocal evaluations
        evaluations += 1
        errors, ious = np.transpose([view.measure(shape, triangles) for view in views])
        return float(errors @ weights), float(ious @ weights)

    shape = source
    loss, iou = assess(shape)
    if iou <= 0:
        raise WeakEvidence("Initial masks do not overlap the selected part. Check placement first")
    trace = [dict(stage="initial", loss=loss, iou=iou)]
    stages = [("rigid" if rigid else "affine", 4)]
    if len(anchors):
        stages.append(("local", len(coefficients)))
    for stage, n in stages:
        field = basis[:, :n]
        prior = np.repeat([.001, .002, .002, .002] + [.0015]*(n-4), 3)
        penalty = np.diag(prior)
        if smoothness and not rigid:
            penalty += smoothness * np.kron(edge_prior[:n, :n], np.eye(3))
        for _ in range(iterations):
            linear = np.column_stack([np.ones(len(source)), shape]) if rigid else field
            equations = [view.linearize(shape, triangles, linear) for view in views]
            if any(item is None for item in equations):
                raise WeakEvidence("Insufficient compatible contour evidence in a fitting view")
            matrices, vectors = zip(*equations)
            hessian = np.einsum("n,nij->ij", weights, matrices)
            rhs = weights @ vectors
            tangent = None
            if rigid:
                # Restrict the same pixel Jacobian to translations and rotations.
                # Integrate the rotation exactly so the control cannot shear.
                tangent = np.zeros((12, 6))
                tangent[:3, :3] = np.eye(3)
                for j, axis in enumerate(np.eye(3)):
                    tangent[3:, 3+j] = np.cross(axis, np.eye(3)).ravel()
                system = tangent.T @ hessian @ tangent + .001*np.eye(6)
                rhs = tangent.T @ rhs
            else:
                rhs -= penalty @ coefficients[:n].ravel()
                system = hessian + penalty
                if motion is None:
                    # Keep a fixed world subspace for the entire field, including
                    # all local stages. A prior must not create depth information.
                    motion = observable_axes(hessian[:3, :3], axis=axis, normal=tangent_normal,
                                             rays=ray_support)
                if motion.shape[1] < 3:
                    tangent = np.kron(np.eye(n), motion)
                    system, rhs = tangent.T @ system @ tangent, tangent.T @ rhs
            if plane is not None:
                step = _supported_step(system, rhs, linear, shape @ normal - height,
                                       contacts, normal, tangent)
            else:
                step = np.linalg.solve(system, rhs)
            if not rigid:
                if tangent is not None:
                    step = tangent @ step
                step = step.reshape(n, 3)
            if np.max(np.abs(step)) < 1.e-6:
                break
            accepted = False
            for fraction in (1., .5, .25, .125, .0625):
                if rigid:
                    rotation = Rotation.from_rotvec(fraction*step[3:]).as_matrix().T
                    trial = np.empty_like(coefficients)
                    trial[0] = coefficients[0] @ rotation + fraction*step[:3]
                    trial[1:] = (np.eye(3)+coefficients[1:]) @ rotation - np.eye(3)
                else:
                    trial = coefficients[:n] + fraction * step
                candidate = source + field @ trial
                if plane is not None:
                    # Enforce the actual half-space after finite rotations and
                    # the bounded linear projection above, even at roundoff.
                    gap = max(0., height - (candidate @ normal).min())
                    if region is not None or (motion is not None and motion.shape[1] < 3):
                        if gap > 1.e-8:
                            continue
                    else:
                        correction = normal * (gap / (normal @ normal))
                        trial[0] += correction
                        candidate += correction
                if not admissible(candidate, source, triangles, areas, limit):
                    continue
                if any(np.any(candidate @ v.camera[2, :3] + v.camera[2, 3] <= 0) for v in views):
                    continue
                new_loss, new_iou = assess(candidate)
                if new_loss < loss - 1.e-7 and new_iou >= iou:
                    coefficients[:n] = trial
                    shape, loss, iou = candidate, new_loss, new_iou
                    trace.append(dict(stage=stage, loss=loss, iou=iou, fraction=fraction))
                    accepted = True
                    break
            if not accepted:
                break
    parameters = dict(model="contour-rbf-v1", center=center.tolist(), scale=float(scale),
                      radius=radius, nodes=anchors.tolist(), controls=coefficients.tolist())
    if motion is not None:
        parameters["motion_basis"] = motion.tolist()
    if region is not None:
        parameters.update(region=list(map(float, region)), feather=float(feather))
    if plane is not None:
        parameters.update(support_plane=plane.tolist(), contact_count=int(contacts.sum()))
    return parameters, {"steps": trace, "raster_batches": evaluations,
                        "edge_weight": smoothness,
                        "weakest_ray_support": float(np.linalg.eigvalsh(ray_support)[0]),
                        "status": "candidate" if len(trace) > 1 else "unchanged",
                        "fit_weights": dict(zip((v.name for v in views), weights.tolist())),
                        "widest_ray_angle_deg": float(max_angle)}


def _folds(observations, directions):
    """Hold out one angular sector and exclude its neighbors from refitting."""
    cosine = directions @ directions.T
    centers = [0]
    # Avoid both treating a burst as independent evidence and an O(views²)
    # number of rasterizations on dense camera orbits.
    while len(centers) < min(len(observations), 8):
        similarity = cosine[:, centers].max(axis=1)
        furthest = int(np.argmin(similarity))
        if similarity[furthest] >= NEAR_COS:
            break
        centers.append(furthest)
    labels = cosine[:, centers].argmax(axis=1)
    for i in range(len(centers)):
        hold = np.flatnonzero(labels == i)
        groups = {observations[j].group for j in hold if observations[j].group}
        keep = [j for j, v in enumerate(observations)
                if v.group not in groups and np.max(cosine[j, hold]) < NEAR_COS]
        yield keep, hold


def _offset_agreement(residuals, folds):
    """Does one signed border shift explain almost all the error?

    A systematic foreground fringe can pass every leave-sector-out test.
    A real parallel change in thickness is ambiguous from these masks alone.
    Allow widths to differ between image grids, but require the same sign.
    """
    agreement = []
    for sides in residuals:
        distances = np.concatenate(sides)
        width = np.median(distances)
        band = max(1., abs(width)/4)
        consistent = (distances*width > 0) & (np.abs(distances-width) <= band)
        agreement.append(float(np.sign(width)*np.mean(consistent)))
    return float(np.mean([np.mean([agreement[i] for i in hold]) for _, hold in folds]))


def cross_validate(vertices, triangles, observations, *, uncertainty=2., **options):
    """Screen the method using only its fitting views, never final test views.

    With too little evidence, still allow a reversible preview. This checks
    stability under view removal; it cannot certify the unseen 3-D surface.
    """
    observations = sorted(observations, key=lambda v: v.name)
    if not observations:
        return {"status": "insufficient_views", "directions": 0, "folds": []}
    vertices = np.asarray(vertices, dtype=float)
    center = vertices.mean(axis=0)
    size = 2*np.linalg.norm(vertices-center, axis=1).max()
    frame = np.eye(4)
    frame[:3, 3] = center
    frame[:3, :3] *= size
    views = [_View(v, frame) for v in observations]
    folds = list(_folds(observations, np.array([v.direction for v in views])))
    report = {"status": "insufficient_views", "directions": len(folds), "folds": []}
    if len(folds) < 3:
        return report
    support = float(np.median([np.median([views[i].interior for i in hold]) for _, hold in folds]))
    report["median_interior_fraction"] = support
    if support < .05:
        report["status"] = "under_resolved"
        return report
    if not np.isfinite(uncertainty) or uncertainty < 0:
        raise ValueError("Expected a non-negative contour uncertainty in pixels")
    source = (vertices-center)/size
    residuals = [v.offsets(source, triangles) for v in views]
    errors = [max(float(np.percentile(np.abs(side), 90)) for side in pair) for pair in residuals]
    # Upsampling a tiny silhouette should not magnify a subpixel error into
    # evidence for a real deformation. Use the coarser of both pixel grids.
    measured = [error*v.measurement_scale for v, error in zip(views, errors)]
    discrepancy = float(np.median([np.median([measured[i] for i in hold]) for _, hold in folds]))
    report.update(median_boundary_p90_px=discrepancy, uncertainty_px=uncertainty,
                  pixel_units="coarser of source and crop")
    if uncertainty > 0 and discrepancy <= uncertainty:
        report["status"] = "within_uncertainty"
        return report
    agreement = _offset_agreement(residuals, folds)
    report["signed_offset_agreement"] = agreement
    if abs(agreement) >= .80:
        report["status"] = "ambiguous_offset"
        return report
    for keep, hold in folds:
        record = {"fit": [views[i].name for i in keep], "check": [views[i].name for i in hold]}
        report["folds"].append(record)
        try:
            parameters, _ = solve(vertices, triangles, [observations[i] for i in keep], **options)
            candidate = local_positions(vertices, parameters)
            def score(points):
                shape = (points-center)/size
                return np.array([views[i].measure(shape, triangles) for i in hold])
            base, trial = score(vertices), score(candidate)
            record["iou_gain_by_view"] = dict(zip(record["check"], (trial[:, 1] - base[:, 1]).tolist()))
            before, after = base.mean(axis=0), trial.mean(axis=0)
            record.update(before=float(before[1]), after=float(after[1]),
                          gain=float(after[1]-before[1]), loss_reduction=float(before[0]-after[0]))
        except (ValueError, np.linalg.LinAlgError) as error:
            record["reason"] = str(error)
    if any("reason" in r for r in report["folds"]):
        return report
    gains = [r["gain"] for r in report["folds"]]
    report.update(mean_gain=float(np.mean(gains)), worst_gain=min(gains),
                  mean_loss_reduction=float(np.mean([r["loss_reduction"] for r in report["folds"]])))
    # Equal sector weights. Demand repeatability, an improvement on both
    # objectives and no large loss in a single direction (two IoU points).
    supported = (report["mean_gain"] > 0 and np.median(gains) > 0 and
                 report["mean_loss_reduction"] > 0 and report["worst_gain"] >= -.02)
    report["status"] = "supported" if supported else "hold"
    return report
