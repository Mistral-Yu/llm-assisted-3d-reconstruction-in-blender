"""Index observed cells and matching tracks, using only declared working cameras."""

import argparse
import json
import math
import struct
from pathlib import Path
import sys

import numpy as np
from scipy.spatial.transform import Rotation

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from view_registration import registration


def _read(stream, fmt):
    size = struct.calcsize("<" + fmt)
    raw = stream.read(size)
    if len(raw) != size:
        raise ValueError("truncated COLMAP model")
    return struct.unpack("<" + fmt, raw)


def _poses(folder, binary):
    if binary:
        with (folder / "images.bin").open("rb") as f:
            for _ in range(_read(f, "Q")[0]):
                values = _read(f, "I7dI")
                name = bytearray()
                while True:
                    char = f.read(1)
                    if not char:
                        raise ValueError("truncated COLMAP image name")
                    if char == b"\0":
                        break
                    name.extend(char)
                skip = 24 * _read(f, "Q")[0]
                if f.tell() + skip > (folder / "images.bin").stat().st_size:
                    raise ValueError("truncated COLMAP observations")
                f.seek(skip, 1)
                yield values[0], name.decode("utf8"), values[1:8], values[8]
    else:
        with (folder / "images.txt").open(encoding="utf-8-sig") as f:
            for line in f:
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                row = line.strip().split(maxsplit=9)
                observations = next(f, None)
                if (len(row) != 10 or observations is None
                        or len(observations.split()) % 3):
                    raise ValueError("expected COLMAP pose and POINTS2D rows")
                yield int(row[0]), row[9], list(map(float, row[1:8])), int(row[8])


def _points(folder, binary):
    if binary:
        with (folder / "points3D.bin").open("rb") as f:
            for _ in range(_read(f, "Q")[0]):
                row = _read(f, "Q3d3BdQ")
                if row[-1] > 1_000_000:
                    raise ValueError("invalid track length")
                yield row[1:4], _read(f, f"{2*row[-1]}I")[::2]
    else:
        with (folder / "points3D.txt").open(encoding="utf-8-sig") as f:
            for line in f:
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                row = line.split()
                if len(row) < 8 or len(row) % 2:
                    raise ValueError("invalid COLMAP point or track")
                yield list(map(float, row[1:4])), map(int, row[8::2])


def colmap_tracks(folder, working, centers):
    binary = not (folder / "images.txt").exists()
    by_name = {v.get("image", v["id"]): v["id"] for v in working}
    lookup = {}
    for key, name, pose, _ in _poses(folder, binary):
        if name not in by_name:
            continue
        view = by_name[name]
        if view in centers or key in lookup:
            raise ValueError(f"duplicate camera: {name}")
        lookup[key] = view
        w, x, y, z, *t = pose
        centers[view] = -Rotation.from_quat([x, y, z, w]).inv().apply(t)
    missing = set(by_name.values()) - centers.keys()
    if missing:
        raise ValueError(f"unregistered camera: {min(missing)}; check ID or mark visual_only")
    for xyz, track in _points(folder, binary):
        yield xyz, (lookup[i] for i in track if i in lookup)


def _external(path, ids):
    with path.open(encoding="utf-8-sig") as f:
        for line in f:
            if not line.strip():
                continue
            xyz, track = json.loads(line)
            if not isinstance(track, list):
                raise ValueError("expected [xyz, [view IDs]]")
            if unknown := set(track) - ids:
                raise ValueError(f"unknown view in track: {min(unknown)}")
            yield xyz, track


def inventory(path):
    data = json.loads(path.read_bytes())
    views = data["views"]
    ids = [v["id"] for v in views]
    images = [v.get("image", v["id"]) for v in views]
    if not views or not all(isinstance(k, str) and k for k in ids + images):
        raise ValueError("expected nonempty view IDs and image names")
    if len(ids) != len(set(ids)) or len(images) != len(set(images)):
        raise ValueError("duplicate view ID or source image")
    if "expected_views" in data and (not isinstance(data["expected_views"], list)
                                     or sorted(data["expected_views"]) != sorted(ids)):
        raise ValueError("coverage inventory differs from expected views")
    if any(v["role"] not in {"fit", "review", "unused", "test"} for v in views):
        raise ValueError("unknown view role")
    if "colmap" in data and "tracks" in data:
        raise ValueError("choose one track source")
    active = {v["id"]: v for v in views if v["role"] in {"fit", "review"}}
    for v in active.values():
        if type(v.get("inspected", False)) is not bool:
            raise ValueError("inspected must be a boolean")
        registration(v)
        if "camera_bundle" in v and registration(v) == "verified":
            cam = json.loads((path.parent / v["camera_bundle"]).read_bytes())
            if cam.get("role", "fit") not in ({"fit"} if v["role"] == "fit" else {"fit", "review"}):
                raise ValueError(f"{v['id']}: reserved or incompatible camera bundle")
            if (("image" in v or "colmap" in data) and cam.get("name")
                    and v.get("image", v["id"]) != cam["name"]):
                raise ValueError(f"{v['id']}: camera image mismatch")
        if "group" in v and not isinstance(v["group"], str):
            raise ValueError("group must be a string")
        labels = v.get("subjects", [])
        if not isinstance(labels, list) or not all(isinstance(s, str) and s for s in labels):
            raise ValueError("subjects must be a list of nonempty names")
    if not isinstance(data.get("subjects", {}), dict) or not all(
            isinstance(v, dict) for v in data.get("subjects", {}).values()):
        raise ValueError("expected named subject records")
    return data, active


def load_tracks(path, data, active):
    ids = sorted(k for k, v in active.items() if registration(v) == "verified")
    if not ids or not ("tracks" in data or "colmap" in data):
        return None
    centers = {}
    if "colmap" in data:
        stream = colmap_tracks(path.parent / data["colmap"], [active[k] for k in ids], centers)
    else:
        for k in ids:
            v = active[k]
            if "camera_bundle" in v:
                cam = json.loads((path.parent / v["camera_bundle"]).read_bytes())
                pose = np.asarray(cam["camera_to_world_blender"], float)
                if pose.shape != (4, 4) or not np.isfinite(pose).all():
                    raise ValueError(f"{k}: expected finite camera pose")
                centers[k] = pose[:3, 3]
            else:
                centers[k] = v["center"]
        stream = _external(path.parent / data["tracks"], {v["id"] for v in data["views"]})
    indices = {k: i for i, k in enumerate(ids)}
    cap = data.get("max_points", 200000)
    if type(cap) is not int or cap < 1:
        raise ValueError("max_points must be a positive integer")
    # Reservoir sampling avoids a bias towards the first street in a long capture.
    sample, total = [], 0
    rng = np.random.default_rng(19)
    for xyz, track in stream:
        cams = sorted({indices[k] for k in track if k in indices})
        if len(cams) < 2:
            continue
        total += 1
        i = total - 1 if total <= cap else int(rng.integers(total))
        if i < cap:
            if len(sample) < cap:
                sample.append((xyz, cams))
            else:
                sample[i] = (xyz, cams)
    if not sample:
        return None
    points, tracks = zip(*sample)
    space = Coverage(ids, np.asarray([centers[k] for k in ids], float),
                     np.asarray(points, float), tracks, data, total)
    space.bundle_paths = {i: path.parent / active[k]["camera_bundle"]
                          for i, k in enumerate(ids) if "camera_bundle" in active[k]}
    return space


def _pair_cells(points, centers, tracks, cells, angles):
    """Encode each cell once per pair, even on highly textured surfaces."""
    low, high = angles
    floor, ceiling = np.cos(np.radians([high, low]))
    count = len(centers)
    size = int(cells.max()) + 1
    if size * count * count >= 2**63:
        raise ValueError("split the camera inventory into smaller regions")
    chunks = []
    rng = np.random.default_rng(17)
    for start in range(0, len(points), 4096):
        group = tracks[start:start+4096]
        rows = [row if len(row) <= 16 else sorted(rng.choice(row, 16, replace=False))
                for row in group]
        idx = np.repeat(np.arange(start, start + len(rows)), [len(row) for row in rows])
        view = np.concatenate(rows).astype(np.int64)
        rays = centers[view] - points[idx]
        norms = np.linalg.norm(rays, axis=1)
        rays /= np.where(norms > 0, norms, 1)[:, None]
        for gap in range(1, max(map(len, rows))):
            i = np.flatnonzero(idx[:-gap] == idx[gap:])
            j = i + gap
            cosine = (rays[i] * rays[j]).sum(axis=1)
            ok = ((cosine >= floor) & (cosine <= ceiling) & (norms[i] > 0)
                  & (norms[j] > 0) & (cells[idx[i]] >= 0))
            i = i[ok]
            if len(i):
                chunks.append(np.unique((view[i]*count + view[i+gap])*size + cells[idx[i]]))
    result = {}
    if chunks:
        codes = np.unique(np.concatenate(chunks))
        for chunk in np.split(codes, np.flatnonzero(np.diff(codes // size)) + 1):
            result[divmod(int(chunk[0] // size), count)] = set((chunk % size).tolist())
    return result


class Coverage:
    """Sparse point support, not surface area, object presence or geometric accuracy."""

    def __init__(self, ids, centers, points, tracks, config, total=None):
        if (centers.shape != (len(ids), 3) or points.shape != (len(tracks), 3)
                or not np.isfinite(points).all() or not np.isfinite(centers).all()):
            raise ValueError("expected finite XYZ points and centers")
        self.ids = ids
        self.points, self.centers, self.tracks = points, centers, tracks
        self.projections = None
        self.bundle_paths = {}
        self.tree = None
        self.planning = config.get("planning", {})
        self.sampled, self.total = len(points), total if total is not None else len(points)
        self.angles = config.get("angles", [10, 60])
        if (not isinstance(self.angles, list) or len(self.angles) != 2
                or not 0 < self.angles[0] < self.angles[1] < 180):
            raise ValueError("expected 0 < min angle < max angle < 180")
        self.long_tracks = sum(len(t) > 16 for t in tracks)
        extent = np.ptp(np.percentile(points, [10, 90], axis=0), axis=0).max()
        self.size = float(config.get("cell_size", (extent or np.ptp(points, axis=0).max()) / 24))
        self.minimum = config.get("min_points", 5)
        self.block = config.get("region_cells", 8)
        if not math.isfinite(self.size) or self.size <= 0:
            raise ValueError("provide a positive cell_size for this point distribution")
        if type(self.minimum) is not int or self.minimum < 1 or type(self.block) is not int or self.block < 2:
            raise ValueError("expected min_points >= 1 and region_cells >= 2")
        self.origin = np.median(points, axis=0)
        keys, inv, nums = np.unique(self.grid(points), axis=0, return_inverse=True, return_counts=True)
        self.keys = keys[nums >= self.minimum]
        self.weak = int(np.sum(nums < self.minimum))
        self.views = [set() for _ in ids]
        self.pairs = {}
        if len(self.keys):
            cells = np.where(nums >= self.minimum, np.cumsum(nums >= self.minimum)-1, -1)[inv.ravel()]
            for cell, cameras in zip(cells.tolist(), tracks):
                if cell >= 0:
                    for i in cameras:
                        self.views[i].add(cell)
            self.pairs = _pair_cells(points, centers, tracks, cells, self.angles)

    def grid(self, xyz):
        values = np.floor((xyz - self.origin) / self.size)
        if not np.isfinite(values).all() or np.abs(values).max(initial=0) >= 2**62:
            raise ValueError("coordinates out of range; check scale")
        return values.astype(np.int64)

    def support(self, names):
        used = {i for i, k in enumerate(self.ids) if k in names}
        seen = set().union(*(self.views[i] for i in used))
        pairs = set().union(*(v for (i, j), v in self.pairs.items() if i in used and j in used))
        return seen, pairs


def main():
    parser = argparse.ArgumentParser(description="List COLMAP cameras for review; assign roles before selection.")
    parser.add_argument("colmap", type=Path)
    args = parser.parse_args()
    try:
        folder = args.colmap
        names = sorted(name for _, name, _, _ in _poses(folder, not (folder / "images.txt").exists()))
        if not names or len(names) != len(set(names)):
            raise ValueError("expected unique registered image names")
        print(json.dumps(dict(colmap=str(folder.resolve()), expected_views=names,
                              views=[dict(id=k, role="unused") for k in names]), indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
