# Cover the photographed scene

Before blockout, inventory the working photos across the whole subject or site. At major changes and before delivery, compare what was observed, built and checked. Look for gaps in small objects, low-texture surfaces, boundaries and areas with weak registration. Keep a brief record in `research/` linked to the [subject register](subject-register.md). Use numerical selection when it will change the next inspection.

## Prepare a working inventory

Use the [project interpreter](platform-tools.md). For COLMAP, start with an inventory of registered image names. The helper reads a text or binary sparse model. It assigns **unused** to every row. Review the list before selection. Include missing or unregistered photos separately. If present, `expected_views` must list every current `views[].id`, including reserved rows. When renaming an ID, retain the registered image name in `image` and update both lists. Keep this inventory in the project.

```sh
python -B "$SKILL_DIR/scripts/cameras/view_coverage.py" sparse/0 > inventory.json
```

Use stable IDs shared with the audit. Assign [roles](multiview-parts.md#choose-cameras-for-the-decision) before iteration. Only `fit` and `review` participate. Keep `test` and `unused` out of selection and working audits. A shared upstream reconstruction can still reflect those photos. Mark weak poses `visual_only`. Mark `inspected` only after actually looking at the relevant photo. Reset it when starting a new inspection cycle.

```json
{
  "colmap": "sparse/0",
  "views": [
    {"id":"a","image":"001.jpg","role":"fit","inspected":true,"subjects":["door"]},
    {"id":"b","image":"002.jpg","role":"review","subjects":["door"]},
    {"id":"c","role":"review","registration":"visual_only","group":"rear","subjects":["hinge"]},
    {"id":"d","image":"004.jpg","role":"test"}
  ],
  "subjects": {
    "door":{"modeled":true,"verified_by":["a"]},
    "hinge":{"modeled":false}
  }
}
```

- `image` defaults to the ID. Use the exact registered name including subfolders. Paths are relative to the inventory. The generated COLMAP path is absolute for local use. Make it relative before sharing.
- For `audit_parts.py --coverage`, match the audit photo to the registered image name including subfolders, or use a named camera bundle and its prepared photo. If the working raster was renamed, set `photo` in the inventory to the exact working file path relative to that inventory. Check the mapping visually.
- For other camera sources, replace `colmap` with `"tracks":"tracks.jsonl"`. Each line holds one matched feature, e.g. `[[1,2,3],["a","b"]]`. Give each verified working row its `center` array or prepared `camera_bundle` in that same coordinate frame. Do not invent correspondences from a point cloud or camera proximity.
- With weak or absent SfM, omit the track source. Use subject IDs and groups for qualitative coverage. No spatial percentages are inferred. A camera that shows a rare part can matter more than a strong track count.

## Select and recheck

Use `spatial.inspection_plan.overview` to establish one layout. Inspect its `batches` in order, pausing to check the photos before requesting more. The plan proposes views independently of prior checks. Skip unchanged views already inspected this cycle. Review `missed_groups`, `missed_subjects` and ungrouped cameras, especially where the reconstruction lacks texture.

- `views` adds the largest remaining area of supported cells until `overview_target` (default 0.85). Read `coverage` cumulatively and `gains` per view. If the next gain is below `min_gain_ratio` (0.05) times the first and cannot reach the target, `stop_reason` is `low_gain`. Check the remaining gaps. Set the ratio to zero to disable early stopping. With no supported cells, use the qualitative workflow.
- `shape_views` adds up to `shape_ratio` (0.25) times the overview count, rounded up. Each must add a previously unpaired cell at a useful angle to an overview. Set zero to omit this pass. `combined_coverage` and `paired_coverage` describe the full proposal, not actual inspections.
- Set these fractions in the inventory's `planning` object. The separate `probe_views` setting limits each batch and regional probe, never the total overview. The regional `coverage` setting only guides inspection zones. Use zones for finding gaps while keeping shared structures in a common frame.

```sh
python -B "$SKILL_DIR/scripts/cameras/audit_coverage.py" inventory.json --add 0 > gaps.json
# After inspecting the initial batches and updating the inventory
python -B "$SKILL_DIR/scripts/cameras/select_views.py" inventory.json --propagate --add 2
python -B "$SKILL_DIR/scripts/cameras/select_views.py" inventory.json --target 2 1 3 --target 2 1 4 --add 2
python -B "$SKILL_DIR/scripts/cameras/select_views.py" inventory.json --stage shape --add 2 --region 0 -1 0
python -B "$SKILL_DIR/scripts/inspection/audit_parts.py" working.json --coverage inventory.json --add-views 4 > checked.json
```

For later checks, use `select_views.py` with a budget for the decision. `survey` favors new cells, `shape` favors new pairs, and `balanced` trades off both. Each round compares single views and complementary pairs by marginal gain. A batch of three or more can include an unseen subject first. Use a region index from the report to focus on its core and a one-cell overlap. Inspect the photos for sharpness, occlusions and useful scale. Stop when more evidence would not change the decision.

- **Extend.** After inspecting the overviews, use `--propagate` to find new coverage or useful second angles. Each proposal names an inspected `anchor` with strong shared features. When `shape_anchor` is present, also compare that angle for depth. `new_paired_cells` inside an anchor record counts the better pair’s additional cells relative to the checked set at the start of the round. Do not sum these counts across photos. For initial `shape_anchors`, the baseline is the proposed overviews. Inspect those first. With `--zone` or `--region`, depth gains count only cells in focus. The overlap anchor, if available, still identifies the overall scene. Treat a `weak_shape_link` as a visual lead only. Its shared tracks did not qualify for propagation. Verify the overlap visually before marking any new view inspected. If progress stalls or the overview reveals a disconnected area, survey it separately and verify alignment before extending there. Without reliable tracks use visible landmarks and photo groups.
- **Repeat.** For many selections with fixed inputs, keep `select_views.py inventory.json --propagate --stage shape --add 4 --rounds` open. Send one complete JSON list of inspected working IDs per line on stdin, e.g. `["front","side"]`. Each reply is one JSON line. Send EOF to finish. The process reuses tracks and links in memory. Restart it after changing any inventory, camera, track, role or setting beyond inspection status.
- **Focus.** For a known part, repeat `--target X Y Z` for landmarks in the **source** frame. Requires verified pinhole COLMAP cameras or prepared rectified bundles and tracks. All anchors must project inside every proposed view (`--margin` defaults to 0.01 per edge). Prepared exclusion masks invalidate anchors on unusable pixels. Pair support counts only landmarks with both nearby shared features and a useful angle. Check how many anchors have angle support. Single views can have nearby support or framing alone. Verify the actual part, its size and occlusions in the images. Empty results can mean no suitable framing.
- **Space.** A cell counts once if a selected camera observes a sampled feature there. A paired cell requires two selected cameras observing the **same** feature with a useful ray angle. Fractions use all sufficiently supported working cells. `possible_pairs` reports the attainable subset under sampling. Weak cells and cameras without supported cells need separate review. Empty space, occlusions and unsampled surfaces are unknown. These numbers measure sparse evidence, not modeled surface area.
- **Regions.** Core totals do not double-count the overlap. For each neighboring pair, check `boundaries` for a common view observing both boundary strips. Prefer `adjacent_views` with neighboring cells on opposite sides. Open an overview and local views across any uninspected seam. Check continuity of scale, placement and outlines. A shared view alone cannot establish a correct join.
- **Subjects.** Keep `modeled` and `verified_by` as explicit records for this model version. Missing records remain unknown. A visible reference mask with no overlap in the ID pass can indicate omission, misalignment, occlusion or incorrect IDs. Confirm the cause visually.
- **Renders.** With a [working audit](part-audit.md#run-the-audit), `next_views` proposes coverage checks and `review_scored` selects separate diagnostic views using existing SSIM, color and part signals. Each list has its own limit. Use `--baseline` for regressions and `--world-cell` for localized errors. Scored means a view had a valid frame score. It does not certify every cell in it.
- **Optional position checks.** With matched ID and Position passes, provide the audit's `alignment` file containing `world_from_source`, or declare `"same_frame":true` in the inventory only for identical frames. A hit requires a valid mapped pixel in an observed source cell in the same view. Inspect `no_position_hit` candidates for missing geometry, exclusions, incomplete ID passes or coordinate errors. Without a verified mapping, position counts provide no evidence. Do not assign a depth to an absent contour.

## Read the inspection plan

Use `spatial.inspection_plan` for persistent gaps. Groups connect cameras by shared feature tracks. A group can span several rooms or cover part of one object. Review `ungrouped` cameras separately. Inspect `growth` (cumulative fractions from simulated probes) and `uninspected` (actual inventory status) separately. Child zones divide the evidence cells only where additional views still contribute and the candidate camera pools differ. Check common views at cuts. To revisit a zone use `--zone g0.1` in place of `--region`, using an ID from the current report. Recompute IDs after changing inputs.

Optional inventory field `planning` defaults to `{"overview_target":0.85,"shape_ratio":0.25,"min_gain_ratio":0.05,"shared_tracks":5,"overlap":0.05,"probe_views":8,"coverage":0.90,"max_depth":3}`. Overlap is the common feature count divided by the geometric mean of both counts. Tracks longer than 64 views are omitted from the link graph. These heuristics guide inspection only. Never infer physical extent or completion from photo count or a probe target.

The grid starts at the sampled median. Default cell width is the largest per-axis 10th–90th percentile span divided by 24. Override `cell_size` in source units, `region_cells` (8), `min_points` (5) and `angles` ([10, 60] degrees) for the task. Use consistent settings and the same working pool for comparisons. Recheck sensitive decisions on a finer grid. A deterministic reservoir limits tracks to `max_points` (200000). Tracks must have two distinct verified working cameras. For long tracks, pair search samples 16 cameras while retaining all observations for single-view coverage. Report sampling and important blind spots.
