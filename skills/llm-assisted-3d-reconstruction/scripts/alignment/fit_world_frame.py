"""Estimate a source-to-working-world similarity from paired 3D survey controls."""

import argparse
import json
from pathlib import Path

import numpy as np


def pairs(rows, minimum):
    arr = np.asarray(rows, dtype=np.float64)
    if (
        arr.ndim != 2
        or arr.shape[1] != 6
        or len(arr) < minimum
        or not np.isfinite(arr).all()
    ):
        raise ValueError(
            f"expected at least {minimum} finite [source XYZ, working XYZ] rows"
        )
    return arr[:, :3], arr[:, 3:]


def fit_frame(controls):
    source, target = pairs(controls["fit"], 3)
    check_source, check_target = pairs(controls["check"], 1)
    if any(np.any(np.all(source == row, axis=1)) for row in check_source):
        raise ValueError("check points must be held out from fitting")
    x, y = source - source.mean(axis=0), target - target.mean(axis=0)
    for coords in (x, y):
        sv = np.linalg.svd(coords, compute_uv=False)
        if sv[0] == 0 or sv[1] < sv[0] * 1e-6:
            raise ValueError(
                "controls must span at least two well-separated directions"
            )
    u, singular, vt = np.linalg.svd(y.T @ x)
    signs = np.ones(3)
    signs[-1] = np.linalg.det(u @ vt)
    rotation = (u * signs) @ vt
    scale = np.dot(singular, signs) / np.sum(x * x)
    if scale <= 0 or not np.isfinite(scale):
        raise ValueError("invalid scale")
    linear = scale * rotation
    offset = target.mean(axis=0) - linear @ source.mean(axis=0)
    transform = np.eye(4)
    transform[:3, :3] = linear
    transform[:3, 3] = offset

    def residual(a, b):
        return np.linalg.norm(a @ linear.T + offset - b, axis=1).tolist()

    return {
        "world_from_source": transform.tolist(),
        "scale": float(scale),
        "fit_errors": residual(source, target),
        "check_errors": residual(check_source, check_target),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("controls", type=Path, help="JSON object with fit and check arrays")
    p.add_argument(
        "output", type=Path, help="new frame JSON; errors are in working-world units"
    )
    args = p.parse_args()
    try:
        result = fit_frame(json.loads(args.controls.read_bytes()))
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write("\n")
    except (ValueError, KeyError, OSError, TypeError) as exc:
        p.exit(2, f"fit_world_frame: {exc}\n")


if __name__ == "__main__":
    main()
