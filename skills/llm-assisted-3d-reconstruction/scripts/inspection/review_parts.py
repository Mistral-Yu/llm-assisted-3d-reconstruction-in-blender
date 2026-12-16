"""Propose fitting/review views and compose registered comparison crops for parts."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from audit_evidence import review_stamp
from inspection.audit_parts import audit, load_ids, rank_parts, read_manifest
from inspection.compare_views import load_pixels
from view_registration import registration

MISSING = (255, 70, 40)
EXCESS = (0, 180, 255)
NEARER = (255, 173, 37)
FARTHER = (156, 105, 250)


def observations(base, views, scores, part):
    for view in views:
        score = scores[view["id"]]["parts"].get(part)
        if not score or score["iou"] is None:
            continue
        ref = load_pixels(base / view["masks"][part], mask=True)
        status = view.get("part_visibility", {}).get(part)
        if status not in {None, "clear", "occluded", "clipped"}:
            raise ValueError(f"{view['id']}/{part}: unknown part_visibility")
        visible = score["reference_px"]
        clipped = any(edge.any() for edge in (ref[0], ref[-1], ref[:, 0], ref[:, -1]))
        flags = [flag for flag, truth in (
            ("clipped", clipped or status == "clipped"), ("occluded", status == "occluded"),
            ("reference_absent", not visible), ("masked_reference", visible < int(ref.sum())),
        ) if truth]
        yield {"view": view["id"], "group": view.get("group"), "flags": flags,
               "reference_fraction": visible / ref.size, "boundary_p95_px": score.get("boundary_p95_px"),
               **{key: score[key] for key in ("iou", "reference_px", "render_px", "missing_px", "excess_px")}}


def choose(rows, limit):
    largest = max(row["reference_fraction"] for row in rows)
    for row in rows:
        fraction = row["reference_fraction"]
        if row["reference_px"] and (row["reference_px"] < 16 or fraction < .15 * largest):
            row["flags"].append("small_reference")
    def key(row):
        return (len(row["flags"]), row["iou"], -row["reference_fraction"], row["view"])
    ranked = sorted(rows, key=key)
    selected = []
    groups = set()
    while ranked and len(selected) < limit:
        eligible = [r for r in ranked if r["group"] and r["group"] not in groups and not r["flags"]]
        pool = eligible if selected and eligible else ranked
        row = pool[0]
        ranked.remove(row)
        row["reason"] = ("visible_discrepancy" if not selected else
                         "complementary_group" if row in eligible else "additional_view")
        groups.add(row["group"])
        selected.append(row)
    return selected


def surface_candidates(rows):
    """Repeated visible geometric discrepancies worth a registered depth check."""
    groups = {}
    for row in sorted(rows, key=lambda r: (r['iou'], r['view'])):
        if (row['flags'] or not row['group'] or not row['render_px']
                or row['iou'] >= .98 or (row.get('boundary_p95_px') or 0) <= 1):
            continue
        groups.setdefault(row['group'], row['view'])
    return list(groups.values())[:4] if len(groups) >= 2 else []


def depth_panel(path, photo, valid_overlap, tolerance):
    with np.load(path, allow_pickle=False) as arrays:
        xs, ys = arrays["x"], arrays["y"]
        reference, model = arrays["reference_depth"], arrays["model_depth"]
    h, w = valid_overlap.shape
    if (xs.ndim != 1 or ys.ndim != 1 or not xs.size or not ys.size
            or xs.dtype.kind not in "iu" or ys.dtype.kind not in "iu"
            or not (0 <= xs.min() <= xs.max() < w and 0 <= ys.min() <= ys.max() < h)
            or reference.shape != (ys.size, xs.size) or model.shape != reference.shape):
        raise ValueError(f"{path}: wrong depth raster or sample coordinates")
    selected = np.ix_(ys, xs)
    usable = (np.isfinite(reference) & np.isfinite(model)
              & (reference > 0) & (model > 0) & valid_overlap[selected])
    pixels = photo // 2
    colors = pixels[selected]
    delta = model - reference
    colors[usable & (delta < -tolerance)] = NEARER
    colors[usable & (delta > tolerance)] = FARTHER
    pixels[selected] = colors
    return pixels, int(usable.sum())


def missing_coverage(ids, names):
    """Summarize what is visible at missing pixels, without inferring why."""
    counts = np.bincount(ids.astype(np.intp, copy=False), minlength=1)
    others = [int(i) for i in np.flatnonzero(counts) if i]
    top = sorted(others, key=lambda i: (-counts[i], i))[:3]
    return {
        "other_parts": [{"part": names[i], "pixels": int(counts[i])} for i in top],
        "zero_id_px": int(counts[0]),
        "remaining_px": int(ids.size - counts[0] - sum(counts[i] for i in top)),
    }


def sheet(base, path, view, part, index, allowed, names, row):
    photo = load_pixels(base / view["photo"])
    h, w = photo.shape[:2]
    render = load_pixels(base / view["render"], size=(w, h))
    ref = load_pixels(base / view["masks"][part], mask=True, size=(w, h))
    ids = load_ids(base / view["render_ids"], (h, w), allowed)
    model = ids == index
    valid = np.ones_like(ref)
    for field in ("image_exclude", "motion_exclude", "exclude"):
        if view.get(field):
            valid &= ~load_pixels(base / view[field], mask=True, size=(w, h))
    ys, xs = np.where((ref | model) & valid)
    pad = max(8, round(max(xs.max() - xs.min(), ys.max() - ys.min()) * .12))
    crop = (max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad),
            min(w, int(xs.max()) + pad + 1), min(h, int(ys.max()) + pad + 1))
    overlay = photo // 2
    missing = valid & ref & ~model
    if missing.any():
        row["missing_coverage"] = missing_coverage(ids[missing], names)
    overlay[missing] = MISSING
    overlay[valid & model & ~ref] = EXCESS
    overlay[~valid] = 0
    panels = [("Photo", photo), ("Render", render), ("Missing / excess", overlay)]
    if view.get("review_depth"):
        tolerance = float(view["depth_tolerance"])
        if not np.isfinite(tolerance) or tolerance <= 0:
            raise ValueError("depth_tolerance must be positive in the common axial depth units")
        depths, samples = depth_panel(base / view["review_depth"], photo, valid & ref & model, tolerance)
        row["depth_samples"] = samples
        panels.append(("Nearer / farther" if samples else "No paired depth", depths))
    images = [Image.fromarray(pixels).crop(crop) for _, pixels in panels]
    for panel in images:
        panel.thumbnail((520, 480), Image.Resampling.LANCZOS)
    width, height = images[0].size
    tile = max(115, width + 4)
    output = Image.new("RGB", (len(images) * tile, height + 23), "#171a1e")
    labels = ImageDraw.Draw(output)
    for n, ((label, _), panel) in enumerate(zip(panels, images)):
        x = n * tile
        # Very small input crops need room for headers without reducing the crop.
        labels.text((x + 2, 6), label, fill="white")
        output.paste(panel, (x, 23))
    output.save(path)
    row.update(crop_xyxy=list(crop), sheet=path.name)


def review(manifest, scores, output, max_parts, max_views):
    parts, views = read_manifest(manifest)
    ranking = json.loads(scores.read_bytes())
    active = [v for v in views
              if v["role"] in {"fit", "review"} and registration(v) != "visual_only"]
    by_id = {v["id"]: v for v in active}
    scores_by_id = {r["id"]: r for r in ranking["views"]}
    if ({key: (r["role"], registration(r)) for key, r in scores_by_id.items()}
            != {v["id"]: (v["role"], registration(v)) for v in views}):
        raise ValueError("audit scores and manifest view IDs, roles or registration differ")
    # A new ID pass or corrected mask can change which part should be reviewed first.
    changed = [v["id"] for v in active
               if (scores_by_id[v["id"]].get("review_stamp") != review_stamp(manifest.parent, parts, v)
                   or set(scores_by_id[v["id"]]["parts"]) != set(v.get("masks", {})))]
    if changed:
        refreshed = audit(manifest, view_ids=set(changed))
        scores_by_id.update({r["id"]: r for r in refreshed["views"]})
    # Reserved views never influence the part ranking or view suggestions.
    order = [r["part"] for r in rank_parts([scores_by_id[v["id"]] for v in active])]
    if not order:
        raise ValueError("no scored parts in the fitting or review views")
    output.mkdir(parents=True, exist_ok=False)
    result = []
    names = {spec["index"]: part for part, spec in parts.items()}
    allowed = {0, *names}
    for n, part in enumerate(order[:max_parts], 1):
        observed = list(observations(manifest.parent, active, scores_by_id, part))
        if not observed:
            continue
        selected = choose(observed, max_views)
        for i, row in enumerate(selected, 1):
            sheet(manifest.parent, output / f"part-{n:02d}-view-{i:02d}.png",
                  by_id[row["view"]], part, parts[part]["index"], allowed, names, row)
        result.append({"part": part, "candidates": observed,
                       "surface_candidates": surface_candidates(observed), "selected": [row["view"] for row in selected]})
    (output / "review.json").write_text(json.dumps({"parts": result, "refreshed_views": changed}, ensure_ascii=False, indent=2) + "\n",
                                        encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("scores", type=Path, help="JSON from audit_parts.py on the same manifest")
    parser.add_argument("output", type=Path, help="new output directory")
    parser.add_argument("--parts", type=int, default=3)
    parser.add_argument("--views", type=int, default=2)
    args = parser.parse_args()
    if min(args.parts, args.views) < 1:
        parser.error("part and view limits must be positive")
    try:
        review(args.manifest, args.scores, args.output, args.parts, args.views)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
