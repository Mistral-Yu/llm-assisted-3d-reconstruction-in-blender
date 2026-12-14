"""Report gaps in photo evidence, subject records and working render checks."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

import numpy as np

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from inspection.coverage_plan import adjacent_views, plan
from inspection.inspection_views import shortlist
from cameras.select_views import select
from cameras.view_coverage import inventory, load_tracks
from view_registration import registration


def _subjects(records, active, rows):
    sources, masks, missing = (defaultdict(set) for _ in range(3))
    for k, v in active.items():
        for name in v.get("subjects", []):
            sources[name].add(k)
    for row in rows:
        for name, score in row["parts"].items():
            if score["reference_px"]:
                sources[name].add(row["id"])
                masks[name].add(row["id"])
                if score["missing_px"] == score["reference_px"]:
                    missing[name].add(row["id"])
    results = {}
    for name in sorted(sources.keys() | records.keys()):
        item = records.get(name, {})
        reviewed = item.get("verified_by", [])
        if not isinstance(reviewed, list) or set(reviewed) - sources[name]:
            raise ValueError(f"{name}: verified_by requires working views showing this subject")
        if "modeled" in item and type(item["modeled"]) is not bool:
            raise ValueError(f"{name}: modeled must be boolean")
        flags = []
        if not sources[name]:
            flags.append("no_working_source")
        if not any(active[k].get("inspected") for k in sources[name]):
            flags.append("uninspected")
        if not item.get("modeled"):
            flags.append("unmodeled" if "modeled" in item else "model_status_unknown")
        if not reviewed:
            flags.append("unverified")
        if missing[name]:
            flags.append("no_mask_overlap")
        results[name] = dict(source_views=sorted(sources[name]), mask_views=sorted(masks[name]),
                             no_overlap_views=sorted(missing[name]), verified_by=reviewed,
                             modeled=item.get("modeled"), flags=flags)
    return results


def _regions(space, inspected, scored, sets):
    """Count core cells once. Test adjacent occupied faces with a common camera."""
    cores, faces = defaultdict(set), defaultdict(lambda: [set(), set()])
    for i, xyz in enumerate(space.keys.tolist()):
        key = tuple(c // space.block for c in xyz)
        cores[key].add(i)
        for axis, coord in enumerate(xyz):
            offset = coord % space.block
            if offset in (0, space.block - 1):
                other = list(key)
                other[axis] += 1 if offset else -1
                pair = tuple(sorted((key, tuple(other))))
                faces[pair][int(offset == 0)].add(i)
    blocks = [dict(region=key, cells=len(core),
                   **{k: len(v & core) for k, v in sets.items()})
              for key, core in sorted(cores.items())]
    # A broad view may see opposite ends of two strips without seeing a join.
    by_key = {tuple(xyz): i for i, xyz in enumerate(space.keys.tolist())}
    seams = []
    for (a, b), (left, right) in sorted(faces.items()):
        if a not in cores or b not in cores:
            continue
        shared = [name for name, cells in zip(space.ids, space.views)
                  if not left.isdisjoint(cells) and not right.isdisjoint(cells)]
        axis = next(j for j in range(3) if a[j] != b[j])
        near = adjacent_views(space, left, right, axis, range(len(space.ids)), by_key)
        seams.append(dict(regions=[a, b], shared_views=shared, adjacent_views=near,
                          adjacent_inspected=sorted(inspected.intersection(near)),
                          adjacent_scored=sorted(scored.intersection(near)),
                          inspected=sorted(inspected.intersection(shared)),
                          scored=sorted(scored.intersection(shared))))
    return blocks, seams


def _inverse(frame):
    m = np.asarray(frame, dtype=float)
    if (m.shape != (4, 4) or not np.isfinite(m).all()
            or not np.allclose(m[3], [0, 0, 0, 1])):
        raise ValueError("expected finite homogeneous world_from_source")
    a = m[:3, :3]
    scale = np.linalg.norm(a[:, 0])
    if (not scale or np.linalg.det(a) <= 0 or
            not np.allclose((a/scale).T @ (a/scale), np.eye(3), atol=1e-6)):
        raise ValueError("alignment requires proper rotation and positive uniform scale")
    return np.linalg.inv(m)


class CoverageAudit:
    def __init__(self, path):
        self.root = path.parent
        self.data, self.active = inventory(path)
        self.space = load_tracks(path, self.data, self.active)
        self.inspected = {k for k, v in self.active.items() if v.get("inspected")}
        self.position_views, self.hits = set(), set()
        self.inverse = None

    def bind(self, base, views, alignment):
        self.position_views.clear()
        self.hits.clear()
        self.inverse = None
        for v in views:
            other = self.active.get(v["id"])
            if (not other or v["role"] != other["role"] or registration(v) != registration(other)):
                raise ValueError(f"{v['id']}: working role or registration mismatch")
            if registration(v) != "verified":
                continue
            expected = other.get("image", other["id"])
            if "camera_bundle" in other:
                source = json.loads((self.root / other["camera_bundle"]).read_bytes())
                expected = source.get("name", expected)
            photo = (base / v["photo"]).resolve()
            if "photo" in other and photo != (self.root / other["photo"]).resolve():
                raise ValueError(f"{v['id']}: inventory photo mismatch")
            if v.get("camera_bundle"):
                path = base / v["camera_bundle"]
                cam = json.loads(path.read_bytes())
                role = cam.get("role", "fit")
                if role not in {"fit", "review"} or (v["role"] == "fit" and role != "fit"):
                    raise ValueError(f"{v['id']}: reserved or incompatible camera bundle")
                if cam.get("name") != expected:
                    raise ValueError(f"{v['id']}: different inventory and camera image")
                if cam.get("photo") and (path.parent / cam["photo"]).resolve() != photo:
                    raise ValueError(f"{v['id']}: camera photo mismatch")
                if cam.get("photo"):
                    continue
            if "photo" not in other and not photo.as_posix().endswith("/" + expected.replace("\\", "/")):
                raise ValueError(f"{v['id']}: declare the matching photo path in the inventory")
        if self.space and any(v.get("render_positions") for v in views):
            if alignment:
                if self.data.get("same_frame"):
                    raise ValueError("choose same_frame or alignment, not both")
                self.inverse = _inverse(json.loads((base / alignment).read_bytes())["world_from_source"])
            elif self.data.get("same_frame") is True:
                self.inverse = np.eye(4)

    def observe(self, name, xyz):
        if self.inverse is None:
            return
        space = self.space
        self.position_views.add(name)
        observed = space.views[space.ids.index(name)]
        lookup = {tuple(space.keys[i]): i for i in observed}
        for start in range(0, len(xyz), 131072):
            source = xyz[start:start+131072] @ self.inverse[:3, :3].T + self.inverse[:3, 3]
            for key in np.unique(space.grid(source), axis=0):
                if tuple(key) in lookup:
                    self.hits.add(lookup[tuple(key)])

    def report(self, audit=None, add=4):
        rows = audit["views"] if audit else []
        scored = {r["id"] for r in rows if r["ssim"] is not None}
        batches = select(self.active, self.space, add)
        report = dict(working_views=len(self.active), excluded_views=len(self.data["views"])-len(self.active),
                      inspected_views=sorted(self.inspected), scored_views=sorted(scored),
                      uninspected_views=sorted(self.active.keys() - self.inspected),
                      visual_only_views=sorted(k for k, v in self.active.items() if registration(v) == "visual_only"),
                      subjects=_subjects(self.data.get("subjects", {}), self.active, rows),
                      next_views=batches, spatial=None)
        if audit and add:
            chosen = {k for batch in batches for k in batch["views"]}
            report["review_scored"] = shortlist(audit, add, sorted(chosen & {r["id"] for r in rows}))
        s = self.space
        if s is None:
            return report
        seen, pairs = s.support(self.inspected)
        available, possible = s.support(set(s.ids))
        checked, checked_pairs = s.support(scored)
        positioned, _ = s.support(self.position_views)
        sets = dict(inspected=seen, uninspected=available-seen, paired=pairs,
                    possible_pairs=possible, scored=checked, unscored=available-checked,
                    scored_pairs=checked_pairs, position_supported=positioned,
                    position_hits=self.hits, no_position_hit=positioned-self.hits)
        regions, boundaries = _regions(s, self.inspected, scored, sets)
        report["spatial"] = dict(
            inspection_plan=plan(s, self.inspected, scored, report["subjects"]),
            origin=s.origin.tolist(), cell_size=s.size, region_cells=s.block, angles=s.angles,
            min_points=s.minimum, sampled_tracks=s.sampled, eligible_tracks=s.total,
            pair_subsampled_tracks=s.long_tracks, weak_cells=s.weak, cells=len(available),
            without_supported_cells=[k for k, cells in zip(s.ids, s.views) if not cells],
            position_views=sorted(self.position_views), regions=regions, boundaries=boundaries,
            **{k: len(v) for k, v in sets.items()},
            fractions={k: len(sets[k])/len(available) if available else None
                       for k in ("inspected", "paired", "scored", "scored_pairs")},
            gap_examples={k: s.keys[sorted(sets[k])[:32]].tolist()
                          for k in ("uninspected", "unscored", "no_position_hit")})
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--add", type=int, default=4)
    args = parser.parse_args()
    try:
        result = CoverageAudit(args.inventory).report(add=args.add)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
