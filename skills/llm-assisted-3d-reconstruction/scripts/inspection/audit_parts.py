"""Audit registered views and rank localized silhouette discrepancies by part."""

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from audit_evidence import compare_reports, coverage_errors, find_test_overlaps, position_key, reference_key, review_stamp
from inspection.compare_views import average, contour_metrics, grid_scores, grid_size, load_pixels, ssim_map, supported
from inspection.inspection_views import shortlist
from color_difference import differences, summarize
from view_registration import registration
from inspection.world_errors import WorldErrors, load_positions


def read_manifest(path, *, include_alignment=False):
    data = json.loads(path.read_bytes())
    parts, views = data["parts"], data["views"]
    if not isinstance(parts, dict) or not isinstance(views, list) or not views:
        raise ValueError("expected named parts and a nonempty views list")
    indices = [part["index"] for part in parts.values()]
    if any(type(i) is not int or not 1 <= i <= 32767 for i in indices):
        raise ValueError("part indices must be integers from 1 to 32767")
    if len(set(indices)) != len(indices):
        raise ValueError("part indices must be unique")
    names = [v["id"] for v in views]
    if any(not isinstance(n, str) or not n for n in names) or len(set(names)) != len(
        names
    ):
        raise ValueError("view IDs must be unique nonempty strings")
    for view in views:
        registration(view)
    if "expected_views" in data:
        expected = data["expected_views"]
        if (
            not isinstance(expected, list)
            or len(expected) != len(names)
            or set(expected) != set(names)
        ):
            raise ValueError("manifest views differ from the expected camera inventory")
    return (parts, views, data.get("alignment")) if include_alignment else (parts, views)


def load_ids(path, shape, allowed):
    with Image.open(path) as image:
        ids = np.array(image)
    if ids.shape != shape or ids.dtype.kind not in "ui":
        raise ValueError(
            f"{path}: expected an integer single-channel ID image at photo resolution"
        )
    if not set(np.unique(ids)).issubset(allowed):
        raise ValueError(f"{path}: undeclared render IDs")
    return ids


def summarize_frames(rows):
    scored = [r for r in rows if r["ssim"] is not None]
    scores = [r["ssim"] for r in scored]
    color = [r for r in rows if r.get("color", {}).get("pixels")]
    scope = "full_frame"
    if any(r["motion_exclude"] for r in rows):
        scope = "stable_area"
    elif any(r["image_exclude"] for r in rows):
        scope = "valid_image_area"
    return {
        "views": len(rows),
        "scored_views": len(scored),
        "visual_only_views": sum(r.get("registration") == "visual_only" for r in rows),
        "scope": scope,
        "color_views": len(color),
        "mean_delta_e_ok": float(np.mean([r["color"]["delta_e_ok"] for r in color])) if color else None,
        "worst_color_view": max(color, key=lambda r: r["color"]["delta_e_ok"])["id"] if color else None,
        "mean_ssim": float(np.mean(scores)) if scores else None,
        "p10_ssim": float(np.percentile(scores, 10)) if scores else None,
        "worst_view": min(scored, key=lambda r: r["ssim"])["id"] if scored else None,
    }


def mean_across_groups(groups, metric):
    means = []
    for scores in groups.values():
        values = [s[metric] for s in scores if s[metric] is not None]
        if values:
            means.append(np.mean(values))
    return float(np.mean(means)) if means else None


def rank_parts(rows, role=None):
    by_part = defaultdict(list)
    for row in rows:
        if role is None or row["role"] == role:
            for name, score in row["parts"].items():
                if score["iou"] is not None:
                    by_part[name].append((row, score))
    ranking = []
    for name, observations in by_part.items():
        groups = defaultdict(list)
        for row, score in observations:
            groups[row["group"]].append(score)
        worst = min(observations, key=lambda pair: pair[1]["iou"])
        ranking.append(
            {
                "part": name,
                "compared_views": len(observations),
                "view_groups": len(groups),
                "mean_group_iou": mean_across_groups(groups, "iou"),
                "mean_group_boundary_p95_px": mean_across_groups(groups, "boundary_p95_px"),
                "views_with_boundary_distance": sum(
                    score["boundary_p95_px"] is not None for _, score in observations
                ),
                "mean_missing_fraction": mean_across_groups(groups, "missing_fraction"),
                "mean_excess_fraction": mean_across_groups(groups, "excess_fraction"),
                "mean_interior_ssim": mean_across_groups(groups, "ssim"),
                "worst_view": worst[0]["id"],
                "worst_iou": worst[1]["iou"],
            }
        )
    return sorted(ranking, key=lambda x: (x["mean_group_iou"], x["part"]))


def surface_residuals(similarity, ids, valid, parts):
    # Group registered image errors by the frontmost rendered surface at each window center.
    error = np.where(valid, np.maximum(0, 1 - similarity), 0)
    return surface_contributions(error, ids, valid, parts)


def surface_contributions(error, ids, valid, parts):
    weights = np.bincount(ids.ravel(), weights=error.ravel())
    counts = np.bincount(ids[valid].ravel(), minlength=len(weights))
    total = weights.sum()
    valid_pixels = int(valid.sum())
    result = []
    for name, part in parts.items():
        index = part["index"]
        if index < len(counts) and counts[index]:
            result.append(
                {
                    "part": name,
                    "visible_px": int(counts[index]),
                    "error_per_frame_pixel": float(weights[index] / valid_pixels),
                    "share_of_frame_error": float(weights[index] / total)
                    if total
                    else 0.0,
                }
            )
    result.sort(key=lambda r: r["share_of_frame_error"], reverse=True)
    return result, float(total / valid_pixels) if valid_pixels else None


def rank_surfaces(rows, metric="valid_mean_error", sources="rendered_error_sources"):
    """Allocate the mean image error over mapped views with equal weight per view."""
    measured = [r for r in rows if r.get(metric) is not None]
    total = sum(r[metric] for r in measured)
    observed = defaultdict(list)
    for row in measured:
        for part in row[sources]:
            observed[part["part"]].append((part["error_per_frame_pixel"], row["id"]))
    ranking = []
    assigned = 0.0
    for name, contributions in observed.items():
        mass = sum(value for value, _ in contributions)
        assigned += mass
        ranking.append({
            "part": name,
            "visible_views": len(contributions),
            "mean_frame_error_contribution": mass / len(measured),
            "share_of_error": mass / total if total else None,
            "largest_contribution_view": max(contributions)[1] if mass else None,
        })
    return {
        "measured_views": len(measured),
        "unassigned_share": max(0.0, 1.0 - assigned / total) if total else None,
        "regions": sorted(ranking, key=lambda p: (-(p["share_of_error"] or 0), p["part"])),
    }


def audit(manifest, overlays=None, *, grid=(4, 3), view_ids=None, world_cell=None, coverage=None):
    spatial = WorldErrors(world_cell) if world_cell is not None else None
    parts, views, alignment = read_manifest(manifest, include_alignment=True)
    if view_ids is not None:
        views = [v for v in views if v["id"] in view_ids]
    base = manifest.parent
    if coverage is not None:
        coverage.bind(base, views, alignment)
    allowed = {0, *(p["index"] for p in parts.values())}
    if overlays is not None:
        overlays.mkdir(parents=True, exist_ok=False)
    rows = []
    for n, view in enumerate(views):
        role = view["role"]
        if role not in ("fit", "review", "test", "unused"):
            raise ValueError(f"{view['id']}: unknown photo role {role}")
        if registration(view) == "visual_only":
            rows.append({
                "id": view["id"], "role": role, "group": view.get("group", view["id"]),
                "registration": "visual_only", "ssim": None, "parts": {},
                "image_exclude": None, "motion_exclude": None,
                **({"registration_note": view["registration_note"]} if "registration_note" in view else {}),
            })
            continue
        photo = load_pixels(base / view["photo"])
        height, width = photo.shape[:2]
        render = load_pixels(base / view["render"], size=(width, height))
        valid = np.ones((height, width), dtype=bool)
        image_exclude = view.get("image_exclude")
        motion = view.get("motion_exclude")
        for mask in (image_exclude, motion):
            if mask:
                valid &= ~load_pixels(base / mask, mask=True, size=(width, height))
        frame_support = supported(valid) if image_exclude or motion else valid.copy()
        similarity = ssim_map(photo, render)
        colors = differences(photo, render)
        view_grid = min(grid[0], width), min(grid[1], height)
        pixels = hashlib.sha256(str(photo.shape).encode())
        pixels.update(photo)
        row = {
            "photo_key": pixels.hexdigest(),
            "id": view["id"],
            "role": role,
            "group": view.get("group", view["id"]),
            "motion_exclude": motion,
            "image_exclude": image_exclude,
            "frame_pixels": int(valid.size),
            "retained_pixels": int(valid.sum()),
            **average(similarity, frame_support),
            "grid_shape": list(view_grid),
            "color": summarize(colors, valid),
            "grid": grid_scores(similarity, frame_support, view_grid, colors, valid),
            "parts": {},
        }
        rows.append(row)
        masks = view.get("masks", {})
        if not isinstance(masks, dict) or not masks.keys() <= parts.keys():
            raise ValueError(f"{view['id']}: unknown part or invalid masks")
        mask_keys = {}
        if masks:
            row["review_stamp"] = review_stamp(base, parts, view)
        row["reference_key"] = reference_key(base, view, alignment, row["photo_key"], valid)
        if (spatial or coverage is not None) and view.get("render_positions") and not view.get("render_ids"):
            raise ValueError(f"{view['id']}: positions require render_ids")
        if not masks and "render_ids" not in view:
            del colors
            continue
        ids = load_ids(base / view["render_ids"], (height, width), allowed)
        if view.get("exclude"):
            valid &= ~load_pixels(
                base / view["exclude"], mask=True, size=(width, height)
            )
        row["rendered_error_sources"], row["valid_mean_error"] = surface_residuals(
            similarity, ids, valid & frame_support, parts
        )
        row["rendered_color_sources"], row["valid_mean_delta_e_ok"] = surface_contributions(
            np.where(valid, colors[4], 0), ids, valid, parts
        )
        xyz = None
        if (spatial or coverage is not None) and view.get("render_positions"):
            xyz = load_positions(base / view["render_positions"], ids, position_key(base, view, alignment, ids.shape))
            if coverage is not None:
                coverage.observe(view["id"], xyz[valid & (ids > 0)])
            if spatial:
                spatial.appearance(row, xyz, ids, photo, render, valid, similarity, valid & frame_support, colors)
        for j, (name, filename) in enumerate(masks.items()):
            reference = load_pixels(base / filename, mask=True, size=(width, height))
            mask_keys[name] = [parts[name]["index"], hashlib.sha256(reference).hexdigest()]
            candidate = ids == parts[name]["index"]
            if spatial and xyz is not None:
                spatial.contour(row, xyz, parts[name]["index"], name, reference, candidate, valid)
            score = contour_metrics(reference, candidate, valid)
            score["color"] = summarize(colors, valid & reference & candidate)
            score.update(average(similarity, supported(reference & valid)))
            area = int((reference & valid).sum())
            predicted = int((candidate & valid).sum())
            score.update(
                reference_px=area,
                render_px=predicted,
                missing_fraction=score["missing_px"] / area if area else None,
                excess_fraction=score["excess_px"] / predicted if predicted else None,
            )
            row["parts"][name] = score
            if overlays is not None:
                pixels = photo // 2
                pixels[~valid] = 0
                pixels[valid & reference & ~candidate] = (255, 70, 40)
                pixels[valid & candidate & ~reference] = (0, 180, 255)
                filename = f"view-{n:04d}-part-{j:03d}.png"
                Image.fromarray(pixels).save(overlays / filename)
                score["overlay"] = filename
        del colors
        if masks:
            row["part_keys"] = {"valid": hashlib.sha256(valid).hexdigest(), "masks": mask_keys}
    roles = sorted({r["role"] for r in rows})
    ranking = rank_parts(rows)
    return {
        **({"world_errors": spatial.report(parts)} if spatial else {}),
        "full_frame": summarize_frames(rows),
        "test_photo_overlaps": find_test_overlaps(rows),
        "annotation_coverage": {
            "views_with_reviewed_masks": sum(bool(r["parts"]) for r in rows),
            "reviewed_view_part_pairs": sum(len(r["parts"]) for r in rows),
        },
        "by_role": {
            role: summarize_frames([r for r in rows if r["role"] == role])
            for role in roles
        },
        "color_budget_by_role": {
            role: rank_surfaces([r for r in rows if r["role"] == role],
                                "valid_mean_delta_e_ok", "rendered_color_sources")
            for role in roles
        },
        "surface_error_budget": rank_surfaces(rows),
        "surface_error_budget_by_role": {
            role: rank_surfaces([r for r in rows if r["role"] == role]) for role in roles
        },
        "shape_review_order": ranking,
        "shape_order_by_role": {role: rank_parts(rows, role) for role in roles},
        "unscored_parts": sorted(set(parts) - {p["part"] for p in ranking}),
        "views": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--grid", type=grid_size, default=(4, 3), metavar="COLSxROWS",
                        help="SSIM grid in each registered view (default: 4x3)")
    parser.add_argument(
        "--overlays", type=Path, help="new directory for missing/excess overlays"
    )
    parser.add_argument("--baseline", type=Path, help="previous audit JSON for paired changes")
    parser.add_argument("--shortlist", type=int, metavar="N",
                        help="suggest up to N visual checks on a fit/review manifest")
    parser.add_argument("--coverage", type=Path, help="working inventory for spatial and subject checks")
    parser.add_argument("--add-views", type=int, help="limit per coverage and review queue (default 4)")
    parser.add_argument("--world-cell", type=float, metavar="SIZE",
                        help="localize residuals in cubes of SIZE Blender units using render_positions")
    parser.add_argument("--contour-trials", type=Path, metavar="DIR",
                        help="screen verified fit masks and save numerical trials for configured parts")
    parser.add_argument("--inspected", type=Path, help="JSON list of already inspected working view IDs")
    parser.add_argument("--require-role", action="append", default=[], choices=("fit", "review", "test"),
                        help="require all views of this role to score, repeatable")
    parser.add_argument("--require-view", action="append", default=[], help="require SSIM for this view ID")
    parser.add_argument("--require-part", action="append", default=[], help="require IoU in each required role")
    args = parser.parse_args()
    try:
        if args.inspected and args.shortlist is None:
            raise ValueError("--inspected requires --shortlist")
        if args.shortlist is not None and args.shortlist < 1:
            raise ValueError("--shortlist requires a positive limit")
        if args.add_views is not None and (not args.coverage or args.add_views < 0):
            raise ValueError("--add-views requires --coverage and a nonnegative limit")
        if args.shortlist is not None or args.contour_trials or args.coverage:
            parts, views = read_manifest(args.manifest)
            if any(v["role"] not in {"fit", "review"} for v in views):
                raise ValueError("working checks require a fit/review-only manifest")
            for view in views:
                if view.get("camera_bundle") and registration(view) == "verified":
                    bundle = json.loads((args.manifest.parent / view["camera_bundle"]).read_bytes())
                    role = bundle.get("role", "fit")
                    if role not in {"fit", "review"} or (view["role"] == "fit" and role != "fit"):
                        raise ValueError(f"{view['id']}: non-fit camera or reserved bundle in working set")
        coverage = None
        if args.coverage:
            from cameras.audit_coverage import CoverageAudit
            coverage = CoverageAudit(args.coverage)
        result = audit(args.manifest, args.overlays, grid=args.grid, world_cell=args.world_cell, coverage=coverage)
        if args.baseline:
            result["comparison"] = compare_reports(json.loads(args.baseline.read_bytes()), result)
        if coverage is not None:
            result["coverage"] = coverage.report(result, 4 if args.add_views is None else args.add_views)
        if args.shortlist is not None:
            inspected = json.loads(args.inspected.read_bytes()) if args.inspected else None
            result["shortlist"] = shortlist(result, args.shortlist, inspected)
        result["coverage_errors"] = coverage_errors(result, args.require_role, args.require_view, args.require_part)
        if args.contour_trials and not result["coverage_errors"]:
            from contours.audit_trials import trials
            result["contour_trials"] = trials(args.manifest, parts, views, result, args.contour_trials)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.exit(2, f"audit_parts: {exc}\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    test = result["by_role"].get("test")
    if test and test["scored_views"] < test["views"]:
        print(f"audit_parts: only {test['scored_views']}/{test['views']} test views scored", file=sys.stderr)
    for group in result["test_photo_overlaps"]:
        print(f"audit_parts: repeated test photograph: {group}", file=sys.stderr)
    if result["coverage_errors"]:
        parser.exit(1, "audit_parts: " + "; ".join(result["coverage_errors"]) + "\n")
    frame = result["full_frame"]
    if frame["visual_only_views"] == frame["views"]:
        parser.exit(1, "audit_parts: all views are visual-only; no pixel audit was run\n")
    if frame["scored_views"] == 0:
        parser.exit(1, "audit_parts: no views have a supported SSIM window\n")


if __name__ == "__main__":
    main()
