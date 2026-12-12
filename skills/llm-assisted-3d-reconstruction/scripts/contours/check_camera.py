"""Check a pinhole camera on static landmarks before using object contours."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


def controls(rows, size, minimum):
    pairs = np.asarray(rows, float)
    if (pairs.ndim != 2 or pairs.shape[1] != 5 or not np.isfinite(pairs).all()
            or len(np.unique(pairs[:, :3], axis=0)) < minimum
            or len(np.unique(pairs[:, 3:], axis=0)) < minimum):
        raise ValueError(f"Supply at least {minimum} distinct finite [X,Y,Z,u,v] landmarks")
    pixels = pairs[:, 3:] / size
    if (np.any(pixels < 0) or np.any(pixels > 1)
            or np.linalg.svd(pixels-pixels.mean(0), compute_uv=False)[1] / np.sqrt(len(pixels)) < .035):
        raise ValueError("Spread static landmarks over the intended image area")
    return pairs


def check(bundle, marks, *, tolerance=2., focal=False):
    """Return a new camera only on support from separate check landmarks.

    X,Y,Z are in the bundle's source frame. The caller must check provenance,
    local coverage, image pairing and the independence of the two point sets.
    """
    if (bundle.get("schema") != 1 or (any(bundle.get("lens_terms", {}).values())
                                       and not bundle.get("rectified"))):
        raise ValueError("Use a rectified schema-1 pinhole bundle")
    if (bundle.get("role", "fit") != "fit" or marks.get("role", "fit") != "fit"
            or bundle.get("registration") == "visual_only"):
        raise ValueError("Only fitting cameras with metric correspondences can be refined")
    size = np.asarray(bundle["size"], float)
    k = np.asarray(bundle["intrinsics"], float)
    pose = np.asarray(bundle["camera_to_world_blender"], float)
    if (size.shape != (2,) or k.shape != (4,) or pose.shape != (4, 4)
            or not all(np.isfinite(x).all() for x in (k, pose, size))
            or min(*size, *k[:2]) <= 0 or not 0 < tolerance < np.inf
            or not np.allclose(pose[3], [0, 0, 0, 1])
            or not np.allclose(pose[:3, :3].T @ pose[:3, :3], np.eye(3), atol=1e-5)
            or np.linalg.det(pose[:3, :3]) <= 0):
        raise ValueError("Expected a rigid pose and valid pinhole calibration")
    info = dict(status="hold", tolerance_px=tolerance)
    try:
        fit = controls(marks.get("fit", []), size, 8)
        test = controls(marks.get("check", []), size, 5)
    except ValueError as exc:
        return None, dict(info, reason=str(exc))
    if any(set(map(tuple, fit[:, k])) & set(map(tuple, test[:, k]))
           for k in (slice(0, 3), slice(3, 5))):
        return None, dict(info, reason="Overlapping fit and check landmarks")
    center = fit[:, :3].mean(0)
    scale = np.sqrt(np.mean(np.sum((fit[:, :3]-center)**2, axis=1)))
    axes = np.diag([1., -1., -1.])
    r0 = axes @ pose[:3, :3].T
    t0 = r0 @ (center-pose[:3, 3])/scale
    initial = np.zeros(7 if focal else 6)

    def residual(x, pairs):
        rot = Rotation.from_rotvec(x[:3]).as_matrix() @ r0
        pt = (pairs[:, :3]-center)/scale @ rot.T + t0 + x[3:6]
        lengths = k[:2]*(np.exp(x[6]) if focal else 1.)
        uv = lengths*pt[:, :2]/np.maximum(pt[:, 2:], 1.e-8) + k[2:]
        return (uv-pairs[:, 3:]).ravel()

    def error(x, pairs):
        norms = np.linalg.norm(residual(x, pairs).reshape(-1, 2), axis=1)
        return float(np.quantile(norms, .90))

    info.update(check_p90_px=error(initial, test), fit_p90_px=error(initial, fit),
                check_count=len(test), fit_count=len(fit))
    if max(info["check_p90_px"], info["fit_p90_px"]) <= tolerance:
        return dict(bundle, registration="verified"), dict(info, status="unchanged")
    if focal and np.linalg.svd((fit[:, :3]-center)/scale, compute_uv=False)[-1] < .03*np.sqrt(len(fit)):
        return None, dict(info, reason="Insufficient depth variation to refine focal length")
    bounds = np.full_like(initial, np.inf)
    bounds[:3] = np.pi
    if focal:
        bounds[6] = .35
    result = least_squares(residual, initial, args=(fit,), loss="soft_l1",
                           f_scale=tolerance/2, x_scale="jac", max_nfev=150,
                           bounds=(-bounds, bounds))
    x = result.x
    fit_err, check_err = error(x, fit), error(x, test)
    info.update(candidate_fit_p90_px=fit_err, candidate_check_p90_px=check_err)
    rot = Rotation.from_rotvec(x[:3]).as_matrix() @ r0
    position = center - scale*rot.T @ (t0+x[3:6])
    depth = (np.vstack([fit, test])[:, :3]-position) @ rot[2]
    if (not result.success or (depth <= 0).any() or fit_err > tolerance
            or check_err > tolerance or check_err >= .9*info["check_p90_px"]
            or np.linalg.matrix_rank(result.jac) < len(x)):
        return None, dict(info, reason="Camera correction not supported by separate checks")
    updated = np.eye(4)
    updated[:3, :3], updated[:3, 3] = rot.T @ axes, position
    new_k = k.copy()
    if focal:
        new_k[:2] *= np.exp(x[6])
    return dict(bundle, camera_to_world_blender=updated.tolist(), intrinsics=new_k.tolist(),
                registration="verified"), dict(info, status="refined")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("controls", type=Path)
    parser.add_argument("output", type=Path, help="New directory for report and accepted bundle")
    parser.add_argument("--tolerance", type=float, default=2., help="90th percentile error in native pixels")
    parser.add_argument("--focal", action="store_true", help="Also refine one common focal multiplier")
    args = parser.parse_args()
    try:
        bundle, info = check(json.loads(args.bundle.read_bytes()), json.loads(args.controls.read_bytes()),
                             tolerance=args.tolerance, focal=args.focal)
        args.output.mkdir(parents=True, exist_ok=False)
        if bundle is not None:
            # Keep paths relative to the original image bundle even if the check is moved.
            import os
            for key in ("photo", "exclude"):
                if bundle.get(key):
                    original = (args.bundle.parent / bundle[key]).resolve()
                    try:
                        bundle[key] = os.path.relpath(original, args.output.resolve())
                    except ValueError:  # Different Windows drives
                        bundle[key] = str(original)
            (args.output/"camera.json").write_text(json.dumps(bundle, indent=2)+"\n", encoding="utf-8")
        (args.output/"report.json").write_text(json.dumps(info, indent=2)+"\n", encoding="utf-8")
        print(json.dumps(info))
    except (KeyError, OSError, ValueError, np.linalg.LinAlgError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
