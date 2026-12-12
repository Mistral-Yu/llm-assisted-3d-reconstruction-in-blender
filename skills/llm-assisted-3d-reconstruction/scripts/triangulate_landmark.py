"""Estimate a provisional 3D landmark from matching pixels in registered camera bundles."""

import argparse
from itertools import combinations
import json
from pathlib import Path

import numpy as np

from estimate_part_placements import working_frame
from image_pixels import load_pixels
from view_registration import require_registered


def observation(base, row):
    require_registered(row)
    if row.get("role", "fit") not in {"fit", "review"}:
        raise ValueError("landmark estimates require fitting or review views")
    camera_path = base / row["camera"]
    camera = json.loads(camera_path.read_bytes())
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
        mask = load_pixels(camera_path.parent / camera["exclude"], mask=True, size=(width, height))
        x, y = map(int, px)
        if mask[y, x]:
            return camera, pose, px, None
    ray = rotation @ [(px[0] - u0) / f1, -(px[1] - v0) / f2, -1]
    return camera, pose, px, ray / np.linalg.norm(ray)


def estimate(manifest, max_error_px, min_angle_deg=2.0):
    if not np.isfinite(max_error_px) or max_error_px <= 0 or not 0 < min_angle_deg < 90:
        raise ValueError("provide a positive pixel tolerance and a minimum angle between 0 and 90 degrees")
    data = json.loads(manifest.read_bytes())
    observations = [observation(manifest.parent, row) for row in data["observations"]]
    names = [camera["name"] for camera, *_ in observations]
    if len(names) < 2 or len(names) != len(set(names)):
        raise ValueError("provide two or more distinct registered views of the same landmark")
    views = [obs for obs in observations if obs[3] is not None]
    report = {
        "landmark": data["landmark"], "frame": data.get("alignment") or "camera source",
        "units": data.get("units", "relative"), "xyz": None,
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
    frame = working_frame(manifest.parent, data.get("alignment"))
    centers = np.asarray([pose[:3, 3] for _, pose, _, _ in views])
    shift = centers.mean(axis=0)
    projectors = np.eye(3) - rays[:, :, None] * rays[:, None, :]
    # Intersect the viewing lines in least squares using only a 3×3 system.
    xyz = shift + np.linalg.solve(projectors.sum(axis=0),
                                  np.einsum("nij,nj->i", projectors, centers - shift))
    for row, (camera, pose, px, _) in zip(report["views"], views):
        x, y, z = pose[:3, :3].T @ (xyz - pose[:3, 3])
        if z >= 0:
            return {**report, "reason": "behind_camera"}
        fx, fy, cx, cy = camera["intrinsics"]
        predicted = np.array([cx + fx * x / -z, cy - fy * y / -z])
        row.update(reprojected_px=predicted.tolist(), error_px=float(np.linalg.norm(predicted - px)))
    if any(row["error_px"] > max_error_px for row in report["views"]):
        return {**report, "reason": "pixel_tolerance_exceeded"}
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
    if report["status"] == "unresolved":
        parser.exit(1, f"triangulate_landmark: {report['reason']}\n")


if __name__ == "__main__":
    main()
