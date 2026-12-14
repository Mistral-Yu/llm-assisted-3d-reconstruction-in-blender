"""Fit one candidate support plane from an XYZ point subset in a NumPy .npy file."""

import argparse
import json

import numpy as np


def fit_plane(points, tolerance, *, seed=0, sample_size=8192, trials=128, batch_size=65536):
    """Estimate a plane from a bounded sample, then refine and score it in batches."""
    if points.ndim != 2 or points.shape[1] != 3 or len(points) < 3:
        raise ValueError("expected at least three XYZ rows")
    if not np.issubdtype(points.dtype, np.number) or np.iscomplexobj(points):
        raise ValueError("expected real numeric XYZ coordinates")
    if not np.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("distance tolerance must be positive and finite")
    rng = np.random.default_rng(seed)
    size = min(len(points), sample_size)
    sample = np.asarray(points[rng.choice(len(points), size, replace=False)], dtype=np.float64)
    if not np.isfinite(sample).all():
        raise ValueError("XYZ coordinates must be finite")

    best_key = (2, -np.inf)
    best = None
    for _ in range(trials):
        a, b, c = sample[rng.choice(size, 3, replace=False)]
        u, v = b - a, c - a
        normal = np.cross(u, v)
        length = np.linalg.norm(normal)
        if length <= np.linalg.norm(u) * np.linalg.norm(v) * 1e-10:
            continue
        normal /= length
        residuals = np.abs((sample - a) @ normal)
        inliers = residuals <= tolerance
        count = int(inliers.sum())
        if count < 3:
            continue
        key = (count, -float(residuals[inliers].mean()))
        if key > best_key:
            best_key, best = key, (a, normal)
    if best is None:
        raise ValueError("no non-collinear plane candidate")

    origin, normal = best
    count = 0
    mean = np.zeros(3)
    scatter = np.zeros((3, 3))
    for start in range(0, len(points), batch_size):
        batch = np.asarray(points[start:start + batch_size], dtype=np.float64)
        if not np.isfinite(batch).all():
            raise ValueError("XYZ coordinates must be finite")
        inliers = batch[np.abs((batch - origin) @ normal) <= tolerance]
        n = len(inliers)
        if not n:
            continue
        center = inliers.mean(axis=0)
        centered = inliers - center
        delta = center - mean
        scatter += centered.T @ centered + np.outer(delta, delta) * (count * n / (count + n))
        mean += delta * (n / (count + n))
        count += n
    if count < 3:
        raise ValueError("fewer than three supporting points")
    eigenvalues, eigenvectors = np.linalg.eigh(scatter / count)
    if eigenvalues[1] <= max(eigenvalues[2], 0.0) * 1e-10:
        raise ValueError("supporting points are collinear")
    normal = eigenvectors[:, 0]
    if normal[np.argmax(np.abs(normal))] < 0:
        normal = -normal

    support = 0
    square_error = 0.0
    for start in range(0, len(points), batch_size):
        batch = np.asarray(points[start:start + batch_size], dtype=np.float64)
        distances = (batch - mean) @ normal
        inliers = distances[np.abs(distances) <= tolerance]
        support += len(inliers)
        square_error += float(inliers @ inliers)
    if support < 3:
        raise ValueError("refined plane has fewer than three supporting points")
    return {
        "origin": mean.tolist(), "normal": normal.tolist(), "tolerance": tolerance,
        "inlier_count": support, "point_count": len(points),
        "inlier_rms": (square_error / support) ** 0.5,
        "fit_in_plane_stddev": np.sqrt(np.maximum(eigenvalues[1:], 0)).tolist(),
        "status": "visual_review_required",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("points", help="candidate area's finite N×3 XYZ rows in source units")
    parser.add_argument("--tolerance", required=True, type=float, help="inlier distance in source units")
    parser.add_argument("--seed", type=int, default=0, help="nonnegative sampling seed")
    args = parser.parse_args()
    try:
        points = np.load(args.points, mmap_mode="r", allow_pickle=False)
        if not isinstance(points, np.ndarray):
            raise ValueError("supply a single .npy array")
        print(json.dumps(fit_plane(points, args.tolerance, seed=args.seed), indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
