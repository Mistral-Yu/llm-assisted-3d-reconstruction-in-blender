"""Bind part reviews to their inputs and compare scores on fixed references."""

import hashlib
import json
from collections import defaultdict


def review_stamp(base, parts, view):
    """Cheap invalidation for cached silhouette scores. No image reads."""
    masks = view.get("masks", {})
    if not masks:
        return None
    paths = [view[k] for k in ("render_ids", "image_exclude", "motion_exclude", "exclude") if view.get(k)]
    files = {}
    for name in paths + list(masks.values()):
        stat = (base / name).stat()
        files[name] = [stat.st_size, stat.st_mtime_ns]
    return {"files": files, "masks": masks, "indices": {k: parts[k]["index"] for k in masks}}


def camera_inputs(base, view, alignment):
    """Use already decoded pixels. Small calibration files are optional for pre-rendered pairs."""
    def calibration(name):
        if not name or not (base / name).is_file():
            return name
        return hashlib.sha256((base / name).read_bytes()).hexdigest()

    return {
        "camera": calibration(view.get("camera_bundle")), "alignment": calibration(alignment),
        "settings": [view.get(k) for k in ("camera", "clip", "frame", "subframe", "group")],
    }


def position_key(base, view, alignment, shape):
    fixed = dict(camera_inputs(base, view, alignment), view=view["id"], shape=list(shape))
    return hashlib.sha256(json.dumps(fixed, sort_keys=True).encode()).hexdigest()


def reference_key(base, view, alignment, photo_key, valid):
    fixed = dict(camera_inputs(base, view, alignment), photo=photo_key, valid=hashlib.sha256(valid).hexdigest())
    return hashlib.sha256(json.dumps(fixed, sort_keys=True).encode()).hexdigest()


def find_test_overlaps(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["role"] != "unused" and row.get("photo_key"):
            groups[row["photo_key"]].append(row)
    return [[r["id"] for r in group] for group in groups.values()
            if len(group) > 1 and any(r["role"] == "test" for r in group)]


def coverage_errors(report, roles, view_ids, parts):
    """Explicit requirements only. A missing prediction with a nonempty mask scores zero."""
    errors = []
    by_id = {row["id"]: row for row in report["views"]}
    for name in view_ids:
        if name not in by_id or by_id[name]["ssim"] is None:
            errors.append(f"missing or unscored view: {name}")
    for role in roles or [None]:
        rows = [row for row in by_id.values() if role is None or row["role"] == role]
        if role and (not rows or any(row["ssim"] is None for row in rows)):
            errors.append(f"missing or incomplete role: {role}")
        for name in parts:
            if not any(row["parts"].get(name, {}).get("iou") is not None for row in rows):
                errors.append(f"missing IoU for {name} in {role or 'all views'}")
    for group in report["test_photo_overlaps"]:
        if "test" in roles or any(name in group for name in view_ids):
            errors.append(f"repeated test photograph: {group}")
    return errors


def difference(before, after):
    return None if before is None or after is None else after - before


def _part_changes(rows):
    """Keep improvements and regressions separate, including within one part."""
    result = {}
    directions = {"iou_delta": 1, "ssim_delta": 1, "boundary_p95_px_delta": -1,
                  "delta_e_ok_change": -1}
    for row in rows:
        for name, metrics in row["parts"].items():
            part = result.setdefault(name, {})
            for metric, sign in directions.items():
                change = metrics.get(metric)
                entry = part.setdefault(metric, dict(improved=[], regressed=[], unchanged=[], unpaired=[]))
                if change is None:
                    key = "unpaired"
                elif change == 0:
                    key = "unchanged"
                else:
                    key = "improved" if change * sign > 0 else "regressed"
                entry[key].append(row["id"])
    for part in result.values():
        part["mixed"] = all(any(part[m][key] for m in directions) for key in ("improved", "regressed"))
    return result


def compare_reports(before, after):
    """Candidate minus baseline. Never impute an unavailable measurement."""
    previous = {r["id"]: r for r in before["views"]}
    if len(previous) != len(before["views"]) or previous.keys() != {r["id"] for r in after["views"]}:
        raise ValueError("baseline view inventory differs")
    changes = []
    for row in after["views"]:
        old = previous[row["id"]]
        if (old["role"], old.get("registration", "verified")) != (
            row["role"], row.get("registration", "verified")
        ):
            raise ValueError(f"{row['id']}: baseline role or registration differs")
        if row.get("registration") == "visual_only":
            continue
        if (old.get("reference_key") != row["reference_key"]
                or old.get("part_keys") != row.get("part_keys")
                or old["grid_shape"] != row["grid_shape"]):
            raise ValueError(f"{row['id']}: rerun baseline with the same references and grid")
        cells = []
        color_changes = []
        for a, b in zip(old["grid"], row["grid"], strict=True):
            if a["box_xyxy"] != b["box_xyxy"]:
                raise ValueError(f"{row['id']}: baseline grid differs")
            color = difference(a.get("color", {}).get("delta_e_ok"), b.get("color", {}).get("delta_e_ok"))
            if color is not None:
                color_changes.append(dict(box_xyxy=b["box_xyxy"], delta_e_ok_change=color))
            change = difference(a["ssim"], b["ssim"])
            if change is not None:
                cells.append({"box_xyxy": b["box_xyxy"], "ssim_delta": change})
        changes.append({
            "id": row["id"], "role": row["role"],
            "ssim_delta": difference(old["ssim"], row["ssim"]),
            "delta_e_ok_change": difference(old.get("color", {}).get("delta_e_ok"),
                                            row.get("color", {}).get("delta_e_ok")),
            "worst_color_cell": max(color_changes, key=lambda c: c["delta_e_ok_change"], default=None),
            "worst_cell": min(cells, key=lambda c: c["ssim_delta"], default=None),
            "parts": {
                name: {
                    **{metric + "_delta": difference(old["parts"][name][metric], part[metric])
                       for metric in ("iou", "boundary_p95_px", "ssim")},
                    "delta_e_ok_change": difference(
                        old["parts"][name].get("color", {}).get("delta_e_ok"),
                        part.get("color", {}).get("delta_e_ok")),
                }
                for name, part in row["parts"].items()
            },
        })
    summaries = {}
    for role in after["by_role"]:
        group = [r for r in changes if r["role"] == role]
        deltas = [r["ssim_delta"] for r in group if r["ssim_delta"] is not None]
        colors = [r["delta_e_ok_change"] for r in group if r["delta_e_ok_change"] is not None]
        summaries[role] = {
            "part_changes": _part_changes(group),
            "color_paired": len(colors),
            "mean_delta_e_ok_change": sum(colors) / len(colors) if colors else None,
            "paired": len(deltas), "unpaired": after["by_role"][role]["views"] - len(deltas),
            "mean_ssim_delta": sum(deltas) / len(deltas) if deltas else None,
            "increased": sum(x > 0 for x in deltas), "decreased": sum(x < 0 for x in deltas),
            "unchanged": sum(x == 0 for x in deltas),
        }
    return {"scope": "declared inputs only; verify render pose and settings separately",
            "by_role": summaries, "views": changes}
