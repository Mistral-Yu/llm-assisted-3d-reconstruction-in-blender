"""Estimate a provisional 3D landmark from matching pixels in registered camera bundles."""

import argparse
from itertools import combinations
import json
from pathlib import Path
import sys

import numpy as np

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alignment.estimate_part_placements import working_frame
from image_pixels import load_pixels
from view_registration import require_registered


def observation(base, row, cache=None):
    require_registered(row)
    if row.get("role", "fit") not in {"fit", "review"}:
        raise ValueError("landmark estimates require fitting or review views")
    camera_path = base / row["camera"]
    if cache is None:
        cache = {}
    if camera_path not in cache:
        cache[camera_path] = json.loads(camera_path.read_bytes())
    camera = cache[camera_path]
    require_registered(camera)
    source = camera.get("world_frame", "source")
    if not isinstance(source, str) or not source or cache.setdefault("source_frame", source) != source:
        raise ValueError("incompatible camera world_frame labels")
    role = camera.get("role", "fit")
    if role not in {"fit", "review"} or (role == "review" and row.get("role", "fit") != "review"):
        raise ValueError("reserved or incompatible camera role")
    if camera["schema"] != 1 or (
        any(camera.get("lens_terms", {}).values()) and not camera.get("rectified")
    ):
        raise ValueError("use the prepared pinhole raster and camera")
    px = np.asarray(row["pixel"], dtype=float)
    width, height = camera["size"]
    if px.shape != (2,) or not (0 <= px[0] < width and 0 <= px[1] < height):
        raise ValueError(f"{camera['name']}: landmark lies outside the prepared raster")
    f1, f2, u0, v0 = camera["intrinsics"]
    if not np.isfinite([f1, f2, u0, v0]).all() or min(f1, f2) <= 0:
        raise ValueError(f"{camera['name']}: invalid camera intrinsics")
    pose = np.asarray(camera["camera_to_world_blender"], dtype=float)
    if pose.shape != (4, 4) or not np.isfinite(pose).all() or not np.allclose(pose[3], [0, 0, 0, 1]):
        raise ValueError(f"{camera['name']}: invalid camera pose")
    rotation = pose[:3, :3]
    if not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5) or np.linalg.det(rotation) <= 0:
        raise ValueError(f"{camera['name']}: expected a rigid camera-to-world pose")
    if camera.get("exclude"):
        key = (camera_path, "mask")
        if key not in cache:
            cache[key] = load_pixels(camera_path.parent / camera["exclude"], mask=True, size=(width, height))
        mask = cache[key]
        x, y = map(int, px)
        if mask[y, x]:
            return camera, pose, px, None
    ray = rotation @ [(px[0] - u0) / f1, -(px[1] - v0) / f2, -1]
    return camera, pose, px, ray / np.linalg.norm(ray)


def rectangle(spec, points):
    """Least-squares rectangle from four declared, cyclic corners in one batch."""
    ids = spec["corners"]
    tol = spec["max_error"]
    if (not isinstance(ids, list) or len(ids) != 4 or len(set(ids)) != 4
            or not all(k in points for k in ids) or isinstance(tol, bool)
            or not isinstance(tol, (float, int)) or not 0 < tol < np.inf):
        raise ValueError("provide four distinct known corner IDs and positive max_error in output units")
    rows = [points[k] for k in ids]
    out = dict(corners=ids, max_error=tol, status="hold")
    if any(r["xyz"] is None for r in rows):
        return dict(out, reason="unresolved_corner")
    if any(r["rms_sensitivity_2px"] > tol for r in rows):
        return dict(out, reason="sensitive_corner")
    xyz = np.asarray([r["xyz"] for r in rows])
    center = xyz.mean(axis=0)
    signs = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
    u, v = signs.T @ (xyz - center) / 2
    # Maximize (u.x)^2 + (v.y)^2 over orthogonal unit axes.
    # For fixed x, y follows the projection of v perpendicular to x.
    x = np.linalg.eigh(np.outer(u, u) - np.outer(v, v))[1][:, -1]
    if x @ u < 0:
        x = -x
    y = v - (v @ x) * x
    width, height = float(u @ x), float(np.linalg.norm(y))
    if min(width, height) <= 4 * tol:
        return dict(out, reason="insufficient_span")
    y /= height
    residuals = xyz - center - signs @ np.array([x * width, y * height]) / 2
    errors = np.linalg.norm(residuals, axis=1)
    out["corner_errors"] = errors.tolist()
    if errors.max() > tol:
        return dict(out, reason="inconsistent_rectangle")
    return dict(out, status="provisional", center=center.tolist(), spans=[width, height],
                axes=[x.tolist(), y.tolist(), np.cross(x, y).tolist()])


def estimate(manifest, max_error_px, min_angle_deg=2.0):
    if not np.isfinite(max_error_px) or max_error_px <= 0 or not 0 < min_angle_deg < 90:
        raise ValueError("provide a positive pixel tolerance and a minimum angle between 0 and 90 degrees")
    data = json.loads(manifest.read_bytes())
    cache = {}
    if "landmarks" not in data:
        if "rectangles" in data:
            raise ValueError("rectangles require a landmark batch")
        return _one(manifest.parent, data, max_error_px, min_angle_deg, cache)
    if "observations" in data or not isinstance(data["landmarks"], list) or not data["landmarks"]:
        raise ValueError("expected a nonempty landmarks list with one shared frame")
    common = {k: data[k] for k in ("units", "alignment") if k in data}
    results = {}
    for item in data["landmarks"]:
        name = item["landmark"]
        if (not isinstance(name, str) or not name or name in results
                or "alignment" in item or "units" in item):
            raise ValueError("use distinct landmark IDs and only one common frame and units")
        row = _one(manifest.parent, {**common, **item}, max_error_px, min_angle_deg, cache)
        if "object_id" in item:
            row["object_id"] = item["object_id"]
        results[name] = row
    lengths = []
    for pair in data.get("distances", []):
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("expected distance endpoints as a pair of IDs")
        a, b = pair
        if a == b or a not in results or b not in results:
            raise ValueError("distances require two different known IDs")
        x, y = results[a]["xyz"], results[b]["xyz"]
        value = None if x is None or y is None else float(np.linalg.norm(np.subtract(x, y)))
        lengths.append(dict(endpoints=[a, b], distance=value))
    gaps = [k for k, r in results.items() if r["status"] == "unresolved"]
    report = dict(status="partial" if gaps else "provisional", unresolved=gaps,
                  units=data.get("units", "relative"), landmarks=list(results.values()), distances=lengths)
    if "rectangles" in data:
        specs = data["rectangles"]
        if not isinstance(specs, dict) or not specs or not all(specs):
            raise ValueError("expected rectangles keyed by face ID")
        report["rectangles"] = {name: rectangle(spec, results) for name, spec in specs.items()}
        if any(face["status"] == "hold" for face in report["rectangles"].values()):
            report["status"] = "partial"
    return report


def _one(base, data, max_error_px, min_angle_deg, cache):
    observations = [observation(base, row, cache) for row in data["observations"]]
    checks = [observation(base, row, cache) for row in data.get("checks", [])]
    names = [camera["name"] for camera, *_ in observations + checks]
    if len(observations) < 2 or len(names) != len(set(names)):
        raise ValueError("provide two or more distinct registered views of the same landmark")
    views = [obs for obs in observations if obs[3] is not None]
    report = {
        "landmark": data["landmark"], "frame": data.get("alignment") or "camera source",
        "source_frame": cache["source_frame"], "units": data.get("units", "relative"), "xyz": None,
        "best_ray_angle_deg": None, "max_error_px": max_error_px,
        "views": [{"id": camera["name"]} for camera, *_ in views], "status": "unresolved",
    }
    excluded = [
        {"id": camera["name"], "reason": "rectification_excluded_pixel"}
        for camera, _, _, ray in observations if ray is None
    ]
    if excluded:
        report["excluded_views"] = excluded
    if len(views) < 2:
        return {**report, "reason": "insufficient_valid_observations"}
    rays = np.asarray([ray for _, _, _, ray in views])
    # Nearly parallel and nearly opposing lines both constrain depth poorly.
    angle = max(np.degrees(np.arccos(np.clip(abs(a @ b), 0, 1))) for a, b in combinations(rays, 2))
    report["best_ray_angle_deg"] = float(angle)
    if angle < min_angle_deg:
        return {**report, "reason": "insufficient_parallax"}
    frame = working_frame(base, data.get("alignment"))
    centers = np.asarray([pose[:3, 3] for _, pose, _, _ in views])
    shift = centers.mean(axis=0)
    projectors = np.eye(3) - rays[:, :, None] * rays[:, None, :]
    # Intersect the viewing lines in least squares using only a 3×3 system.
    xyz = shift + np.linalg.solve(projectors.sum(axis=0),
                                  np.einsum("nij,nj->i", projectors, centers - shift))
    for row, (camera, pose, px, _) in zip(report["views"], views):
        row["observed_px"] = px.tolist()
        x, y, z = pose[:3, :3].T @ (xyz - pose[:3, 3])
        if z >= 0:
            return {**report, "reason": "behind_camera"}
        fx, fy, cx, cy = camera["intrinsics"]
        predicted = np.array([cx + fx * x / -z, cy - fy * y / -z])
        row.update(reprojected_px=predicted.tolist(), error_px=float(np.linalg.norm(predicted - px)))
    if any(row["error_px"] > max_error_px for row in report["views"]):
        return {**report, "reason": "pixel_tolerance_exceeded"}
    if checks:
        report["checks"] = []
        for camera, pose, px, ray in checks:
            x, y, z = pose[:3, :3].T @ (xyz - pose[:3, 3])
            check = dict(id=camera["name"], passed=False)
            if ray is not None and z < 0:
                fx, fy, cx, cy = camera["intrinsics"]
                predicted = np.array([cx + fx * x / -z, cy - fy * y / -z])
                error = float(np.linalg.norm(predicted - px))
                check.update(reprojected_px=predicted.tolist(), observed_px=px.tolist(),
                             error_px=error, passed=error <= max_error_px)
            else:
                check["reason"] = "excluded" if ray is None else "behind_camera"
            report["checks"].append(check)
        if not all(c["passed"] for c in report["checks"]):
            return {**report, "reason": "check_failed"}
    # Differentiate the ray-intersection normal equations with respect to
    # each input pixel. Report RMS displacement for independent 2 px errors.
    derivatives = []
    for (camera, pose, px, ray), center, projector in zip(views, centers, projectors):
        fx, fy, cx, cy = camera["intrinsics"]
        norm = np.linalg.norm([(px[0]-cx)/fx, (px[1]-cy)/fy, 1])
        dr = projector @ pose[:3, :2] / np.array([fx, -fy]) / norm
        delta = center - xyz
        derivatives.append(-dr * (ray @ delta) - np.outer(ray, delta @ dr))
    jac = np.linalg.solve(projectors.sum(axis=0), np.hstack(derivatives))
    report["rms_sensitivity_2px"] = float(2 * np.linalg.norm(frame[:3, :3] @ jac))
    return {**report, "status": "provisional",
            "xyz": (frame[:3, :3] @ xyz + frame[:3, 3]).tolist()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path, help="new JSON report")
    parser.add_argument("--max-error-px", type=float, required=True,
                        help="maximum allowed residual per fitted image in prepared pixels")
    parser.add_argument("--min-angle-deg", type=float, default=2.0,
                        help="minimum angle between the best pair of viewing lines (default: 2)")
    args = parser.parse_args()
    try:
        report = estimate(args.manifest, args.max_error_px, args.min_angle_deg)
        payload = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(payload + "\n")
    except (KeyError, TypeError, ValueError, OSError, np.linalg.LinAlgError) as error:
        parser.exit(2, f"triangulate_landmark: {error}\n")
    if report["status"] == "partial":
        held = [name for name, face in report.get("rectangles", {}).items() if face["status"] == "hold"]
        extra = f", held rectangles: {held}" if held else ""
        parser.exit(1, f"unresolved landmarks: {report['unresolved']}{extra}\n")
    if report["status"] == "unresolved":
        parser.exit(1, f"triangulate_landmark: {report['reason']}\n")


if __name__ == "__main__":
    main()
