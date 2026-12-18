"""Suggest image observations for projected structural corners. Never edit the mesh."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alignment.triangulate_landmark import observation, _one as check_depth
from alignment.estimate_part_placements import working_frame
from image_pixels import load_pixels


def segments(rgb):
    try:
        import cv2
    except ImportError as exc:
        raise ImportError("corner proposals need the optional opencv-python-headless package") from exc
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    log = np.uint8(255 * np.log1p(np.arange(256)) / np.log(256))[gray]
    detector = cv2.createLineSegmentDetector(cv2.LSD_REFINE_NONE)
    lines = []
    for channel in (gray, log):
        result = detector.detect(channel)[0]
        if result is not None:
            lines.extend(result.reshape(-1, 2, 2) + 0.5)
    return np.asarray(lines).reshape(-1, 2, 2)


def unmasked(lines, valid):
    # Check entire segments, not just their tips. Bound memory on large rasters.
    import cv2

    safe = cv2.erode(valid.astype("uint8"), np.ones((5, 5), "uint8")).astype(bool)
    kept = []
    for a, b in lines:
        if np.any(np.minimum(a, b) < 0) or np.any(np.maximum(a, b) >= safe.shape[::-1]):
            continue
        xy = np.linspace(a, b, int(np.linalg.norm(b - a) * 2) + 2).astype(int)
        if safe[xy[:, 1], xy[:, 0]].all():
            kept.append([a, b])
    return np.asarray(kept).reshape(-1, 2, 2), safe


def junctions(uv, lines, size, valid):
    """Find two arms starting near a corner, directed toward its neighbors."""

    center = uv[0]
    arms = uv[1:] - center
    spans = np.linalg.norm(arms, axis=1)
    if spans.min() < 20 or not len(lines):
        return []
    directions = arms / spans[:, None]
    if abs(directions[0] @ directions[1]) > 0.94:
        return []
    radius = min(0.42 * spans.max(), 0.95 * spans.min(), 0.2 * min(size))
    delta = lines[:, 1] - lines[:, 0]
    length = np.linalg.norm(delta, axis=1)
    dirs = delta / np.maximum(length[:, None], 1e-8)
    sides = []
    for axis, span in zip(directions, spans):
        dot = dirs @ axis
        start = np.where((dot > 0)[:, None], lines[:, 0], lines[:, 1])
        dist = np.linalg.norm(start - center, axis=1)
        keep = (dist < radius + 0.15 * span) & (abs(dot) > 0.90) & (length > max(10, 0.18 * span))
        score = np.minimum(length / span, 1.0) - 3 * (1 - abs(dot)) - 0.24 * dist / radius
        ids = np.flatnonzero(keep)
        ids = ids[np.argsort(-score[ids])[:12]]
        sides.append([(start[j], np.sign(dot[j]) * dirs[j], score[j]) for j in ids])
    options = []
    for a, u, s in sides[0]:
        for b, v, t in sides[1]:
            if abs(u @ v) > 0.95:
                continue
            offsets = np.linalg.solve(np.column_stack([u, -v]), b - a)
            gap = np.abs(offsets) / spans
            p = a + u * offsets[0]
            if np.any(p < 1) or np.any(p >= np.array(size) - 1) or not valid[int(p[1]), int(p[0])]:
                continue
            if np.max(gap) > 0.18 or np.linalg.norm(p - center) > radius:
                continue
            quality = s + t - 2 * gap.sum()
            if quality > 0.32:
                options.append((quality, p))
    best = []
    for score, p in sorted(options, key=lambda x: -x[0]):
        if all(np.linalg.norm(p - q) > 4 for _, q in best):
            best.append((score, p))
    return best[:6]


def transfer(h, point):
    p = h @ np.r_[point, 1.0]
    if p[2] <= 0:
        return None
    return p[:2] / p[2]


def consensus(views, tolerance):
    """Match observations by symmetric transfer through the approximate face."""
    tracks = {}
    for i, (h, choices) in enumerate(views):
        for idx, (score, p) in enumerate(choices):
            anchor = transfer(np.linalg.inv(h), p)
            if anchor is None:
                continue
            matches = {i: idx}
            weights = [score]
            for j, (other, opts) in enumerate(views):
                if i == j or not opts:
                    continue
                pred = transfer(other, anchor)
                if pred is None:
                    continue
                pool = []
                for n, (s, q) in enumerate(opts):
                    back = transfer(h @ np.linalg.inv(other), q)
                    if back is None:
                        continue
                    err = max(np.linalg.norm(pred - q), np.linalg.norm(p - back))
                    if err <= tolerance:
                        pool.append((s - 0.15 * err / tolerance, n))
                if pool:
                    w, matches[j] = max(pool)
                    weights.append(w)
            if len(matches) >= 2 and len(matches) * 2 > len(views):
                key = tuple(sorted(matches.items()))
                tracks[key] = max(tracks.get(key, 0.0), sum(weights) / len(views))
    ordered = sorted(tracks, key=tracks.get, reverse=True)
    if not ordered or tracks[ordered[0]] < 0.74:
        return [], "weak_or_inconsistent"
    best = dict(ordered[0])
    for alt in ordered[1:]:
        if tracks[alt] < tracks[ordered[0]] - 0.16:
            break
        if any(j in best and best[j] != n for j, n in alt):
            return [], "ambiguous"
    return [(j, views[j][1][n][1]) for j, n in best.items()], None


def propose(path):
    spec = json.loads(path.read_bytes())
    if spec.get("role", "fit") != "fit" or spec.get("registration", "verified") != "verified":
        raise ValueError("use only verified fit views")
    points = np.asarray(spec["face"], float)
    if (
        points.ndim != 2
        or points.shape[1] != 3
        or len(points) < 3
        or not np.isfinite(points).all()
        or len(np.unique(points, axis=0)) != len(points)
    ):
        raise ValueError("use distinct finite XYZ corners in perimeter order")
    tol = float(spec.get("tolerance_px", 4))
    if not 0 < tol <= 10:
        raise ValueError("expected a transfer tolerance in (0, 10] pixels")
    base = path.parent
    frame = working_frame(base, spec.get("alignment"))
    center = points.mean(0)
    _, singular, axes = np.linalg.svd(points - center, full_matrices=False)
    if singular[1] < 1e-5 * singular[0] or singular[2] > 1e-4 * singular[1]:
        raise ValueError("expected a nondegenerate planar face")
    plane = np.column_stack([axes[:2].T, center])
    world = np.linalg.solve(frame, np.vstack([plane, [0, 0, 1]]))
    corners = (points - center) @ axes[:2].T
    rows = spec["views"]
    if len(rows) < 2:
        raise ValueError("need two or more independent fit views")
    cache, groups, names, cameras, directions = {}, set(), set(), set(), []
    candidates = [[] for _ in points]
    for row in rows:
        if row.get("visible", True) is not True:
            raise ValueError("omit occluded faces or supply an exclusion mask")
        if row.get("role", "fit") != "fit" or row.get("registration") != "verified":
            raise ValueError("use only verified fit views")
        # Reuse the landmark camera validation and rectification mask cache.
        camera, pose, _, _ = observation(base, dict(row, pixel=[0.5, 0.5]), cache)
        name = camera["name"]
        group = row.get("group", name)
        photo = (base / row["camera"]).parent / camera["photo"]
        direction = world[:3, 2] - pose[:3, 3]
        if (
            not group
            or group in groups
            or name in names
            or photo.resolve() in cameras
            or np.linalg.norm(direction) == 0
        ):
            raise ValueError("use distinct cameras, groups and photographs")
        direction /= np.linalg.norm(direction)
        if any(abs(direction @ old) > 0.99999 for old in directions):
            raise ValueError("repeated viewing direction")
        directions.append(direction)
        names.add(name)
        cameras.add(photo.resolve())
        groups.add(group)
        fx, fy, cx, cy = camera["intrinsics"]
        h = np.array([[fx, 0, -cx], [0, -fy, -cy], [0, 0, -1]]) @ np.linalg.inv(pose)[:3] @ world
        size = tuple(camera["size"])
        uv = [transfer(h, p) for p in corners]
        if any(p is None or not np.isfinite(p).all() for p in uv) or np.linalg.matrix_rank(h) < 3:
            raise ValueError("face behind camera or viewed edge-on")
        rgb = load_pixels(photo, size=size)
        valid = np.ones(rgb.shape[:2], bool)
        if camera.get("exclude"):
            valid &= ~cache[(base / row["camera"], "mask")]
        if row.get("exclude"):
            valid &= ~load_pixels(base / row["exclude"], mask=True, size=size)
        # Keep the detector local on high resolution photos. Never resize the pixel grid.
        xy = np.asarray(uv)
        pad = int(0.2 * min(size)) + 16
        x0, y0 = np.maximum(np.floor(xy.min(0)).astype(int) - pad, 0)
        x1, y1 = np.minimum(np.ceil(xy.max(0)).astype(int) + pad, size)
        if x1 - x0 < 20 or y1 - y0 < 20:
            lines = np.empty((0, 2, 2))
        elif max(size) > 1600:
            lines = segments(rgb[y0:y1, x0:x1]) + [x0, y0]
        else:
            lines = segments(rgb)
        if not valid.all():
            lines, valid = unmasked(lines, valid)
        for i, options in enumerate(candidates):
            arms = np.array([uv[i], uv[i - 1], uv[(i + 1) % len(uv)]])
            choices = junctions(arms, lines, size, valid)
            options.append((h, choices))
    results, held = [], {}
    for i, options in enumerate(candidates):
        matches, reason = consensus(options, tol)
        if reason:
            held[str(i)] = reason
        else:
            item = dict(
                landmark=str(i),
                observations=[dict(camera=rows[j]["camera"], pixel=p.tolist()) for j, p in matches],
            )
            # A consistent plane transfer alone is not evidence of usable depth.
            trial = check_depth(base, item, min(3.0, tol), 2.0, cache)
            if trial["status"] == "unresolved" and trial["reason"] != "insufficient_parallax":
                held[str(i)] = trial["reason"]
                continue
            item["depth_check"] = trial.get("reason", "provisional")
            item["ray_angle_deg"] = trial["best_ray_angle_deg"]
            results.append(item)
    # A junction cannot identify two different face corners in the same view.
    collisions = set()
    by_camera = {}
    for r in results:
        for obs in r["observations"]:
            seen = by_camera.setdefault(obs["camera"], [])
            for name, px in seen:
                if np.linalg.norm(np.subtract(px, obs["pixel"])) <= tol:
                    collisions.update([name, r["landmark"]])
            seen.append((r["landmark"], obs["pixel"]))
    held.update({name: "shared_junction" for name in sorted(collisions)})
    results = [r for r in results if r["landmark"] not in collisions]
    return dict(status="review" if results else "hold", candidates=results, held=held)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        report = propose(args.manifest)
        with args.report.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write("\n")
    except (ValueError, TypeError, KeyError, OSError, ImportError, np.linalg.LinAlgError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
