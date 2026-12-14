"""Motion subspaces and local regions for calibrated contour fitting."""
from dataclasses import replace

import numpy as np
from PIL import Image, ImageDraw

from contours.deformation import taper


class WeakEvidence(ValueError):
    """Keep the source model and report why this fit cannot be used."""


def observable_axes(hessian, *, axis=None, normal=None, rays=None):
    """Solve only in directions with measurable image response before priors."""
    if axis is not None and normal is not None:
        raise ValueError("Choose an axis or a tangent plane, not both")
    allowed = np.eye(3)
    if axis is not None or normal is not None:
        v = np.asarray(axis if axis is not None else normal, float)
        if v.shape != (3,) or not np.isfinite(v).all() or not np.linalg.norm(v):
            raise ValueError("Expected a finite non-zero 3-vector")
        q, _ = np.linalg.qr(v[:, None], mode="complete")
        allowed = q[:, :1] if axis is not None else q[:, 1:]
    if rays is not None:
        # A projected size change can imitate motion along nearly parallel
        # viewing rays. Direction coverage does not depend on object shape.
        vals, axes = np.linalg.eigh(allowed.T @ rays @ allowed)
        allowed = allowed @ axes[:, vals > .025]
    values, vectors = np.linalg.eigh(allowed.T @ hessian @ allowed)
    strongest = np.linalg.eigvalsh(hessian)[-1]
    # A normal matrix contains squared singular values. Keep motions that
    # yield at least 5% of the strongest contour response in pixel space.
    keep = values > .05**2*max(0., strongest)
    if not keep.any():
        raise WeakEvidence("Requested motion is weakly observed in these views")
    return (np.eye(3) if keep.sum() == 3 else allowed @ vectors[:, keep])


def local_mesh(vertices, faces, region, feather):
    """All faces touching movable vertices plus a fixed ring. No new vertices."""
    weights = taper(vertices, region, feather)
    if not np.any(weights == 1):
        raise WeakEvidence("No vertices in the core. Split long faces before a local fit")
    moving = np.any(weights[faces] > 0, axis=1)
    if not moving.any():
        raise WeakEvidence("No incident triangles in the region")
    ring = np.zeros(len(vertices), bool)
    ring[faces[moving]] = True
    select = np.any(ring[faces], axis=1)
    used, indices = np.unique(faces[select], return_inverse=True)
    patch = indices.reshape(-1, 3)
    # An edge shared with the remainder is an artificial boundary. Its entire
    # adjacent ring stays fixed, so projecting it once per view is sufficient.
    external = np.zeros(len(vertices), bool)
    external[faces[~select]] = True
    edges = np.stack([patch, np.roll(patch, 1, axis=1)], axis=-1).reshape(-1, 2)
    seam = np.all(external[used[edges]], axis=1)
    cuts = np.unique(np.sort(edges[seam], axis=1), axis=0)
    return vertices[used], patch, cuts


def exclude_cuts(view, projected, cuts):
    """Never pair a contour with the fixed boundary of a selected patch."""
    if not len(cuts):
        return view
    h, w = view.valid.shape
    domain = Image.fromarray(view.valid)
    draw = ImageDraw.Draw(domain)
    for a, b in projected[cuts, :2]:
        draw.line([tuple(a), tuple(b)], fill=0, width=5)
    return replace(view, valid=np.asarray(domain, bool))
