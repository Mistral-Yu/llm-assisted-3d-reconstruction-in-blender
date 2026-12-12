"""Map image points onto one known plane. Does not infer a 3-D pose or depth."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import Delaunay, QhullError


def _normalize(points):
    center = points.mean(0)
    scale = np.linalg.norm(points-center)/np.sqrt(2*len(points))
    if not scale > 0:
        raise ValueError("Coincident landmarks")
    matrix = np.eye(3)
    matrix[:2, 2] = -center
    matrix[:2] /= scale
    return (points-center)/scale, matrix


def _map(points, matrix):
    p = points @ matrix[:, :2].T + matrix[:, 2]
    if not (np.all(p[:, 2] > 0) or np.all(p[:, 2] < 0)):
        raise ValueError("Landmarks cross a projective horizon")
    return p[:, :2]/p[:, 2:]


def estimate(data, tolerance=2.):
    """Fit [plane x,y, image u,v] pairs and test on separate same-plane pairs."""
    pairs = np.asarray(data.get("fit", []), float)
    if (pairs.ndim != 2 or pairs.shape[1] != 4 or len(pairs) < 4
            or not np.isfinite(pairs).all() or not 0 < tolerance < np.inf):
        raise ValueError("Provide four or more finite [x,y,u,v] landmarks and a positive tolerance")
    src, a = _normalize(pairs[:, :2])
    dst, b = _normalize(pairs[:, 2:])
    p = np.column_stack([src, np.ones(len(src))])
    z = np.zeros_like(p)
    design = np.vstack([np.column_stack([p, z, -dst[:, :1]*p]),
                        np.column_stack([z, p, -dst[:, 1:]*p])])
    _, s, vh = np.linalg.svd(design, full_matrices=len(design) < 9)
    if s[7] < 1.e-6*s[0]:
        raise ValueError("Choose non-collinear landmarks spanning the plane")
    h = np.linalg.solve(b, vh[-1].reshape(3, 3)) @ a
    report = dict(status="hold", tolerance_px=tolerance, scope="one plane only")
    checks = np.asarray(data.get("check", []), float)
    if not checks.size:
        return dict(report, reason="No separate same-plane correspondence")
    if checks.ndim != 2 or checks.shape[1] != 4 or not np.isfinite(checks).all():
        raise ValueError("Expected finite [x,y,u,v] check landmarks")
    if any(set(map(tuple, pairs[:, i:i+2])) & set(map(tuple, checks[:, i:i+2])) for i in (0, 2)):
        return dict(report, reason="Overlapping fit and check landmarks")
    all_rows = np.vstack([pairs, checks])
    errors = np.linalg.norm(_map(all_rows[:, :2], h) - all_rows[:, 2:], axis=1)
    report.update(max_fit_px=float(errors[:len(pairs)].max()), max_check_px=float(errors[len(pairs):].max()))
    if errors.max() > tolerance:
        return dict(report, reason="Inconsistent plane or image measurements")
    locations = np.asarray(data.get("pixels", []), float)
    if locations.ndim != 2 or locations.shape[1] != 2 or not np.isfinite(locations).all():
        raise ValueError("Supply image pixels [[u,v], ...] on the same plane")
    inside = Delaunay(pairs[:, 2:]).find_simplex(locations) >= 0
    estimates = [None]*len(locations)
    if inside.any():
        for idx, point in zip(np.flatnonzero(inside), _map(locations[inside], np.linalg.inv(h))):
            estimates[idx] = point.tolist()
    return dict(report, status="plane_only", xy=estimates, outside=int((~inside).sum()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("marks", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tolerance", type=float, default=2.)
    args = parser.parse_args()
    try:
        result = estimate(json.loads(args.marks.read_bytes()), args.tolerance)
        with args.output.open("x", encoding="utf-8") as fp:
            json.dump(result, fp, indent=2, allow_nan=False)
            fp.write("\n")
        print(result["status"], args.output)
    except (OSError, ValueError, np.linalg.LinAlgError, QhullError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
