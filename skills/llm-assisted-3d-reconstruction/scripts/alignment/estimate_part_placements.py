"""Estimate provisional part positions from reviewed masks and COLMAP tracks."""

import argparse
from collections import defaultdict
from itertools import combinations, compress
import json
from pathlib import Path
import sys

import numpy as np

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from image_pixels import load_pixels
from view_registration import require_measurement_camera, require_registered


def image_tracks(path, names):
    found = {}
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            fields = line.strip().split(maxsplit=9)
            observations = next(stream, None)
            if len(fields) != 10 or observations is None:
                raise ValueError(f"{path}: expected COLMAP pose and POINTS2D rows")
            name = fields[9]
            if name not in names:
                continue
            tokens = observations.split()
            if name in found or len(tokens) % 3:
                raise ValueError(f"{name}: duplicate image or incomplete track observation")
            found[name] = [
                (float(u), float(v), int(point))
                for u, v, point in zip(tokens[::3], tokens[1::3], tokens[2::3])
                if point != "-1"
            ]
    missing = names - found.keys()
    if missing:
        raise ValueError(f"camera images not registered: {', '.join(sorted(missing))}")
    return found


def mask_points(tracks, camera, masks):
    w, h = camera["size"]
    left, top, _, _ = camera["crop"]
    sx, sy = camera["resize"]
    ids, pixels = [], []
    for u, v, point in tracks:
        x, y = (u - left) * sx, (v - top) * sy
        if 0 <= x < w and 0 <= y < h:
            ids.append(point)
            pixels.append((int(x), int(y)))
    x, y = np.asarray(pixels, dtype=np.intp).reshape(-1, 2).T
    for part, path in masks.items():
        mask = load_pixels(path, mask=True, size=(w, h))
        yield part, set(compress(ids, mask[y, x]))


def read_points(path, wanted):
    points = {}
    if not wanted:
        return points
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            row = line.split()
            if not row or row[0].startswith("#"):
                continue
            point = int(row[0])
            if point in wanted:
                if point in points or len(row) < 8:
                    raise ValueError(f"{path}: invalid or duplicate point {point}")
                points[point] = [float(v) for v in row[1:4]]
    if points.keys() != wanted:
        raise ValueError("tracked points are absent from points3D.txt; use the same reconstruction")
    return points


def working_frame(base, alignment):
    if alignment is None:
        return np.eye(4)
    frame = np.asarray(json.loads((base / alignment).read_bytes())["world_from_source"], dtype=float)
    if frame.shape != (4, 4) or not np.isfinite(frame).all() or not np.allclose(frame[3], [0, 0, 0, 1]):
        raise ValueError("expected a finite homogeneous world_from_source matrix")
    linear = frame[:3, :3]
    scale = np.linalg.norm(linear[:, 0])
    if scale == 0:
        raise ValueError("world frame must use positive uniform scale")
    rotation = linear / scale
    if not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6) or np.linalg.det(rotation) <= 0:
        raise ValueError("world frame must use proper rotation and positive uniform scale")
    return frame


def estimate(manifest, colmap):
    data = json.loads(manifest.read_bytes())
    base = manifest.parent
    parts = data["parts"]
    frame = working_frame(base, data.get("alignment"))
    views = {}
    for row in data["views"]:
        require_registered(row)
        camera = json.loads((base / row["camera"]).read_bytes())
        require_measurement_camera(row, camera)
        name = camera["name"]
        if (camera["schema"] != 1 or camera["source_format"] != "colmap"
                or any(camera.get("lens_terms", {}).values())):
            raise ValueError(f"{name}: use a matching pinhole COLMAP workspace and prepared camera")
        if name in views or row.get("role", "fit") not in {"fit", "review"}:
            raise ValueError(f"{name}: use distinct fitting or review images")
        masks = row["masks"]
        if not masks.keys() <= parts.keys():
            raise ValueError(f"{name}: mask references an unknown part")
        views[name] = camera, masks
    if not parts or not views:
        raise ValueError("supply parts and at least one registered fitting or review view")

    labels = defaultdict(lambda: defaultdict(set))
    mask_track_ids = defaultdict(dict)
    observations = image_tracks(colmap / "images.txt", set(views))
    for name, (camera, masks) in views.items():
        for part, ids in mask_points(observations[name], camera, {p: base / f for p, f in masks.items()}):
            mask_track_ids[part][name] = ids
            for point in ids:
                labels[point][part].add(name)

    support = defaultdict(dict)
    conflicts = defaultdict(lambda: {"tracks": 0, "examples": []})
    for point, matches in labels.items():
        if len(matches) == 1:
            part, seen = next(iter(matches.items()))
            if len(seen) >= 2:
                support[part][point] = seen
            continue
        # One count per affected part and track, even if several masks overlap.
        for part, seen in matches.items():
            report = conflicts[part]
            report["tracks"] += 1
            if len(report["examples"]) < 3:
                other = next(key for key in matches if key != part)
                shared = seen & matches[other]
                view = min(shared or seen)
                report["examples"].append({
                    "track": point, "view": view, "other_part": other,
                    "other_view": view if shared else min(matches[other]),
                })
    points = read_points(colmap / "points3D.txt", {p for group in support.values() for p in group})

    inventory = []
    for part, record in parts.items():
        group = support[part]
        candidates = mask_track_ids[part]
        accepted = group.keys()
        pairs = []
        for (left, a), (right, b) in combinations(candidates.items(), 2):
            shared = a & b
            pairs.append({"views": [left, right], "shared_mask_tracks": len(shared),
                          "supporting_tracks": len(shared & accepted)})
        row = {
            "id": part,
            "label": record["label"],
            "status": "provisional" if group else "unresolved",
            "method": "shared COLMAP tracks inside reviewed masks",
            "supporting_tracks": len(group),
            "views": [
                {"id": name, "mask": views[name][1][part], "mask_tracks": len(ids),
                 "supporting_tracks": len(ids & accepted)}
                for name, ids in candidates.items()
            ],
            "view_pairs": pairs,
            "anchor": None,
            "observed_extent": None,
            "uncertainty": (
                "Sparse visible points may sample only part of the object. "
                "Mask overlap, wrong correspondence and weak parallax can shift the estimate."
                if group else "No unambiguous tracks in at least two reviewed masks."
            ),
            "next_check": record.get("next_check", "Check the part and its support from a complementary view."),
        }
        if part in conflicts:
            row["label_conflicts"] = conflicts[part]
        if record.get("uncertainty"):
            row["uncertainty"] += " " + record["uncertainty"]
        if group:
            xyz = np.asarray([points[pid] for pid in group])
            if not np.isfinite(xyz).all():
                raise ValueError(f"{part}: nonfinite COLMAP point coordinates")
            xyz = xyz @ frame[:3, :3].T + frame[:3, 3]
            row["anchor"] = {"feature": "median of supporting surface points", "xyz": np.median(xyz, axis=0).tolist()}
            if len(group) >= 3:
                row["observed_extent"] = {"min_xyz": xyz.min(axis=0).tolist(), "max_xyz": xyz.max(axis=0).tolist()}
        inventory.append(row)
    return {
        "frame": data.get("alignment") or "COLMAP source",
        "units": data.get("units", "relative"),
        "manifest": str(manifest.resolve()),
        "parts": inventory,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("colmap", type=Path, help="matching pinhole COLMAP text model directory")
    parser.add_argument("manifest", type=Path, help="part IDs, camera bundles and reviewed visible masks")
    parser.add_argument("output", type=Path, help="new JSON file")
    args = parser.parse_args()
    try:
        report = estimate(args.manifest, args.colmap)
        payload = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(payload)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.exit(2, f"estimate_part_placements: {exc}\n")


if __name__ == "__main__":
    main()
