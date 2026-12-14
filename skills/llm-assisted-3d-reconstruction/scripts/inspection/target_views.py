"""Rank local photo checks by framing, parallax and nearby shared observations."""

from collections import Counter
from itertools import combinations
import json

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from image_pixels import load_pixels
from cameras.view_coverage import _poses, _read


def _intrinsics(folder, binary, required):
    if binary:
        with (folder / "cameras.bin").open("rb") as f:
            for _ in range(_read(f, "Q")[0]):
                idx, model, width, height = _read(f, "IiQQ")
                if idx not in required:
                    # COLMAP parameter counts by binary camera model ID (0–11).
                    counts = (3, 4, 4, 5, 8, 8, 12, 5, 4, 5, 12, 16)
                    if not 0 <= model < len(counts):
                        raise ValueError("unknown binary camera layout; export as COLMAP text")
                    _read(f, f"{counts[model]}d")
                    continue
                if model not in (0, 1):
                    raise ValueError("use a rectified PINHOLE model or prepared camera bundles")
                yield idx, width, height, _read(f, "3d" if model == 0 else "4d")
    else:
        with (folder / "cameras.txt").open(encoding="utf-8-sig") as f:
            for line in f:
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                idx, model, w, h, *params = line.split()
                if int(idx) not in required:
                    continue
                if len(params) != {"SIMPLE_PINHOLE": 3, "PINHOLE": 4}.get(model):
                    raise ValueError("use a rectified PINHOLE model or prepared camera bundles")
                yield int(idx), int(w), int(h), list(map(float, params))


def load_projections(path, data, active, names):
    """Matrices map source XYZ to homogeneous image coordinates in unit frames."""
    result = {}

    def add(name, size, intrinsics, rotation, center):
        w, h = size
        fx, fy, cx, cy = intrinsics
        if not np.isfinite([w, h, fx, fy, cx, cy]).all() or min(w, h, fx, fy) <= 0:
            raise ValueError(f"{name}: invalid calibration")
        k = np.array([[fx/w, 0, cx/w], [0, fy/h, cy/h], [0, 0, 1]])
        result[name] = k @ np.column_stack((rotation, -rotation @ center))

    raw = {}
    for key in names:
        row = active[key]
        if "camera_bundle" not in row:
            raw[row.get("image", key)] = key
            continue
        bundle = json.loads((path.parent / row["camera_bundle"]).read_bytes())
        if (bundle.get("schema", 1) != 1
                or (any(bundle.get("lens_terms", {}).values()) and not bundle.get("rectified"))):
            raise ValueError(f"{key}: use a rectified pinhole bundle")
        pose = np.asarray(bundle["camera_to_world_blender"], float)
        if (pose.shape != (4, 4) or not np.isfinite(pose).all()
                or not np.allclose(pose[3], [0, 0, 0, 1])):
            raise ValueError(f"{key}: invalid pose")
        rotation = np.diag([1, -1, -1]) @ pose[:3, :3].T
        if (not np.allclose(rotation @ rotation.T, np.eye(3), atol=1e-5)
                or np.linalg.det(rotation) < 0):
            raise ValueError(f"{key}: expected a rigid camera")
        add(key, bundle["size"], bundle["intrinsics"], rotation, pose[:3, 3])
    if raw:
        if "colmap" not in data:
            raise ValueError("local targeting needs calibrated cameras, not centers alone")
        folder = path.parent / data["colmap"]
        binary = not (folder / "images.txt").exists()
        poses = [(image, pose, cam_id) for _, image, pose, cam_id in _poses(folder, binary)
                 if image in raw]
        required = {cid for _, _, cid in poses}
        cameras = {k: (w, h, p) for k, w, h, p in _intrinsics(folder, binary, required)}
        for image, pose, cam_id in poses:
            w, h, p = cameras[cam_id]
            qw, x, y, z, *t = pose
            r = Rotation.from_quat([x, y, z, qw]).as_matrix()
            add(raw[image], (w, h), [p[0], *p] if len(p) == 3 else p, r, -r.T @ t)
    return np.stack([result[k] for k in names])


def targeted(space, used, anchors, budget, margin):
    if space is None or space.projections is None:
        raise ValueError("target selection needs tracks and verified projections")
    xyz = np.asarray(anchors, float)
    if (xyz.ndim != 2 or xyz.shape[1] != 3 or not len(xyz) or not np.isfinite(xyz).all()
            or not 0 <= margin < .5):
        raise ValueError("expected finite XYZ anchors and 0 <= margin < 0.5")
    projected = np.c_[xyz, np.ones(len(xyz))] @ space.projections.transpose(0, 2, 1)
    z = projected[:, :, 2:]
    xy = projected[:, :, :2]
    valid = np.all((z > 0) & (xy >= z*margin) & (xy < z*(1-margin)), axis=(1, 2))
    if not np.allclose((space.projections[:, :, :3] @ space.centers[..., None])[:, :, 0],
                       -space.projections[:, :, 3], atol=1e-6, rtol=1e-8):
        raise ValueError("camera centers differ from the track coordinate frame")
    for i, path in space.bundle_paths.items():
        if not valid[i]:
            continue
        bundle = json.loads(path.read_bytes())
        if bundle.get("exclude"):
            size = tuple(bundle["size"])
            mask = load_pixels(path.parent / bundle["exclude"], mask=True, size=size)
            u, v = np.floor(xy[i] / z[i] * size).astype(int).T
            valid[i] = not mask[v, u].any()
    available = {int(i) for i in np.flatnonzero(valid) if space.ids[i] not in used}
    if not available or not budget:
        return []
    if space.tree is None:
        space.tree = cKDTree(space.points)
    votes, shared, support = Counter(), Counter(), Counter()
    low, high = np.cos(np.radians(space.angles[::-1]))
    for p in xyz:
        local = Counter()
        distances, rows = space.tree.query(p, k=min(48, space.sampled))
        distances = np.atleast_1d(distances)
        scale = max(distances[min(len(distances)-1, 7)], space.size * 1e-8)
        for dist, row in zip(distances, np.atleast_1d(rows)):
            if dist > 2 * space.size:
                continue
            weight = 1 / (1 + (dist / scale)**2)
            cameras = sorted(i for i in space.tracks[row] if valid[i])
            for i in cameras:
                votes[i] += weight
            # Bound quadratic work for exceptionally long tracks.
            if len(cameras) > 64:
                cameras = [cameras[j] for j in np.linspace(0, len(cameras)-1, 64, dtype=int)]
            for pair in combinations(cameras, 2):
                local[pair] += weight
        rays = space.centers - p
        rays /= np.maximum(np.linalg.norm(rays, axis=1, keepdims=True), np.finfo(float).tiny)
        for (i, j), score in local.items():
            if low <= rays[i] @ rays[j] <= high:
                shared[i, j] += score
                support[i, j] += 1

    ranked = [(support[i, j], score, i, j) for (i, j), score in shared.items()]
    batches = []
    for ok, score, i, j in sorted(ranked, reverse=True):
        new = [v for v in (i, j) if v in available]
        if not new or len(new) > budget:
            continue
        batches.append(dict(views=[space.ids[v] for v in new], reason="target_pair",
                            pair=[space.ids[i], space.ids[j]], angle_supported=ok,
                            shared_weight=float(score)))
        available.difference_update(new)
        budget -= len(new)
        if not budget:
            break
    for i in sorted(available, key=lambda i: (-votes[i], i))[:budget]:
        batches.append(dict(views=[space.ids[i]], reason="target_nearby" if votes[i] else "framing_only"))
    return batches
